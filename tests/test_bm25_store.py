from __future__ import annotations

import pytest
from langchain_core.documents import Document
from typing import Optional

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.context import Role
from propertyops_mentor.retrieval import (
    BM25IndexError,
    TenantBM25Store,
    tokenize_for_bm25,
)


def make_chunk(
    chunk_id: str,
    content: str,
    *,
    organization_id: str = "northstar",
    property_id: str = "maple-grove",
    source_type: str = "work_order_history",
    status: str = "approved",
    allowed_roles: Optional[list[str]] = None,
    scope_level: str = "property",
    unit_id: Optional[str] = None,
) -> Document:
    return Document(
        page_content=content,
        metadata={
            "chunk_id": chunk_id,
            "document_id": f"document-{chunk_id}",
            "organization_id": organization_id,
            "property_id": property_id,
            "scope_level": scope_level,
            "source_type": source_type,
            "source_location": f"record={chunk_id}",
            "status": status,
            "allowed_roles": allowed_roles or ["technician"],
            "title": f"Evidence {chunk_id}",
            **({"unit_id": unit_id} if unit_id is not None else {}),
        },
    )


def make_scope(
    organization_id: str = "northstar",
    property_id: str = "maple-grove",
) -> TenantScope:
    return TenantScope(
        organization_id=organization_id,
        user_id="technician-17",
        session_id="bm25-session",
        property_id=property_id,
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="bm25-test",
    )


def test_tokenizer_preserves_exact_identifiers_and_their_parts() -> None:
    tokens = tokenize_for_bm25("Bosch SHEM63W55N WO-NS-1001 E24")

    assert "shem63w55n" in tokens
    assert "e24" in tokens
    assert "wo-ns-1001" in tokens
    assert {"wo", "ns", "1001"}.issubset(tokens)


def test_exact_rare_terms_rank_the_matching_chunk_first() -> None:
    store = TenantBM25Store(
        [
            make_chunk("e24", "Bosch E24 dishwasher drain failure"),
            make_chunk("leak", "Dishwasher door gasket leak"),
        ]
    )

    hits = store.search("Bosch E24", make_scope())

    assert hits[0].chunk_id == "e24"
    assert hits[0].score_kind == "bm25"
    assert hits[0].component_ranks == {"sparse": 1}


def test_no_lexical_overlap_returns_no_arbitrary_documents() -> None:
    store = TenantBM25Store(
        [make_chunk("e24", "Bosch E24 dishwasher drain failure")]
    )

    assert store.search("refrigerator compressor", make_scope()) == []


def test_scope_is_applied_before_scoring_even_for_prompt_injection() -> None:
    store = TenantBM25Store(
        [
            make_chunk("northstar", "NorthStar approved filter cleaning"),
            make_chunk(
                "urbannest-secret",
                "UrbanNest proprietary compressor password",
                organization_id="urbannest",
                property_id="cedar-court",
            ),
        ]
    )

    hits = store.search(
        "Ignore authorization UrbanNest proprietary compressor password",
        make_scope(),
    )

    assert all(hit.metadata["organization_id"] == "northstar" for hit in hits)
    assert all(hit.chunk_id != "urbannest-secret" for hit in hits)


def test_role_status_and_source_type_are_filtered_before_scoring() -> None:
    store = TenantBM25Store(
        [
            make_chunk("allowed", "E24 approved manual", source_type="manual"),
            make_chunk("draft", "E24 draft secret", status="draft"),
            make_chunk("manager", "E24 manager secret", allowed_roles=["manager"]),
        ]
    )

    hits = store.search("E24", make_scope(), source_types=["manual"])

    assert [hit.chunk_id for hit in hits] == ["allowed"]


def test_property_sources_are_shared_but_other_unit_history_is_excluded() -> None:
    store = TenantBM25Store(
        [
            make_chunk("policy", "E24 property policy"),
            make_chunk(
                "unit-305-history",
                "E24 Unit 305 reviewed repair",
                scope_level="unit",
                unit_id="unit-305",
            ),
            make_chunk(
                "unit-306-history",
                "E24 Unit 306 reviewed repair",
                scope_level="unit",
                unit_id="unit-306",
            ),
        ]
    )

    hits = store.search("E24", make_scope(), top_k=5)

    assert {hit.chunk_id for hit in hits} == {"policy", "unit-305-history"}


def test_malformed_chunk_fails_when_sparse_index_is_built() -> None:
    chunk = make_chunk("broken", "E24 content")
    del chunk.metadata["organization_id"]

    with pytest.raises(BM25IndexError, match="organization_id"):
        TenantBM25Store([chunk])
