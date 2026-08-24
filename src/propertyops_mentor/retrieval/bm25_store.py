"""Dependency-free BM25 over documents selected first by TenantScope."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from time import perf_counter
from typing import Optional

from langchain_core.documents import Document

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.observability import TraceRecorder, query_trace_fields
from propertyops_mentor.retrieval.pinecone_store import RetrievalHit
from propertyops_mentor.retrieval.scope import metadata_is_permitted


class BM25IndexError(RuntimeError):
    """Raised when controlled chunks cannot form a safe sparse index."""


REQUIRED_BM25_METADATA = frozenset(
    {
        "chunk_id",
        "document_id",
        "organization_id",
        "property_id",
        "scope_level",
        "source_type",
        "source_location",
        "status",
        "allowed_roles",
    }
)

TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[-_/][a-z0-9]+)*", re.IGNORECASE)
BM25_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "will",
        "with",
    }
)


def tokenize_for_bm25(text: str) -> list[str]:
    """Normalize words while retaining full alphanumeric identifiers."""

    tokens: list[str] = []
    for match in TOKEN_PATTERN.finditer(text.casefold()):
        token = match.group(0)
        if token in BM25_STOP_WORDS:
            continue
        tokens.append(token)
        if any(separator in token for separator in "-_/"):
            tokens.extend(part for part in re.split(r"[-_/]", token) if part)
    return tokens


def _validate_chunk(chunk: Document) -> None:
    missing = sorted(
        field for field in REQUIRED_BM25_METADATA if not chunk.metadata.get(field)
    )
    if missing:
        raise BM25IndexError(
            "chunk is missing required sparse metadata: " + ", ".join(missing)
        )
    if not chunk.page_content.strip():
        raise BM25IndexError("chunk page_content must not be blank")
    allowed_roles = chunk.metadata.get("allowed_roles")
    if not isinstance(allowed_roles, (list, tuple)) or not all(
        isinstance(role, str) and role for role in allowed_roles
    ):
        raise BM25IndexError("allowed_roles must be a non-empty string list")


class TenantBM25Store:
    """Run BM25 only after selecting documents allowed by trusted scope."""

    def __init__(
        self,
        chunks: Sequence[Document],
        *,
        k1: float = 1.5,
        b: float = 0.75,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        if k1 <= 0:
            raise ValueError("k1 must be greater than zero")
        if not 0 <= b <= 1:
            raise ValueError("b must be between zero and one")

        seen_chunk_ids: set[str] = set()
        controlled_chunks: list[Document] = []
        for chunk in chunks:
            _validate_chunk(chunk)
            chunk_id = str(chunk.metadata["chunk_id"])
            if chunk_id in seen_chunk_ids:
                raise BM25IndexError(f"duplicate chunk_id in sparse index: {chunk_id}")
            seen_chunk_ids.add(chunk_id)
            controlled_chunks.append(chunk)

        self._chunks = tuple(controlled_chunks)
        self._k1 = float(k1)
        self._b = float(b)
        self._trace = trace

    def _permitted_chunks(
        self,
        scope: TenantScope,
        source_types: Optional[Sequence[str]],
    ) -> list[Document]:
        allowed_source_types = set(source_types) if source_types else None
        return [
            chunk
            for chunk in self._chunks
            if metadata_is_permitted(chunk.metadata, scope)
            and chunk.metadata["status"] == "approved"
            and scope.role.value in chunk.metadata["allowed_roles"]
            and (
                allowed_source_types is None
                or chunk.metadata["source_type"] in allowed_source_types
            )
        ]

    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: int = 5,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]:
        started = perf_counter()
        try:
            hits = self._search(
                query,
                scope,
                top_k=top_k,
                source_types=source_types,
            )
        except Exception:
            if self._trace is not None:
                self._trace.record(
                    correlation_id=scope.correlation_id,
                    layer="retrieval.sparse",
                    operation="search",
                    status="failed",
                    duration_ms=(perf_counter() - started) * 1000,
                    organization_id=scope.organization_id,
                    property_id=scope.property_id,
                    unit_id=scope.unit_id,
                    retrieval_mode="sparse",
                    source_types=tuple(source_types or ()),
                    error_code="SPARSE_RETRIEVAL_FAILED",
                    **query_trace_fields(query),
                )
            raise
        if self._trace is not None:
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="retrieval.sparse",
                operation="search",
                status="success" if hits else "not_found",
                duration_ms=(perf_counter() - started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                retrieval_mode="sparse",
                result_count=len(hits),
                chunk_ids=tuple(hit.chunk_id for hit in hits[:20]),
                source_types=tuple(source_types or ()),
                **query_trace_fields(query),
            )
        return hits

    def _search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: int = 5,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]:
        if not query.strip():
            raise ValueError("query must not be blank")
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        # Security boundary: unauthorized chunks are removed before tokenization,
        # document-frequency calculation, or scoring.
        permitted = self._permitted_chunks(scope, source_types)
        query_terms = set(tokenize_for_bm25(query))
        if not permitted or not query_terms:
            return []

        tokenized_documents = [
            tokenize_for_bm25(chunk.page_content) for chunk in permitted
        ]
        average_length = sum(map(len, tokenized_documents)) / len(
            tokenized_documents
        )
        if average_length == 0:
            return []

        document_frequency = Counter(
            term
            for tokens in tokenized_documents
            for term in set(tokens)
            if term in query_terms
        )
        document_count = len(tokenized_documents)
        scored: list[tuple[float, Document]] = []

        for chunk, tokens in zip(permitted, tokenized_documents):
            frequencies = Counter(tokens)
            document_length = len(tokens)
            score = 0.0
            for term in query_terms:
                frequency = frequencies.get(term, 0)
                if not frequency:
                    continue
                frequency_in_documents = document_frequency[term]
                inverse_document_frequency = math.log1p(
                    (document_count - frequency_in_documents + 0.5)
                    / (frequency_in_documents + 0.5)
                )
                denominator = frequency + self._k1 * (
                    1 - self._b + self._b * document_length / average_length
                )
                score += inverse_document_frequency * (
                    frequency * (self._k1 + 1) / denominator
                )
            if score > 0:
                scored.append((score, chunk))

        scored.sort(
            key=lambda item: (-item[0], str(item[1].metadata["chunk_id"]))
        )
        hits: list[RetrievalHit] = []
        for rank, (score, chunk) in enumerate(scored[:top_k], start=1):
            hits.append(
                RetrievalHit(
                    chunk_id=str(chunk.metadata["chunk_id"]),
                    score=score,
                    score_kind="bm25",
                    component_ranks={"sparse": rank},
                    component_scores={"sparse": score},
                    page_content=chunk.page_content,
                    metadata=dict(chunk.metadata),
                )
            )
        return hits
