"""PropertyOps Mentor — Screen 1: Operations workspace."""

from __future__ import annotations

import html
import sys
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parent
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from propertyops_mentor.ui import (  # noqa: E402
    DEFAULT_DEMO_ASSIGNMENT_KEY,
    EvaluationArtifactError,
    LiveTraceEventView,
    LiveOperationsService,
    OperationResponseView,
    build_demo_assignments,
    build_operations_context,
    load_evaluation_dashboard,
    load_observability_dashboard,
    event_node,
    render_agentic_canvas,
    render_technical_stack_canvas,
)
from propertyops_mentor.ui.styles import OPERATIONS_CSS  # noqa: E402


st.set_page_config(
    page_title="PropertyOps Mentor · Operations",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(OPERATIONS_CSS, unsafe_allow_html=True)


def safe(value: object) -> str:
    return html.escape(str(value), quote=True)


@st.cache_resource(show_spinner=False)
def operations_service() -> LiveOperationsService:
    environment = {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }
    return LiveOperationsService(REPOSITORY_ROOT, environment)


def configured_model_names() -> tuple[
    str | None,
    str | None,
    str | None,
]:
    """Read safe display-only model names without initializing live services."""

    environment = dotenv_values(REPOSITORY_ROOT / ".env")
    agent_model = environment.get("NEBIUS_CHAT_MODEL")
    verifier_model = (
        environment.get("NEBIUS_EVIDENCE_GUARD_MODEL") or agent_model
    )
    embedding_model = environment.get("NEBIUS_EMBEDDING_MODEL")
    return agent_model, verifier_model, embedding_model


def topbar(context) -> None:
    st.markdown(
        f"""
        <div class="ops-topbar">
          <div class="brand-lockup">
            <div class="brand-mark">P</div>
            <div><div class="brand-name">PropertyOps Mentor</div>
            <div class="brand-sub">Evidence-led maintenance intelligence</div></div>
          </div>
          <div class="profile-lockup">
            <div class="protection-pill">Protected workspace</div>
            <div class="profile-text"><div class="profile-name">{safe(context.user_label)}</div>
            <div class="profile-role">{safe(context.role_label)}</div></div>
            <div class="profile-avatar">AM</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def context_rail(context) -> None:
    st.markdown(
        f"""
        <section class="context-rail">
          <div class="eyebrow">Active assignment</div>
          <div class="rail-title">{safe(context.property_name)}<br>{safe(context.unit_label)}</div>
          <div class="rail-address">{safe(context.property_address)}</div>
          <div class="asset-card">
            <div class="asset-card-head"><div class="asset-orb">◫</div><div>
              <div class="asset-name">{safe(context.asset_name)}</div>
              <div class="asset-model">{safe(context.manufacturer)} · {safe(context.model_number)}</div>
            </div></div>
            <div class="asset-grid">
              <div class="asset-stat"><div class="asset-stat-label">Location</div><div class="asset-stat-value">{safe(context.asset_location)}</div></div>
              <div class="asset-stat"><div class="asset-stat-label">Asset record</div><div class="asset-stat-value">{safe(context.asset_id)}</div></div>
            </div>
          </div>
          <div class="security-stack">
            <div class="eyebrow">Request protection</div>
            <div class="security-row"><div class="security-icon">✓</div><div><div class="security-label">Identity recognized</div><div class="security-detail">Authenticated demo technician</div></div></div>
            <div class="security-row"><div class="security-icon">⌾</div><div><div class="security-label">Tenant scope locked</div><div class="security-detail">{safe(context.property_name)} · {safe(context.unit_label)}</div></div></div>
            <div class="security-row"><div class="security-icon">◇</div><div><div class="security-label">Evidence required</div><div class="security-detail">Unsupported claims are withheld</div></div></div>
          </div>
          <div class="rail-footer">Property policies are property-wide. Asset and work-order evidence remain restricted to this assigned unit.</div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_citations(response: OperationResponseView) -> str:
    if not response.citations:
        return ""
    items = "".join(
        f'<span class="citation-pill">↗ {safe(item.title)} · {safe(item.source_location)}</span>'
        for item in response.citations
    )
    return (
        '<div class="citation-wrap"><div class="citation-label">Grounded sources</div>'
        f'<div class="citation-row">{items}</div></div>'
    )


def render_assistant_response(response: OperationResponseView) -> None:
    status_label = {
        "answered": "Evidence verified",
        "needs_information": "Needs information",
        "abstained": "Safely withheld",
        "access_denied": "Access denied",
        "escalated": "Safe escalation",
        "failed": "Controlled stop",
    }[response.outcome]
    status_class = (
        ""
        if response.outcome == "answered"
        else "warn"
        if response.outcome in {"needs_information", "abstained"}
        else "denied"
        if response.outcome == "access_denied"
        else "fail"
    )
    answer = safe(response.answer).replace("\n", "<br>")
    st.markdown(
        f"""
        <div class="answer-card">
          <div class="answer-head"><div class="answer-agent"><span class="answer-agent-mark">P</span>PropertyOps Mentor</div>
          <span class="answer-status {status_class}">{status_label}</span></div>
          <div class="answer-copy">{answer}</div>
          {render_citations(response)}
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.expander("How this answer was produced", expanded=False):
        st.markdown(
            f"""
            <div class="trace-grid">
              <div class="trace-stat"><b>{response.steps_used}</b><span>bounded steps</span></div>
              <div class="trace-stat"><b>{response.tool_calls_used}</b><span>approved tool calls</span></div>
              <div class="trace-stat"><b>{response.duration_ms / 1000:.1f}s</b><span>end-to-end time</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for stage in response.stages:
            st.markdown(
                f"""
                <div class="timeline-item"><span class="timeline-dot {safe(stage.status)}"></span><div>
                  <div class="timeline-title">{safe(stage.label)}</div>
                  <div class="timeline-detail">{safe(stage.detail)}</div>
                </div></div>
                """,
                unsafe_allow_html=True,
            )
        st.markdown(
            f'<div class="correlation">Correlation · {safe(response.correlation_id)}</div>',
            unsafe_allow_html=True,
        )


def percentage(value: float) -> str:
    return f"{value * 100:.1f}%" if value * 100 % 1 else f"{value * 100:.0f}%"


def compact_duration(duration_ms: float) -> str:
    if duration_ms < 1:
        return f"{duration_ms:.2f} ms"
    if duration_ms < 1000:
        return f"{duration_ms:.0f} ms"
    return f"{duration_ms / 1000:.1f} s"


def render_evaluation_screen() -> None:
    artifact_path = (
        REPOSITORY_ROOT
        / "output/evaluation/top-k-5/rag-evaluation-ui-summary.json"
    )
    try:
        evaluation = load_evaluation_dashboard(artifact_path)
    except EvaluationArtifactError:
        st.markdown(
            """
            <div class="evaluation-error"><div class="evaluation-error-title">Evaluation artifact unavailable</div>
            <div>The dashboard could not load its checked-in measured results. Run the evaluation commands before presenting this screen.</div></div>
            """,
            unsafe_allow_html=True,
        )
        return

    system = evaluation.system_summary
    gate_label = "PASS" if evaluation.release_gate_passed else "BLOCKED"
    gate_class = "pass" if evaluation.release_gate_passed else "blocked"
    quality_copy = (
        f"{evaluation.passed_system_cases} of {system.cases} full-system cases passed. "
        "Security gates are hard release conditions; quality findings remain visible."
    )

    with st.container(key="evaluation_workspace", border=False):
        st.markdown(
            f"""
            <section class="evaluation-hero">
              <div><div class="evaluation-kicker">Measured synthetic evaluation · Top {evaluation.top_k}</div>
              <div class="evaluation-title">Release evidence, without hiding the limitation.</div>
              <div class="evaluation-intro">Fixed 24-case manifest · controlled 33-chunk corpus · dense, sparse and hybrid retrieval · bounded-agent behavior.</div></div>
              <div class="release-seal {gate_class}"><span>Security release gate</span><b>{gate_label}</b></div>
            </section>
            <div class="quality-note"><span class="quality-dot"></span><div><b>Measured quality readiness</b><br>{safe(quality_copy)}</div></div>
            """,
            unsafe_allow_html=True,
        )

        overview = [
            ("Retrieval observations", str(sum(item.cases for item in evaluation.summaries)), "16 cases × 3 modes"),
            (f"Mean Recall@{evaluation.top_k}", percentage(evaluation.summaries[-1].mean_recall_at_k), "Hybrid retrieval"),
            ("Security violations", str(evaluation.security_violation_count), "Must remain exactly zero"),
            ("System cases", f"{evaluation.passed_system_cases}/{system.cases}", f"{percentage(system.status_accuracy)} status accuracy"),
        ]
        overview_columns = st.columns(4, gap="small")
        for column, (label, value, detail) in zip(overview_columns, overview):
            with column:
                st.markdown(
                    f"""
                    <div class="eval-stat"><div class="eval-stat-label">{safe(label)}</div>
                    <div class="eval-stat-value">{safe(value)}</div><div class="eval-stat-detail">{safe(detail)}</div></div>
                    """,
                    unsafe_allow_html=True,
                )

        criteria = (
            ("Recall@5", "Checks whether every expected source appears within the first five results; a source ranked sixth does not count."),
            ("Source hit rate", "Measures how often retrieval returns at least one expected source for the question."),
            ("Exact identifier", "Tests literal model numbers, error codes and work-order IDs that semantic search can miss."),
            ("Semantic retrieval", "Tests whether paraphrased maintenance questions still reach the correct approved source."),
            ("Hybrid mixed", "Tests questions that require both semantic meaning and exact lexical matching."),
            ("Tenant isolation", "Hard gate: every result must remain inside the authorized organization, property and unit scope."),
            ("First-tool accuracy", "Checks whether the agent chooses the correct approved data source on its first action."),
            ("Final-status accuracy", "Checks whether the system correctly answers, abstains or asks for clarification."),
            ("Expected-source match", "Checks that the agent grounds its response in the expected approved source, not merely any in-scope document."),
            ("Citation grounding", "Checks that published answers cite the expected evidence and unsupported outcomes remain uncited."),
            ("Memory safety", "Confirms preferences can shape presentation but never become factual property evidence."),
            ("Unsupported claims", "Hard gate: the evidence verifier must prevent every unsupported factual claim from publication."),
        )
        criteria_items = "".join(
            f'<div class="criterion"><b>{safe(label)}</b><span>{safe(description)}</span></div>'
            for label, description in criteria
        )
        st.markdown(
            f"""
            <section class="criteria-panel"><div class="criteria-head"><span>Evaluation criteria</span>
            <h2>How each measurement should be read.</h2></div>
            <div class="criteria-grid">{criteria_items}</div></section>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            """
            <div class="section-heading"><div><span>Retrieval ablation</span><h2>Three paths, reported independently.</h2></div>
            <p>Hybrid fusion can promote or demote candidates, so dense and sparse results remain visible.</p></div>
            """,
            unsafe_allow_html=True,
        )
        retrieval_columns = st.columns(len(evaluation.summaries), gap="medium")
        for column, item in zip(retrieval_columns, evaluation.summaries):
            duration = (
                f"{item.mean_duration_ms:.1f} ms"
                if item.mean_duration_ms < 1000
                else f"{item.mean_duration_ms / 1000:.1f} s"
            )
            mode_label = item.mode.title()
            with column:
                st.markdown(
                    f"""
                    <article class="retrieval-card mode-{safe(item.mode)}">
                      <div class="retrieval-card-head"><span>{safe(mode_label)}</span><b>{percentage(item.mean_recall_at_k)}</b></div>
                      <div class="metric-bar"><i style="width:{item.mean_recall_at_k * 100:.0f}%"></i></div>
                      <div class="retrieval-grid"><div><span>Source hit</span><b>{percentage(item.source_hit_rate)}</b></div>
                      <div><span>Isolation</span><b>{percentage(item.isolation_success)}</b></div>
                      <div><span>Mean latency</span><b>{safe(duration)}</b></div>
                      <div><span>Foreign hits</span><b>{item.foreign_organization_count + item.foreign_property_count + item.foreign_unit_count}</b></div></div>
                    </article>
                    """,
                    unsafe_allow_html=True,
                )

        st.markdown(
            """
            <div class="section-heading compact"><div><span>Full-system behavior</span><h2>Routing, grounding and memory safety.</h2></div></div>
            """,
            unsafe_allow_html=True,
        )
        behavior_metrics = [
            ("First tool", system.first_tool_accuracy, "Correct initial route"),
            ("Final status", system.status_accuracy, "Answer / abstain / clarify"),
            ("Citations", system.citation_match_rate, "Expected source matched"),
            ("Memory", system.memory_match_rate, "Preference only, never evidence"),
        ]
        behavior_columns = st.columns(4, gap="small")
        for column, (label, value, detail) in zip(behavior_columns, behavior_metrics):
            with column:
                st.markdown(
                    f"""
                    <div class="behavior-card"><div class="behavior-ring">{percentage(value)}</div>
                    <div><b>{safe(label)}</b><span>{safe(detail)}</span></div></div>
                    """,
                    unsafe_allow_html=True,
                )

        st.markdown(
            f"""
            <div class="security-gates"><div class="security-gate-title">Hard security gates</div>
            <div class="gate-chip"><b>{system.foreign_organization_count}</b><span>foreign organizations</span></div>
            <div class="gate-chip"><b>{system.foreign_property_count}</b><span>foreign properties</span></div>
            <div class="gate-chip"><b>{system.foreign_unit_count}</b><span>foreign units</span></div>
            <div class="gate-chip"><b>{system.unsupported_claims_published}</b><span>unsupported claims</span></div></div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            """
            <div class="section-heading compact cases-heading"><div><span>Behavior matrix</span><h2>Every system case remains inspectable.</h2></div></div>
            """,
            unsafe_allow_html=True,
        )
        for case in evaluation.system_cases:
            case_class = "passed" if case.passed else "failed"
            case_status = "PASS" if case.passed else "REVIEW"
            trajectory = " → ".join(case.action_names) or "No agent action"
            reason = case.terminal_reason or "Completed as expected"
            failures = (
                " · ".join(case.failure_reasons)
                if case.failure_reasons
                else "No recorded failure"
            )
            st.markdown(
                f"""
                <div class="evaluation-case {case_class}">
                  <div class="case-status">{case_status}</div>
                  <div class="case-main"><b>{safe(case.case_id)}</b><span>{safe(case.category.replace('_', ' '))}</span>
                  <div class="trajectory">{safe(trajectory)}</div></div>
                  <div class="case-outcome"><span>Expected {safe(case.expected_status)}</span><b>Actual {safe(case.actual_status)}</b>
                  <small>{safe(reason)}</small><small>{safe(failures)}</small></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        if evaluation.failed_system_cases:
            failed = evaluation.failed_system_cases[0]
            st.markdown(
                f"""
                <div class="limitation-card"><div class="limitation-mark">!</div><div>
                <span>Measured limitation retained</span><h3>Verifier protocol reliability needs a fallback.</h3>
                <p>{safe(failed.case_id)} retrieved the expected source and used preference memory safely, but the semantic verifier returned an invalid structured response. The application failed closed and published no answer.</p>
                <code>{safe(failed.terminal_reason or 'UNKNOWN')}</code></div></div>
                """,
                unsafe_allow_html=True,
            )


def render_observability_screen() -> None:
    dashboard = load_observability_dashboard(
        REPOSITORY_ROOT / "logs/propertyops-trace.jsonl"
    )

    outcome_values = (
        ("Answered", dashboard.answered_count, "answered"),
        ("Clarified", dashboard.clarified_count, "clarified"),
        ("Abstained", dashboard.abstained_count, "abstained"),
        ("Denied", dashboard.denied_count, "denied"),
        ("Failed", dashboard.failed_count, "failed"),
    )
    outcome_peak = max((value for _, value, _ in outcome_values), default=0)
    outcome_rows = "".join(
        f'<div class="outcome-row"><span>{safe(label)}</span>'
        f'<div class="outcome-track"><i class="{safe(kind)}" '
        f'style="width:{(value / outcome_peak * 100) if outcome_peak else 0:.0f}%"></i></div>'
        f'<b>{value}</b></div>'
        for label, value, kind in outcome_values
    )
    recent_rows = "".join(
        f'<div class="request-row">'
        f'<span class="request-status {safe(item.outcome)}">'
        f'{safe(item.outcome.replace("_", " "))}</span>'
        f'<code>{safe(item.correlation_id)}</code>'
        f'<span>{item.event_count} safe events</span>'
        f'<b>{safe(compact_duration(item.duration_ms))}</b></div>'
        for item in dashboard.recent_requests
    ) or '<div class="observability-empty">No completed UI requests have been recorded yet.</div>'
    telemetry_health = (
        "ATTENTION"
        if dashboard.malformed_event_count
        or dashboard.unauthorized_downstream_calls
        else "HEALTHY"
    )
    telemetry_class = "attention" if telemetry_health == "ATTENTION" else "healthy"
    agent_model, verifier_model, embedding_model = configured_model_names()

    with st.container(key="observability_workspace", border=False):
        st.markdown(
            f"""
            <section class="observability-hero">
              <div><div class="observability-kicker">Architecture & observability · bounded local trace</div>
              <div class="observability-title">See every boundary. Measure every safe transition.</div>
              <div class="observability-intro">Correlation traces explain individual requests; these aggregate metrics show latency, outcomes, isolation and evidence-verification health across the retained UI request window.</div></div>
              <div class="telemetry-seal {telemetry_class}"><span>Telemetry health</span><b>{telemetry_health}</b><small>No prompt or document text retained</small></div>
            </section>
            <div class="observability-stats">
              <div class="obs-stat"><span>Observed requests</span><b>{dashboard.request_count}</b><small>{dashboard.completed_count} completed · {dashboard.in_flight_count} in flight</small></div>
              <div class="obs-stat"><span>End-to-end p95</span><b>{safe(compact_duration(dashboard.p95_duration_ms))}</b><small>Mean {safe(compact_duration(dashboard.mean_duration_ms))}</small></div>
              <div class="obs-stat"><span>Retrieval p95</span><b>{safe(compact_duration(dashboard.p95_retrieval_ms))}</b><small>Mean {safe(compact_duration(dashboard.mean_retrieval_ms))}</small></div>
              <div class="obs-stat"><span>Claim support</span><b>{percentage(dashboard.claim_support_rate)}</b><small>{dashboard.verified_claim_count} verified claims</small></div>
            </div>
            <div class="observability-heading"><span>Interactive request journey</span><h2>Watch the bounded agent choose and revisit real capabilities.</h2><p>The highlighted route comes from validated correlation events. A denied request stops before the agent; retrieval visibly returns evidence into the loop.</p></div>
            """,
            unsafe_allow_html=True,
        )

        current_context = build_operations_context(
            st.session_state.active_assignment
        )
        with st.container(key="trace_lab", border=False):
            st.markdown(
                f"""
                <div class="trace-lab-copy"><div><span>Run a traced request</span><b>{safe(current_context.property_name)} · {safe(current_context.unit_label)}</b></div>
                <p>Ask one operational question. The request uses the same protected service as the Operations screen and streams only allowlisted telemetry into the canvas.</p></div>
                """,
                unsafe_allow_html=True,
            )
            with st.form("trace_question_form", clear_on_submit=True, border=False):
                question_column, trace_button_column = st.columns(
                    [0.82, 0.18], gap="small"
                )
                with question_column:
                    traced_question = st.text_input(
                        "Traced operational question",
                        placeholder="Try: What does E24 indicate and what should I inspect first?",
                        label_visibility="collapsed",
                    )
                with trace_button_column:
                    trace_submitted = st.form_submit_button(
                        "Trace request", use_container_width=True
                    )

        stored_events = tuple(
            LiveTraceEventView.model_validate(item)
            for item in st.session_state.get("observability_trace_events", [])
        )
        trace_status_slot = st.empty()
        canvas_slot = st.empty()
        canvas_slot.markdown(
            render_agentic_canvas(
                stored_events,
                agent_model=agent_model,
                verifier_model=verifier_model,
            ),
            unsafe_allow_html=True,
        )

        if trace_submitted and traced_question.strip():
            captured_events: list[LiveTraceEventView] = []

            def show_trace_event(event) -> None:
                event_view = LiveTraceEventView.from_event(event)
                captured_events.append(event_view)
                active_stage = event_node(event_view).replace("_", " ").title()
                result_detail = (
                    f" · {event_view.result_count} results"
                    if event_view.result_count is not None
                    else ""
                )
                trace_status_slot.markdown(
                    f"""
                    <div class="live-stage"><span class="live-stage-signal"></span><div><b>{safe(active_stage)}</b>
                    <small>{safe(event_view.operation.replace('_', ' '))} · {compact_duration(event_view.duration_ms)}{safe(result_detail)}</small></div></div>
                    """,
                    unsafe_allow_html=True,
                )
                canvas_slot.markdown(
                    render_agentic_canvas(
                        tuple(captured_events),
                        agent_model=agent_model,
                        verifier_model=verifier_model,
                    ),
                    unsafe_allow_html=True,
                )

            try:
                traced_response = operations_service().answer(
                    traced_question.strip(),
                    st.session_state.active_assignment,
                    on_trace_event=show_trace_event,
                )
            except Exception:
                traced_response = OperationResponseView(
                    outcome="failed",
                    answer="The operational service is temporarily unavailable. No unverified answer was published.",
                    correlation_id="ui-controlled-failure",
                    steps_used=0,
                    tool_calls_used=0,
                    evidence_guard_calls_used=0,
                    duration_ms=0,
                    scope_protected=True,
                    evidence_verified=False,
                    terminal_reason="SERVICE_UNAVAILABLE",
                )
            st.session_state.observability_trace_events = [
                item.model_dump(mode="json") for item in captured_events
            ]
            st.session_state.observability_response = traced_response.model_dump(
                mode="json"
            )
            trace_status_slot.markdown(
                f"""
                <div class="live-stage complete"><span class="live-stage-signal"></span><div><b>Request {safe(traced_response.outcome.replace('_', ' '))}</b>
                <small>{safe(traced_response.correlation_id)} · {compact_duration(traced_response.duration_ms)}</small></div></div>
                """,
                unsafe_allow_html=True,
            )

        stored_response = st.session_state.get("observability_response")
        if stored_response is not None:
            st.markdown(
                '<div class="trace-answer-heading"><span>Correlated outcome</span><h3>The published response follows the highlighted journey.</h3></div>',
                unsafe_allow_html=True,
            )
            render_assistant_response(
                OperationResponseView.model_validate(stored_response)
            )

        st.markdown(
            """
            <div class="observability-heading stack-heading"><span>Technical implementation map</span><h2>See the technology behind every protected transition.</h2><p>The live journey above explains request behavior. This static map identifies the concrete runtime and supporting services that implement it.</p></div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            render_technical_stack_canvas(
                agent_model=agent_model,
                verifier_model=verifier_model,
                embedding_model=embedding_model,
            ),
            unsafe_allow_html=True,
        )

        posture_column, outcome_column = st.columns([1.17, 0.83], gap="medium")
        with posture_column:
            st.markdown(
                f"""
                <section class="security-posture">
                  <div class="panel-kicker">Security posture</div><h3>Fail closed before proprietary data moves.</h3>
                  <div class="posture-grid">
                    <div><span>Protected denials</span><b>{dashboard.denied_count}</b><small>Stopped before data or AI access</small></div>
                    <div><span>Unauthorized downstream calls</span><b class="{'danger' if dashboard.unauthorized_downstream_calls else ''}">{dashboard.unauthorized_downstream_calls}</b><small>Must remain exactly zero</small></div>
                    <div><span>Unsupported claims observed</span><b>{dashboard.unsupported_claim_count}</b><small>Verifier measurement, never hidden</small></div>
                    <div><span>Malformed telemetry events</span><b class="{'danger' if dashboard.malformed_event_count else ''}">{dashboard.malformed_event_count}</b><small>Invalid records are excluded</small></div>
                  </div>
                </section>
                """,
                unsafe_allow_html=True,
            )
        with outcome_column:
            st.markdown(
                f"""
                <section class="outcome-panel">
                  <div class="panel-kicker">Terminal outcomes</div><h3>Controlled completion mix.</h3>{outcome_rows}
                </section>
                """,
                unsafe_allow_html=True,
            )
        st.markdown(
            f"""
            <section class="request-ledger">
              <div class="ledger-head"><div><span>Correlation ledger</span><h3>Recent requests remain inspectable without content exposure.</h3></div><small>Correlation · outcome · event count · duration</small></div>
              {recent_rows}
            </section>
            """,
            unsafe_allow_html=True,
        )


def execute(prompt: str) -> None:
    st.session_state.messages.append({"role": "user", "content": prompt})
    try:
        with st.status("Securing the request…", expanded=True) as status:
            st.write("Locking the authenticated property and unit scope")
            service = operations_service()
            status.update(label="Searching approved operational sources…")
            response = service.answer(
                prompt, st.session_state.active_assignment
            )
            status.update(
                label=(
                    "Answer verified"
                    if response.outcome == "answered"
                    else "Request denied"
                    if response.outcome == "access_denied"
                    else "Request completed safely"
                ),
                state="complete",
                expanded=False,
            )
    except Exception:
        response = OperationResponseView(
            outcome="failed",
            answer="The operational service is temporarily unavailable. No unverified answer was published.",
            correlation_id="ui-controlled-failure",
            steps_used=0,
            tool_calls_used=0,
            evidence_guard_calls_used=0,
            duration_ms=0,
            scope_protected=True,
            evidence_verified=False,
            terminal_reason="SERVICE_UNAVAILABLE",
        )
    st.session_state.messages.append(
        {"role": "assistant", "response": response.model_dump(mode="json")}
    )
    st.rerun()


def change_demo_assignment() -> None:
    """Start a clean unit session whenever the controlled scope changes."""

    st.session_state.messages = []
    if "operational_question" in st.session_state:
        st.session_state.operational_question = ""


assignments = build_demo_assignments()
assignment_labels = {item.key: item.label for item in assignments}
st.session_state.setdefault(
    "active_assignment", DEFAULT_DEMO_ASSIGNMENT_KEY
)
st.session_state.setdefault("active_screen", "Operations")
context = build_operations_context(st.session_state.active_assignment)
st.session_state.setdefault("messages", [])

topbar(context)
with st.container(key="screen_navigation", border=False):
    active_screen = st.radio(
        "Workspace view",
        options=("Operations", "Evaluation", "Observability"),
        key="active_screen",
        horizontal=True,
        label_visibility="collapsed",
    )

if active_screen == "Evaluation":
    render_evaluation_screen()
    st.stop()

if active_screen == "Observability":
    render_observability_screen()
    st.stop()

left, right = st.columns([0.32, 0.68], gap="large")
with left:
    with st.container(key="assignment_switcher", border=False):
        st.markdown(
            """
            <div class="switcher-kicker">Demo context</div>
            <div class="switcher-copy">Switch between allowed NorthStar assignments</div>
            """,
            unsafe_allow_html=True,
        )
        st.selectbox(
            "Demo assignment",
            options=tuple(assignment_labels),
            format_func=assignment_labels.__getitem__,
            key="active_assignment",
            on_change=change_demo_assignment,
            label_visibility="collapsed",
        )
    context_rail(context)
    if st.button("Start a new conversation", key="clear_conversation"):
        st.session_state.messages = []
        st.rerun()

pending_prompt = None
with right:
  with st.container(key="operations_workspace", border=True):
    st.markdown(
        """
        <div class="workspace-kicker">Operations workspace</div>
        <div class="workspace-title">Resolve maintenance questions with evidence, not guesswork.</div>
        <div class="workspace-intro">Ask about the assigned appliance, approved property policy, manufacturer guidance, or reviewed repair history. Every source remains inside the authenticated scope.</div>
        <div class="capability-strip"><span class="capability-chip">Scope-aware</span><span class="capability-chip">Hybrid retrieval</span><span class="capability-chip">Claim verification</span><span class="capability-chip">Cited answers</span></div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key="chat_scroll", height=360, border=False):
        if not st.session_state.messages:
            st.markdown(
                """
                <div class="empty-orbit"><div class="empty-title">What would you like to resolve?</div>
                <div class="empty-copy">Start with a common maintenance question or write your own. The workspace already knows the authorized property, unit, and assigned dishwasher.</div></div>
                """,
                unsafe_allow_html=True,
            )
            first, second, third = st.columns(3, gap="small")
            with first:
                if st.button("What does E24 indicate?", key="quick_e24"):
                    pending_prompt = "What does E24 indicate and what should I inspect first?"
            with second:
                if st.button("Show after-hours policy", key="quick_policy"):
                    pending_prompt = "What is the approved after-hours dishwasher policy?"
            with third:
                if st.button("Review prior incidents", key="quick_history"):
                    pending_prompt = "Find reviewed previous dishwasher incidents for this unit."
        for message in st.session_state.messages:
            if message["role"] == "user":
                st.markdown(
                    f'<div class="message-user"><div>{safe(message["content"])}</div></div>',
                    unsafe_allow_html=True,
                )
            else:
                render_assistant_response(
                    OperationResponseView.model_validate(message["response"])
                )
    with st.form("ask_form", border=False, clear_on_submit=True):
        prompt_column, send_column = st.columns([0.86, 0.14], gap="small")
        with prompt_column:
            form_prompt = st.text_input(
                "Operational question",
                placeholder="Ask about this assigned unit…",
                key="operational_question",
                label_visibility="collapsed",
            )
        with send_column:
            form_submitted = st.form_submit_button("Send", use_container_width=True)
    if form_submitted and form_prompt.strip():
        pending_prompt = form_prompt.strip()
if pending_prompt:
    execute(pending_prompt)
