from __future__ import annotations

import pytest
from typing import Optional

from propertyops_mentor.retrieval import (
    FusionError,
    RetrievalHit,
    reciprocal_rank_fusion,
)


def make_hit(
    chunk_id: str, score: float, content: Optional[str] = None
) -> RetrievalHit:
    return RetrievalHit(
        chunk_id=chunk_id,
        score=score,
        page_content=content or f"Evidence for {chunk_id}",
        metadata={
            "document_id": f"document-{chunk_id}",
            "organization_id": "northstar",
            "property_id": "maple-grove",
            "source_type": "manual",
            "source_location": f"page={chunk_id}",
        },
    )


def test_rrf_uses_rank_positions_and_combines_duplicate_evidence() -> None:
    shared = make_hit("shared", 0.81)
    dense_only = make_hit("dense-only", 0.99)
    sparse_only = make_hit("sparse-only", 42.0)

    hits = reciprocal_rank_fusion(
        {
            "dense": [dense_only, shared],
            "sparse": [shared, sparse_only],
        },
        top_k=3,
        rrf_k=60,
    )

    assert [hit.chunk_id for hit in hits] == [
        "shared",
        "dense-only",
        "sparse-only",
    ]
    assert hits[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert hits[0].score_kind == "rrf"
    assert hits[0].component_ranks == {"dense": 2, "sparse": 1}
    assert hits[0].component_scores == {"dense": 0.81, "sparse": 0.81}


def test_rrf_does_not_add_incomparable_backend_scores() -> None:
    dense = make_hit("dense", 0.95)
    sparse = make_hit("sparse", 1_000.0)

    hits = reciprocal_rank_fusion(
        {"dense": [dense], "sparse": [sparse]}, top_k=2, rrf_k=60
    )

    assert hits[0].score == pytest.approx(1 / 61)
    assert hits[1].score == pytest.approx(1 / 61)


def test_conflicting_same_id_content_fails_closed() -> None:
    with pytest.raises(FusionError, match="conflicting content or lineage"):
        reciprocal_rank_fusion(
            {
                "dense": [make_hit("same", 0.9, "Dense content")],
                "sparse": [make_hit("same", 10.0, "Different sparse content")],
            }
        )


def test_duplicate_id_inside_one_component_fails_loudly() -> None:
    hit = make_hit("same", 0.9)

    with pytest.raises(FusionError, match="duplicate chunk_id"):
        reciprocal_rank_fusion({"dense": [hit, hit]})
