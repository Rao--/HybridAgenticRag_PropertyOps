from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from propertyops_mentor.agents import AgentOutcome, AgentResult
from propertyops_mentor.observability import JsonlTraceSink, TraceRecorder
from propertyops_mentor.ui import load_observability_dashboard
from propertyops_mentor.ui.service import LiveOperationsService
from propertyops_mentor.ui.trace_canvas import (
    LiveTraceEventView,
    active_edges,
    render_agentic_canvas,
    render_technical_stack_canvas,
)


REPOSITORY_ROOT = Path(__file__).parents[1]


def record(
    trace: TraceRecorder,
    correlation_id: str,
    layer: str,
    operation: str,
    *,
    status: str = "success",
    duration_ms: float = 1.0,
    **values: object,
) -> None:
    trace.record(
        correlation_id=correlation_id,
        layer=layer,
        operation=operation,
        status=status,
        duration_ms=duration_ms,
        organization_id="northstar",
        property_id="maple-grove",
        unit_id="unit-305",
        **values,
    )


def test_dashboard_aggregates_requests_without_prompt_or_evidence_content(
    tmp_path: Path,
) -> None:
    path = tmp_path / "trace.jsonl"
    sink = JsonlTraceSink(path)
    trace = TraceRecorder(sink)
    record(trace, "ui-answered", "authorization", "authorize_property")
    record(trace, "ui-answered", "request_guard", "authorize_request")
    record(trace, "ui-answered", "agent.model", "decide", duration_ms=20)
    record(
        trace,
        "ui-answered",
        "retrieval.router",
        "search",
        duration_ms=100,
        result_count=2,
        retrieval_mode="hybrid",
    )
    record(
        trace,
        "ui-answered",
        "evidence_guard",
        "validate_answer",
        duration_ms=40,
        claim_count=2,
        supported_claim_count=2,
        unsupported_claim_count=0,
        evidence_guard_call_count=1,
    )
    record(trace, "ui-answered", "agent.terminal", "answered")
    record(
        trace,
        "ui-answered",
        "request_terminal",
        "answered",
        duration_ms=250,
    )
    record(trace, "ui-denied", "authorization", "authorize_property")
    record(
        trace,
        "ui-denied",
        "request_guard",
        "authorize_request",
        status="denied",
        error_code="CROSS_SCOPE_REQUEST",
    )
    record(
        trace,
        "ui-denied",
        "request_terminal",
        "access_denied",
        duration_ms=2,
    )
    # Non-UI smoke/evaluation requests must not enter the user-facing metrics.
    record(trace, "eval-offline", "authorization", "authorize_property")
    sink.close()

    dashboard = load_observability_dashboard(path)

    assert dashboard.request_count == 2
    assert dashboard.completed_count == 2
    assert dashboard.answered_count == 1
    assert dashboard.denied_count == 1
    assert dashboard.unauthorized_downstream_calls == 0
    assert dashboard.mean_retrieval_ms == 100
    assert dashboard.claim_support_rate == 1
    assert dashboard.verified_claim_count == 2
    assert [item.event_count for item in dashboard.stage_metrics][-1] == 2
    rendered = dashboard.model_dump_json()
    assert "organization_id" not in rendered
    assert "property_id" not in rendered
    assert "unit_id" not in rendered
    assert "query" not in rendered
    assert "chunk" not in rendered


