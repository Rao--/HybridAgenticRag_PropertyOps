from __future__ import annotations

from pathlib import Path

from propertyops_mentor.authorization import TenantGuard
from propertyops_mentor.config import RetrievalMode, SearchSettings
from propertyops_mentor.context import RequestContext, Role
from propertyops_mentor.observability import JsonlTraceSink, TraceRecorder
from propertyops_mentor.retrieval import (
    ConfiguredRetrievalService,
    TenantBM25Store,
    build_smoke_chunks,
)
from propertyops_mentor.tools import KnowledgeSearchInput, SearchPropertyKnowledgeTool
from propertyops_mentor.trace_viewer import format_trace, read_trace


def test_correlation_flows_from_authorization_through_tool_trace(
    tmp_path: Path,
) -> None:
    path = tmp_path / "trace.jsonl"
    sink = JsonlTraceSink(path, max_bytes=100_000, backup_count=1)
    trace = TraceRecorder(sink)
    context = RequestContext(
        organization_id="northstar",
        user_id="technician-17",
        session_id="session-trace-001",
        role=Role.TECHNICIAN,
        allowed_property_ids={"maple-grove"},
        allowed_units=[{"property_id": "maple-grove", "unit_id": "unit-305"}],
        active_property_id="maple-grove",
        active_unit_id="unit-305",
        correlation_id="end-to-end-request-001",
    )
    scope = TenantGuard.authorize_property(context, trace=trace)
    sparse = TenantBM25Store(build_smoke_chunks(), trace=trace)
    service = ConfiguredRetrievalService(
        SearchSettings(mode=RetrievalMode.SPARSE, final_top_k=3),
        sparse=sparse,
        trace=trace,
    )
    tool = SearchPropertyKnowledgeTool(service, trace=trace)

    result = tool.run(
        KnowledgeSearchInput(query="after-hours dishwasher", top_k=3), scope
    )
    sink.close()

    events = read_trace(path, context.correlation_id)
    formatted = format_trace(context.correlation_id, events)
    raw_trace = path.read_text(encoding="utf-8")

    assert result.status.value == "success"
    assert result.correlation_id == context.correlation_id
    assert {event.layer for event in events} == {
        "authorization",
        "retrieval.sparse",
        "retrieval.router",
        "tool",
    }
    assert all(event.correlation_id == context.correlation_id for event in events)
    assert "after-hours dishwasher" not in raw_trace
    assert result.evidence[0].excerpt not in raw_trace
    assert "[AUTHORIZATION]" in formatted
    assert "[RETRIEVAL.SPARSE]" in formatted
    assert "[RETRIEVAL.ROUTER]" in formatted
    assert "[TOOL]" in formatted
