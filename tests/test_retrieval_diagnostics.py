from langchain_core.documents import Document

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.context import Role
from propertyops_mentor.retrieval import (
    RetrievalHit,
    catalog_diagnostics,
    retrieval_diagnostics,
    safe_preview,
)


def make_scope() -> TenantScope:
    return TenantScope(
        organization_id="northstar",
        user_id="technician-17",
        session_id="diagnostic-session",
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="diagnostic-test",
    )


def test_safe_preview_is_single_line_and_bounded() -> None:
    preview = safe_preview("first line\nsecond   line " + "x" * 200)

    assert "\n" not in preview
    assert "  " not in preview
    assert len(preview) <= 160
    assert preview.endswith("...")


def test_catalog_diagnostics_show_allowlisted_lineage_and_truncated_text() -> None:
    secret = "must-never-appear"
    full_text = "Approved troubleshooting details " + "x" * 300
    chunk = Document(
        page_content=full_text,
        metadata={
            "organization_id": "northstar",
            "property_id": "maple-grove",
            "source_type": "policy",
            "title": "After-hours response",
            "source_location": "policy_id=after-hours",
            "chunk_id": "northstar-maple-grove-policy-chunk",
            "api_key": secret,
            "vector": [0.1, 0.2],
        },
    )

    output = "\n".join(catalog_diagnostics([chunk]))

    assert "organization=\"northstar\"" in output
    assert "title=\"After-hours response\"" in output
    assert "preview=" in output
    assert full_text not in output
    assert secret not in output
    assert "[0.1, 0.2]" not in output


def test_retrieval_diagnostics_show_rank_score_and_bounded_preview() -> None:
    secret = "must-never-appear"
    full_text = "Retrieved policy content " + "y" * 300
    hit = RetrievalHit(
        chunk_id="northstar-maple-grove-policy-chunk",
        score=0.93456,
        page_content=full_text,
        metadata={
            "organization_id": "northstar",
            "property_id": "maple-grove",
            "source_type": "policy",
            "title": "After-hours response",
            "source_location": "policy_id=after-hours",
            "api_key": secret,
            "values": [0.1, 0.2],
        },
    )

    output = "\n".join(retrieval_diagnostics("scope_a", make_scope(), [hit]))

    assert "rank=1 score=0.9346" in output
    assert "label=\"scope_a\"" in output
    assert full_text not in output
    assert secret not in output
    assert "[0.1, 0.2]" not in output
