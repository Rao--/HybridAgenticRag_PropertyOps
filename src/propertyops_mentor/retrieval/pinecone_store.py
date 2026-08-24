"""Pinecone storage whose tenant boundary is derived only from TenantScope."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Sequence
from time import perf_counter
from typing import Any, Literal, Optional

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from pinecone import Pinecone, ServerlessSpec
from pydantic import BaseModel, ConfigDict, Field

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import RetrievalSettings
from propertyops_mentor.observability import TraceRecorder, query_trace_fields
from propertyops_mentor.retrieval.scope import (
    metadata_is_permitted,
    pinecone_scope_clause,
)


class VectorRecordError(RuntimeError):
    """Raised when a chunk cannot become a safe Pinecone record."""


class TenantIsolationViolation(RuntimeError):
    """Raised when a backend response violates the authorized tenant scope."""


class RetrievalHit(BaseModel):
    """A cited chunk returned inside one authorized scope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str
    score: float
    score_kind: Literal["dense", "bm25", "rrf"] = "dense"
    component_ranks: dict[str, int] = Field(default_factory=dict)
    component_scores: dict[str, float] = Field(default_factory=dict)
    page_content: str = Field(min_length=1)
    metadata: dict[str, Any]


REQUIRED_VECTOR_METADATA = frozenset(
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

PINECONE_METADATA_TYPES = (str, int, float, bool)


def namespace_for_organization(organization_id: str) -> str:
    """Return a stable namespace from trusted organization identity."""

    normalized = organization_id.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", normalized):
        raise VectorRecordError("organization_id is not safe for a namespace")
    return f"org-{normalized}"


def _pinecone_metadata(document: Document) -> dict[str, Any]:
    missing = sorted(
        field for field in REQUIRED_VECTOR_METADATA if not document.metadata.get(field)
    )
    if missing:
        raise VectorRecordError(
            "chunk is missing required vector metadata: " + ", ".join(missing)
        )

    metadata: dict[str, Any] = {}
    for key, value in document.metadata.items():
        if isinstance(value, PINECONE_METADATA_TYPES):
            metadata[key] = value
        elif isinstance(value, (list, tuple)) and all(
            isinstance(item, str) for item in value
        ):
            metadata[key] = list(value)
        else:
            raise VectorRecordError(
                f"metadata field '{key}' is not Pinecone-compatible"
            )
    metadata["page_content"] = document.page_content
    return metadata


def _validate_vector(vector: Sequence[float], dimension: int) -> list[float]:
    if len(vector) != dimension:
        raise VectorRecordError(
            f"vector dimension {len(vector)} does not match index dimension {dimension}"
        )
    normalized = [float(value) for value in vector]
    if not all(math.isfinite(value) for value in normalized):
        raise VectorRecordError("vector contains a non-finite value")
    return normalized


def build_vector_records(
    chunks: Sequence[Document], embeddings: Embeddings, dimension: int
) -> list[dict[str, Any]]:
    """Embed chunks and preserve deterministic identity plus trusted metadata."""

    if not chunks:
        return []
    vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])
    if len(vectors) != len(chunks):
        raise VectorRecordError("embedding count does not match chunk count")

    records: list[dict[str, Any]] = []
    for chunk, vector in zip(chunks, vectors):
        metadata = _pinecone_metadata(chunk)
        records.append(
            {
                "id": str(metadata["chunk_id"]),
                "values": _validate_vector(vector, dimension),
                "metadata": metadata,
            }
        )
    return records


