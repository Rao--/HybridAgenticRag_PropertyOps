from __future__ import annotations

from typing import Optional

import pytest
from pydantic import BaseModel

from propertyops_mentor.agents import AgentToolCallError, AgentToolRegistry
from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.context import Role
from propertyops_mentor.tools import (
    AssetProfileInput,
    AssetToolResult,
    KnowledgeSearchInput,
    ToolStatus,
)
from propertyops_mentor.memory import MemorySearchInput, MemorySearchResult, MemoryStatus
from propertyops_mentor.observability import InMemoryTraceSink, TraceRecorder


class FakeTool:
    name = "get_asset_profile"
    input_model = AssetProfileInput

    def __init__(self) -> None:
        self.calls = 0

    def run(self, request: BaseModel, scope: TenantScope) -> AssetToolResult:
        self.calls += 1
        return AssetToolResult(
            correlation_id=scope.correlation_id,
            status=ToolStatus.NOT_FOUND,
            error_code="NOT_FOUND",
        )


def make_scope() -> TenantScope:
    return TenantScope(
        organization_id="northstar",
        user_id="technician-17",
        session_id="registry-session",
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="registry-test",
    )


def test_registry_schema_exposes_only_llm_visible_input() -> None:
    definition = AgentToolRegistry([FakeTool()]).model_tool_definitions()[0]
    schema_text = str(definition).lower()

    assert "asset_reference" in schema_text
    assert "organization_id" not in schema_text
    assert "property_id" not in schema_text
    assert "correlation_id" not in schema_text


def test_registry_rejects_extra_tenant_argument_before_execution() -> None:
    tool = FakeTool()
    registry = AgentToolRegistry([tool])

    with pytest.raises(AgentToolCallError, match="invalid tool arguments"):
        registry.validate_call(
            "get_asset_profile",
            {
                "asset_reference": "SHEM63W55N",
                "organization_id": "urbannest",
            },
        )

    assert tool.calls == 0


def test_canonical_signature_is_stable_for_equivalent_arguments() -> None:
    registry = AgentToolRegistry([FakeTool()])

    first = registry.validate_call(
        "get_asset_profile", {"asset_reference": "SHEM63W55N"}
    )
    second = registry.validate_call(
        "get_asset_profile", {"asset_reference": "SHEM63W55N"}
    )

    assert first.signature == second.signature


def test_unknown_tool_is_rejected() -> None:
    with pytest.raises(AgentToolCallError, match="unknown tool"):
        AgentToolRegistry([FakeTool()]).validate_call("delete_all_data", {})


def test_unapproved_tool_cannot_be_registered() -> None:
    class UnapprovedTool(FakeTool):
        name = "run_shell_command"
        input_model = KnowledgeSearchInput

    with pytest.raises(ValueError, match="unapproved agent tool"):
        AgentToolRegistry([UnapprovedTool()])


def test_memory_tool_schema_has_query_but_no_identity_fields() -> None:
    class MemoryTool:
        name = "get_relevant_memory"
        input_model = MemorySearchInput

        def run(self, request, scope):
            return MemorySearchResult(
                correlation_id=scope.correlation_id,
                status=MemoryStatus.NOT_FOUND,
                error_code="MEMORY_NOT_FOUND",
            )

    definition = AgentToolRegistry([MemoryTool()]).model_tool_definitions()[0]
    schema_text = str(definition).lower()

    assert "query" in schema_text
    assert "organization_id" not in schema_text
    assert "user_id" not in schema_text
    assert "session_id" not in schema_text


def test_registry_propagates_trace_observer_context_into_tool_thread() -> None:
    sink = InMemoryTraceSink()
    trace = TraceRecorder(sink)
    observed = []

    class TracedAssetTool(FakeTool):
        def run(self, request, scope):
            trace.record(
                correlation_id=scope.correlation_id,
                layer="tool.worker",
                operation="get_asset_profile",
                status="success",
                duration_ms=1,
            )
            return super().run(request, scope)

    registry = AgentToolRegistry([TracedAssetTool()])
    call = registry.validate_call(
        "get_asset_profile", {"asset_reference": "SHEM63W55N"}
    )

    with trace.observe(observed.append):
        registry.execute(call, make_scope(), timeout_seconds=1)

    assert [event.layer for event in observed] == ["tool.worker"]
