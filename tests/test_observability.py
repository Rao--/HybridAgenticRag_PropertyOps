from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from propertyops_mentor.observability import (
    InMemoryTraceSink,
    JsonlTraceSink,
    TraceEvent,
    TraceRecorder,
    query_trace_fields,
)
from propertyops_mentor.trace_viewer import format_trace, read_trace


def test_query_trace_fields_hash_without_retaining_raw_prompt() -> None:
    query = "secret resident prompt with Bosch E24"

    fields = query_trace_fields(query)

    assert fields["query_length"] == len(query)
    assert len(str(fields["query_sha256"])) == 64
    assert query not in str(fields)
    assert "query_preview" not in fields


def test_query_preview_requires_explicit_synthetic_label() -> None:
    with pytest.raises(ValidationError, match="synthetic_test_data"):
        TraceEvent(
            correlation_id="request-001",
            layer="retrieval.dense",
            operation="search",
            status="success",
            duration_ms=1.0,
            query_preview="not explicitly synthetic",
        )


def test_trace_event_rejects_arbitrary_secret_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        TraceEvent.model_validate(
            {
                "correlation_id": "request-001",
                "layer": "tool",
                "operation": "search",
                "status": "success",
                "duration_ms": 1.0,
                "api_key": "must-not-be-logged",
            }
        )


def test_jsonl_sink_and_viewer_preserve_one_correlation_trace(
    tmp_path: Path,
) -> None:
    path = tmp_path / "propertyops-trace.jsonl"
    sink = JsonlTraceSink(path, max_bytes=10_000, backup_count=1)
    recorder = TraceRecorder(sink)
    recorder.record(
        correlation_id="request-001",
        layer="authorization",
        operation="authorize_property",
        status="success",
        duration_ms=1.25,
        organization_id="northstar",
        property_id="maple-grove",
    )
    recorder.record(
        correlation_id="request-001",
        layer="tool",
        operation="search_property_knowledge",
        status="not_found",
        duration_ms=3.5,
        organization_id="northstar",
        property_id="maple-grove",
        result_count=0,
        error_code="NOT_FOUND",
        **query_trace_fields("raw prompt must not appear"),
    )
    recorder.record(
        correlation_id="request-002",
        layer="tool",
        operation="other_request",
        status="success",
        duration_ms=1.0,
    )
    sink.close()

    raw_trace = path.read_text(encoding="utf-8")
    events = read_trace(path, "request-001")
    formatted = format_trace("request-001", events)

    assert "raw prompt must not appear" not in raw_trace
    assert len(events) == 2
    assert "other_request" not in formatted
    assert "[AUTHORIZATION]" in formatted
    assert "[TOOL]" in formatted
    assert "search_property_knowledge ... not_found" in formatted


def test_unsafe_correlation_identifier_is_rejected() -> None:
    with pytest.raises(ValidationError, match="String should match pattern"):
        TraceEvent(
            correlation_id="request-001\nforged-event",
            layer="tool",
            operation="search",
            status="success",
            duration_ms=1.0,
        )


def test_request_local_observer_receives_only_events_inside_its_context() -> None:
    sink = InMemoryTraceSink()
    recorder = TraceRecorder(sink)
    observed: list[TraceEvent] = []

    recorder.record(
        correlation_id="request-before",
        layer="authorization",
        operation="authorize_property",
        status="success",
        duration_ms=1,
    )
    with recorder.observe(observed.append):
        recorder.record(
            correlation_id="request-live",
            layer="request_guard",
            operation="authorize_request",
            status="success",
            duration_ms=1,
        )
    recorder.record(
        correlation_id="request-after",
        layer="request_terminal",
        operation="answered",
        status="success",
        duration_ms=1,
    )

    assert [event.correlation_id for event in observed] == ["request-live"]
    assert len(sink.events) == 3


def test_observer_failure_cannot_break_trace_recording() -> None:
    sink = InMemoryTraceSink()
    recorder = TraceRecorder(sink)

    def broken_observer(event: TraceEvent) -> None:
        raise RuntimeError("presentation failure")

    with recorder.observe(broken_observer):
        event = recorder.record(
            correlation_id="request-safe",
            layer="authorization",
            operation="authorize_property",
            status="success",
            duration_ms=1,
        )

    assert event.correlation_id == "request-safe"
    assert len(sink.events) == 1