def ensure_pinecone_index(settings: RetrievalSettings, client: Pinecone) -> Any:
    """Create the pinned dense index once or reject an incompatible existing one."""

    if not client.has_index(settings.pinecone_index_name):
        client.create_index(
            name=settings.pinecone_index_name,
            vector_type="dense",
            dimension=settings.embedding_dimension,
            metric="cosine",
            spec=ServerlessSpec(
                cloud=settings.pinecone_cloud,
                region=settings.pinecone_region,
            ),
            deletion_protection="disabled",
            tags={
                "application": "propertyops-mentor",
                "environment": "weekend-mvp",
            },
            timeout=60,
        )

    description = client.describe_index(settings.pinecone_index_name)
    actual_dimension = int(description.dimension)
    actual_metric = str(description.metric)
    if actual_dimension != settings.embedding_dimension or actual_metric != "cosine":
        raise VectorRecordError(
            "existing Pinecone index does not match the pinned dimension and metric"
        )
    return client.Index(host=description.host)


class PineconeTenantStore:
    """Upsert trusted chunks and query only through server-derived TenantScope."""

    def __init__(
        self,
        *,
        index: Any,
        embeddings: Embeddings,
        dimension: int,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        self._index = index
        self._embeddings = embeddings
        self._dimension = dimension
        self._trace = trace

    def upsert_chunks(self, chunks: Sequence[Document]) -> int:
        records = build_vector_records(chunks, self._embeddings, self._dimension)
        grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            organization_id = str(record["metadata"]["organization_id"])
            grouped[namespace_for_organization(organization_id)].append(record)

        for namespace, namespace_records in grouped.items():
            self._index.upsert(
                vectors=namespace_records,
                namespace=namespace,
                show_progress=False,
            )
        return len(records)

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
                    layer="retrieval.dense",
                    operation="search",
                    status="failed",
                    duration_ms=(perf_counter() - started) * 1000,
                    organization_id=scope.organization_id,
                    property_id=scope.property_id,
                    unit_id=scope.unit_id,
                    retrieval_mode="dense",
                    source_types=tuple(source_types or ()),
                    error_code="DENSE_RETRIEVAL_FAILED",
                    **query_trace_fields(query),
                )
            raise
        if self._trace is not None:
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="retrieval.dense",
                operation="search",
                status="success" if hits else "not_found",
                duration_ms=(perf_counter() - started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                retrieval_mode="dense",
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

        clauses: list[dict[str, Any]] = [
            {"organization_id": {"$eq": scope.organization_id}},
            {"property_id": {"$eq": scope.property_id}},
            pinecone_scope_clause(scope),
            {"allowed_roles": {"$in": [scope.role.value]}},
            {"status": {"$eq": "approved"}},
        ]
        if source_types:
            clauses.append({"source_type": {"$in": list(source_types)}})

        query_vector = _validate_vector(
            self._embeddings.embed_query(query), self._dimension
        )
        response = self._index.query(
            vector=query_vector,
            namespace=namespace_for_organization(scope.organization_id),
            filter={"$and": clauses},
            top_k=top_k,
            include_metadata=True,
            include_values=False,
        )
        matches = (
            response.get("matches", [])
            if isinstance(response, dict)
            else getattr(response, "matches", [])
        )
        hits: list[RetrievalHit] = []
        for rank, match in enumerate(matches, start=1):
            metadata = (
                dict(match.get("metadata") or {})
                if isinstance(match, dict)
                else dict(getattr(match, "metadata", {}) or {})
            )
            allowed_roles = metadata.get("allowed_roles")
            if (
                not metadata_is_permitted(metadata, scope)
                or not isinstance(allowed_roles, list)
                or scope.role.value not in allowed_roles
            ):
                raise TenantIsolationViolation(
                    "retrieval backend returned a record outside TenantScope"
                )
            chunk_id = (
                str(match.get("id"))
                if isinstance(match, dict)
                else str(getattr(match, "id"))
            )
            score = (
                float(match.get("score", 0.0))
                if isinstance(match, dict)
                else float(getattr(match, "score", 0.0))
            )
            page_content = str(metadata.pop("page_content", ""))
            hits.append(
                RetrievalHit(
                    chunk_id=chunk_id,
                    score=score,
                    score_kind="dense",
                    component_ranks={"dense": rank},
                    component_scores={"dense": score},
                    page_content=page_content,
                    metadata=metadata,
                )
            )
        return hits
