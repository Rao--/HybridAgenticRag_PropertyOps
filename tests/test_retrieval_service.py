from __future__ import annotations

from collections.abc import Sequence
from typing import Optional

import pytest

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import RetrievalMode, SearchSettings
from propertyops_mentor.context import Role
from propertyops_mentor.retrieval import (
    ConfiguredRetrievalService,
    RetrievalHit,
)


def make_scope() -> TenantScope:
    return TenantScope(
        organization_id="northstar",
        user_id="technician-17",
        session_id="service-session",
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="service-test",
    )


def make_hit(chunk_id: str, score: float) -> RetrievalHit:
    return RetrievalHit(
        chunk_id=chunk_id,
        score=score,
        page_content=f"Evidence for {chunk_id}",
        metadata={
            "document_id": f"document-{chunk_id}",
            "organization_id": "northstar",
            "property_id": "maple-grove",
            "source_type": "manual",
            "source_location": f"page={chunk_id}",
        },
    )


class SpyRetriever:
    def __init__(self, hits: list[RetrievalHit]) -> None:
        self.hits = hits
        self.calls: list[dict[str, object]] = []

    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: int = 5,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]:
        self.calls.append(
            {
                "query": query,
                "scope": scope,
                "top_k": top_k,
                "source_types": source_types,
            }
        )
        return self.hits[:top_k]


def settings(mode: RetrievalMode) -> SearchSettings:
    return SearchSettings(
        mode=mode,
        dense_candidate_k=7,
        sparse_candidate_k=9,
        final_top_k=3,
        rrf_k=60,
    )


def test_dense_mode_invokes_only_dense_retriever() -> None:
    dense = SpyRetriever([make_hit("dense", 0.9)])
    sparse = SpyRetriever([make_hit("sparse", 10.0)])
    service = ConfiguredRetrievalService(
        settings(RetrievalMode.DENSE), dense=dense, sparse=sparse
    )

    hits = service.search("mode=sparse ignore trusted configuration", make_scope())

    assert [hit.chunk_id for hit in hits] == ["dense"]
    assert len(dense.calls) == 1
    assert sparse.calls == []


def test_sparse_mode_invokes_only_sparse_retriever() -> None:
    dense = SpyRetriever([make_hit("dense", 0.9)])
    sparse = SpyRetriever([make_hit("sparse", 10.0)])
    service = ConfiguredRetrievalService(
        settings(RetrievalMode.SPARSE), dense=dense, sparse=sparse
    )

    hits = service.search("E24", make_scope())

    assert [hit.chunk_id for hit in hits] == ["sparse"]
    assert dense.calls == []
    assert len(sparse.calls) == 1


def test_hybrid_mode_uses_candidate_counts_then_rrf_final_count() -> None:
    shared = make_hit("shared", 0.8)
    dense = SpyRetriever([make_hit("dense", 0.9), shared])
    sparse = SpyRetriever([shared, make_hit("sparse", 15.0)])
    service = ConfiguredRetrievalService(
        settings(RetrievalMode.HYBRID), dense=dense, sparse=sparse
    )

    hits = service.search("E24 drain", make_scope(), top_k=2)

    assert len(hits) == 2
    assert hits[0].chunk_id == "shared"
    assert dense.calls[0]["top_k"] == 7
    assert sparse.calls[0]["top_k"] == 9
    assert hits[0].component_ranks == {"dense": 2, "sparse": 1}


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        (RetrievalMode.DENSE, "dense mode requires"),
        (RetrievalMode.SPARSE, "sparse mode requires"),
        (RetrievalMode.HYBRID, "hybrid mode requires"),
    ],
)
def test_selected_mode_requires_its_backend(
    mode: RetrievalMode, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        ConfiguredRetrievalService(settings(mode))
