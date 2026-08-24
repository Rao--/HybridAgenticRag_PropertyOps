"""Sanitized console diagnostics for synthetic retrieval smoke tests only."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable, Sequence

from langchain_core.documents import Document

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.retrieval.pinecone_store import RetrievalHit


DEFAULT_PREVIEW_CHARACTERS = 160


def safe_preview(
    text: str, max_characters: int = DEFAULT_PREVIEW_CHARACTERS
) -> str:
    """Normalize untrusted text to one bounded line suitable for a console trace."""

    if max_characters <= 0:
        raise ValueError("max_characters must be greater than zero")
    normalized = " ".join(text.split())
    if len(normalized) <= max_characters:
        return normalized
    if max_characters <= 3:
        return "." * max_characters
    return normalized[: max_characters - 3].rstrip() + "..."


def _quoted(value: object) -> str:
    """JSON quoting prevents newlines and control characters from forging logs."""

    return json.dumps(str(value), ensure_ascii=True)


def catalog_diagnostics(chunks: Sequence[Document]) -> list[str]:
    """Describe only the synthetic records being inserted, never arbitrary metadata."""

    grouped: defaultdict[tuple[str, str], list[Document]] = defaultdict(list)
    for chunk in chunks:
        owner = (
            str(chunk.metadata.get("organization_id", "missing")),
            str(chunk.metadata.get("property_id", "missing")),
        )
        grouped[owner].append(chunk)

    lines: list[str] = []
    for (organization_id, property_id), scoped_chunks in sorted(grouped.items()):
        lines.append(
            "[CATALOG synthetic_test_data=true] "
            f"organization={_quoted(organization_id)} "
            f"property={_quoted(property_id)} records={len(scoped_chunks)}"
        )
        for position, chunk in enumerate(scoped_chunks, start=1):
            lines.append(
                f"  record={position} "
                f"type={_quoted(chunk.metadata.get('source_type', 'missing'))} "
                f"title={_quoted(chunk.metadata.get('title', 'missing'))} "
                f"location={_quoted(chunk.metadata.get('source_location', 'missing'))} "
                f"chunk_id={_quoted(chunk.metadata.get('chunk_id', 'missing'))}"
            )
            lines.append(
                f"  preview={_quoted(safe_preview(chunk.page_content))}"
            )
    return lines


def retrieval_diagnostics(
    label: str,
    scope: TenantScope,
    hits: Sequence[RetrievalHit],
) -> list[str]:
    """Describe ranked, already-scoped hits using an allowlist of safe fields."""

    lines = [
        "[RETRIEVAL synthetic_test_data=true] "
        f"label={_quoted(label)} "
        f"organization={_quoted(scope.organization_id)} "
        f"property={_quoted(scope.property_id)} hits={len(hits)}"
    ]
    for rank, hit in enumerate(hits, start=1):
        component_ranks = json.dumps(
            hit.component_ranks, sort_keys=True, separators=(",", ":")
        )
        lines.append(
            f"  rank={rank} score={hit.score:.4f} "
            f"score_kind={_quoted(hit.score_kind)} "
            f"component_ranks={component_ranks} "
            f"type={_quoted(hit.metadata.get('source_type', 'missing'))} "
            f"title={_quoted(hit.metadata.get('title', 'missing'))} "
            f"location={_quoted(hit.metadata.get('source_location', 'missing'))} "
            f"chunk_id={_quoted(hit.chunk_id)}"
        )
        lines.append(f"  preview={_quoted(safe_preview(hit.page_content))}")
    return lines


def print_diagnostics(
    lines: Sequence[str], writer: Callable[[str], None] = print
) -> None:
    """Write sanitized diagnostics to the selected console writer."""

    for line in lines:
        writer(line)