def test_dashboard_detects_downstream_activity_after_denial(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    sink = JsonlTraceSink(path)
    trace = TraceRecorder(sink)
    record(
        trace,
        "ui-violation",
        "request_guard",
        "authorize_request",
        status="denied",
        error_code="CROSS_SCOPE_REQUEST",
    )
    record(trace, "ui-violation", "agent.model", "decide")
    record(trace, "ui-violation", "request_terminal", "access_denied")
    sink.close()

    dashboard = load_observability_dashboard(path)

    assert dashboard.unauthorized_downstream_calls == 1


def test_allowed_service_request_records_end_to_end_terminal_metric(
    tmp_path: Path,
) -> None:
    class ClarifyingRunner:
        def run(self, question, scope):
            return AgentResult(
                correlation_id=scope.correlation_id,
                outcome=AgentOutcome.CLARIFY,
                clarification_question="Which error code is displayed?",
                steps_used=1,
                tool_calls_used=0,
                evidence_guard_calls_used=0,
            )

    service = LiveOperationsService(
        tmp_path, {"PROPERTYOPS_TRACE_FILE": "logs/service-trace.jsonl"}
    )
    service._runner = ClarifyingRunner()

    observed = []
    response = service.answer(
        "Help with my assigned dishwasher",
        on_trace_event=observed.append,
    )
    service._sink.close()
    dashboard = load_observability_dashboard(
        tmp_path / "logs/service-trace.jsonl"
    )

    assert response.outcome == "needs_information"
    assert dashboard.request_count == 1
    assert dashboard.clarified_count == 1
    assert dashboard.completed_count == 1
    assert dashboard.mean_duration_ms > 0
    assert [event.layer for event in observed] == [
        "authorization",
        "request_guard",
        "request_terminal",
    ]


def test_observability_screen_renders_live_architecture_without_content() -> None:
    app = AppTest.from_file(str(REPOSITORY_ROOT / "app.py")).run(timeout=15)

    app.radio[0].set_value("Observability").run(timeout=15)

    assert not app.exception
    rendered = "\n".join(item.value for item in app.markdown)
    assert "See every boundary. Measure every safe transition" in rendered
    assert "Watch the bounded agent choose and revisit real capabilities" in rendered
    assert "Unauthorized downstream calls" in rendered
    assert "No prompt or document text retained" in rendered
    assert "Run a traced request" in rendered
    assert "BOUNDED AGENT LOOP" in rendered
    assert "Technical implementation map" in rendered
    assert "PROTECTED RUNTIME PATH" in rendered
    assert "Static map · no additional model calls" in rendered
    assert len(app.selectbox) == 0
    assert "Trace request" in {button.label for button in app.button}


def test_online_ui_does_not_reembed_the_controlled_corpus() -> None:
    service_source = (
        REPOSITORY_ROOT / "src/propertyops_mentor/ui/service.py"
    ).read_text(encoding="utf-8")

    assert "dense.upsert_chunks(chunks)" not in service_source


def trace_event(layer: str, operation: str, status: str = "success"):
    return LiveTraceEventView(
        correlation_id="ui-canvas-test",
        layer=layer,
        operation=operation,
        status=status,
        duration_ms=1,
    )


def test_canvas_shows_real_agentic_rag_fanout_and_return_loop() -> None:
    events = (
        trace_event("authorization", "authorize_property"),
        trace_event("request_guard", "authorize_request"),
        trace_event("agent.decision", "select_search_property_knowledge"),
        trace_event("retrieval.dense", "search"),
        trace_event("retrieval.sparse", "search"),
        trace_event("retrieval.fusion", "reciprocal_rank_fusion"),
    )

    rendered = render_agentic_canvas(
        events,
        agent_model="Qwen/Qwen3-30B-A3B-Instruct-2507",
        verifier_model="deepseek-ai/DeepSeek-V4-Flash-0731",
    )

    assert active_edges(events) == ("dense_fusion", "sparse_fusion")
    assert "PLAN → ACT → OBSERVE → DECIDE" in rendered
    assert "HYBRID RAG RETRIEVAL" in rendered
    assert 'id="dense_fusion" class="journey-line active"' in rendered
    assert 'id="sparse_fusion" class="journey-line active"' in rendered
    assert "preferences only" in rendered
    assert "structured truth" in rendered
    assert "AGENT LLM" in rendered
    assert "Qwen3 30B" in rendered
    assert "Verifier LLM" in rendered
    assert "DeepSeek V4 Flash" in rendered
    assert "1 verifier call maximum" in rendered


def test_technical_stack_canvas_names_runtime_and_bounded_support() -> None:
    rendered = render_technical_stack_canvas(
        agent_model="Qwen/Qwen3-30B-A3B-Instruct-2507",
        verifier_model="deepseek-ai/DeepSeek-V4-Flash-0731",
        embedding_model="Qwen/Qwen3-Embedding-8B",
    )

    assert "Streamlit UI" in rendered
    assert "Python · Pydantic" in rendered
    assert "LangChain · Qwen3 30B" in rendered
    assert "Pinecone" in rendered
    assert "Qwen3 Embedding 8B" in rendered
    assert "BM25" in rendered
    assert "RRF" in rendered
    assert "Nebius · DeepSeek V4 Flash" in rendered
    assert "Mem0" in rendered
    assert "JSONL traces" in rendered
    assert "Pytest + RAG evaluations" in rendered
    assert "no additional model calls" in rendered
    for brand in (
        "streamlit",
        "python",
        "pydantic",
        "langchain",
        "mem0",
        "nebius",
        "pinecone",
        "pytest",
    ):
        assert f'id="brand-{brand}"' in rendered
        assert f'href="#brand-{brand}"' in rendered
    assert "https://" not in rendered


def test_canvas_denial_stops_at_guard_without_activating_agent() -> None:
    events = (
        trace_event("authorization", "authorize_property"),
        trace_event(
            "request_guard", "authorize_request", status="denied"
        ),
        trace_event("request_terminal", "access_denied"),
    )

    rendered = render_agentic_canvas(events)

    assert active_edges(events) == ("guard_denied",)
    assert 'class="journey-node idle" data-node="agent"' in rendered
    assert 'data-node="denied"' in rendered
    assert "no downstream call" in rendered
