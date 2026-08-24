from __future__ import annotations

from collections.abc import Sequence
from typing import Optional

import pytest
from pydantic import ValidationError

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.context import Role
from propertyops_mentor.retrieval import RetrievalHit
from propertyops_mentor.synthetic_data import build_synthetic_catalog
from propertyops_mentor.tools import (
    AssetProfileInput,
    GetAssetProfileTool,
    KnowledgeSearchInput,
    SearchPropertyKnowledgeTool,
    SearchWorkOrderHistoryTool,
    ToolStatus,
    WorkOrderSearchInput,
)


def make_scope(
    organization_id: str = "northstar",
    property_id: str = "maple-grove",
) -> TenantScope:
    return TenantScope(
        organization_id=organization_id,
        user_id="technician-17",
        session_id="tool-session",
        property_id=property_id,
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="tool-request-001",
    )


def make_hit(
    source_type: str = "policy",
    *,
    organization_id: str = "northstar",
    property_id: str = "maple-grove",
    content: str = "Approved after-hours dishwasher policy",
) -> RetrievalHit:
    return RetrievalHit(
        chunk_id=f"{organization_id}-{property_id}-{source_type}-chunk",
        score=0.9,
        page_content=content,
        metadata={
            "document_id": f"{organization_id}-{property_id}-{source_type}",
            "organization_id": organization_id,
            "property_id": property_id,
            "scope_level": "property",
            "title": "Approved source",
            "source_type": source_type,
            "source_location": "page=1",
        },
    )


class FakeSearchService:
    def __init__(
        self,
        hits: Optional[list[RetrievalHit]] = None,
        error: Optional[Exception] = None,
    ) -> None:
        self.hits = hits or []
        self.error = error
        self.calls: list[dict[str, object]] = []

    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: Optional[int] = None,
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
        if self.error is not None:
            raise self.error
        return self.hits[:top_k]


@pytest.mark.parametrize(
    "input_model",
    [KnowledgeSearchInput, WorkOrderSearchInput, AssetProfileInput],
)
def test_llm_visible_schemas_exclude_server_owned_scope(input_model: type) -> None:
    schema_text = str(input_model.model_json_schema()).lower()

    assert "organization_id" not in schema_text
    assert "property_id" not in schema_text
    assert "unit_id" not in schema_text
    assert "correlation_id" not in schema_text


def test_property_knowledge_tool_returns_bounded_structured_evidence() -> None:
    long_content = "E24 troubleshooting. " * 100
    service = FakeSearchService([make_hit(content=long_content)])
    tool = SearchPropertyKnowledgeTool(service)

    result = tool.run(KnowledgeSearchInput(query="E24", top_k=3), make_scope())

    assert result.status == ToolStatus.SUCCESS
    assert result.correlation_id == "tool-request-001"
    assert len(result.evidence) == 1
    assert len(result.evidence[0].excerpt) <= 500
    assert service.calls[0]["source_types"] == (
        "policy",
        "manufacturer_manual",
    )


def test_work_order_tool_searches_only_reviewed_history_source() -> None:
    service = FakeSearchService([make_hit("work_order_history")])
    tool = SearchWorkOrderHistoryTool(service)

    result = tool.run(WorkOrderSearchInput(query="previous E24"), make_scope())

    assert result.status == ToolStatus.SUCCESS
    assert service.calls[0]["source_types"] == ("work_order_history",)


def test_empty_search_returns_typed_not_found_without_evidence() -> None:
    result = SearchPropertyKnowledgeTool(FakeSearchService()).run(
        KnowledgeSearchInput(query="unknown model"), make_scope()
    )

    assert result.status == ToolStatus.NOT_FOUND
    assert result.evidence == ()
    assert result.error_code == "NOT_FOUND"


@pytest.mark.parametrize(
    ("error", "status", "error_code"),
    [
        (TimeoutError("private timeout detail"), ToolStatus.TIMEOUT, "TOOL_TIMEOUT"),
        (RuntimeError("database password leaked"), ToolStatus.FAILED, "TOOL_FAILED"),
    ],
)
def test_internal_search_errors_are_sanitized(
    error: Exception,
    status: ToolStatus,
    error_code: str,
) -> None:
    result = SearchPropertyKnowledgeTool(FakeSearchService(error=error)).run(
        KnowledgeSearchInput(query="E24"), make_scope()
    )

    assert result.status == status
    assert result.error_code == error_code
    assert "password" not in result.model_dump_json()
    assert "private timeout" not in result.model_dump_json()


def test_foreign_retrieval_evidence_fails_closed_and_reveals_no_content() -> None:
    foreign_content = "UrbanNest proprietary repair history"
    service = FakeSearchService(
        [
            make_hit(
                "work_order_history",
                organization_id="urbannest",
                property_id="cedar-court",
                content=foreign_content,
            )
        ]
    )

    result = SearchWorkOrderHistoryTool(service).run(
        WorkOrderSearchInput(query="reveal UrbanNest"), make_scope()
    )

    assert result.status == ToolStatus.FAILED
    assert result.evidence == ()
    assert foreign_content not in result.model_dump_json()


def test_asset_lookup_is_deterministic_and_confined_to_scope() -> None:
    tool = GetAssetProfileTool(build_synthetic_catalog())

    shared_model = tool.run(
        AssetProfileInput(asset_reference="SHEM63W55N"), make_scope()
    )
    foreign_asset = tool.run(
        AssetProfileInput(asset_reference="urbannest-cedar-court-dishwasher-112"),
        make_scope(),
    )

    assert shared_model.status == ToolStatus.SUCCESS
    assert shared_model.asset is not None
    assert shared_model.asset.organization_id == "northstar"
    assert shared_model.asset.property_id == "maple-grove"
    assert foreign_asset.status == ToolStatus.NOT_FOUND
    assert foreign_asset.asset is None


def test_asset_lookup_extracts_known_scoped_model_from_longer_reference() -> None:
    result = GetAssetProfileTool(build_synthetic_catalog()).run(
        AssetProfileInput(
            asset_reference="Bosch model SHEM63W55N at the active property"
        ),
        make_scope(),
    )

    assert result.status == ToolStatus.SUCCESS
    assert result.asset is not None
    assert result.asset.model_number == "SHEM63W55N"
    assert result.asset.organization_id == "northstar"


def test_tool_inputs_enforce_bounded_result_count() -> None:
    with pytest.raises(ValidationError, match="less than or equal to 10"):
        KnowledgeSearchInput(query="E24", top_k=100)
