"""Reciprocal Rank Fusion for already tenant-scoped retrieval results."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from propertyops_mentor.retrieval.pinecone_store import RetrievalHit


class FusionError(RuntimeError):
    """Raised when candidate lists cannot be fused without ambiguity."""


LINEAGE_FIELDS = (
    "document_id",
    "organization_id",
    "property_id",
    "scope_level",
    "unit_id",
    "source_type",
    "source_location",
)


def _same_evidence(left: RetrievalHit, right: RetrievalHit) -> bool:
    return left.page_content == right.page_content and all(
        left.metadata.get(field) == right.metadata.get(field)
        for field in LINEAGE_FIELDS
    )


def reciprocal_rank_fusion(
    ranked_results: Mapping[str, Sequence[RetrievalHit]],
    *,
    top_k: int = 5,
    rrf_k: int = 60,
) -> list[RetrievalHit]:
    """Fuse ranks without pretending backend scores share one scale."""

    if top_k <= 0:
        raise ValueError("top_k must be greater than zero")
    if rrf_k <= 0:
        raise ValueError("rrf_k must be greater than zero")

    evidence: dict[str, RetrievalHit] = {}
    totals: dict[str, float] = {}
    component_ranks: dict[str, dict[str, int]] = {}
    component_scores: dict[str, dict[str, float]] = {}

    for component, hits in ranked_results.items():
        if not component.strip():
            raise FusionError("fusion component name must not be blank")
        seen_in_component: set[str] = set()
        for rank, hit in enumerate(hits, start=1):
            if hit.chunk_id in seen_in_component:
                raise FusionError(
                    f"duplicate chunk_id in {component} results: {hit.chunk_id}"
                )
            seen_in_component.add(hit.chunk_id)
            existing = evidence.get(hit.chunk_id)
            if existing is not None and not _same_evidence(existing, hit):
                raise FusionError(
                    f"conflicting content or lineage for chunk_id: {hit.chunk_id}"
                )
            evidence.setdefault(hit.chunk_id, hit)
            totals[hit.chunk_id] = totals.get(hit.chunk_id, 0.0) + 1.0 / (
                rrf_k + rank
            )
            component_ranks.setdefault(hit.chunk_id, {})[component] = rank
            component_scores.setdefault(hit.chunk_id, {})[component] = hit.score

    fused = [
        RetrievalHit(
            chunk_id=chunk_id,
            score=totals[chunk_id],
            score_kind="rrf",
            component_ranks=component_ranks[chunk_id],
            component_scores=component_scores[chunk_id],
            page_content=hit.page_content,
            metadata=dict(hit.metadata),
        )
        for chunk_id, hit in evidence.items()
    ]
    fused.sort(
        key=lambda hit: (
            -hit.score,
            min(hit.component_ranks.values()),
            hit.chunk_id,
        )
    )
    return fused[:top_k]
