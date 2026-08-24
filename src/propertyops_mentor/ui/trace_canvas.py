"""Correlation-driven SVG view of the bounded agentic RAG architecture."""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from propertyops_mentor.observability import TraceEvent


class LiveTraceEventView(BaseModel):
    """Content-free trace projection retained only for the current UI session."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    correlation_id: str
    layer: str
    operation: str
    status: str
    duration_ms: float = Field(ge=0)
    result_count: Optional[int] = Field(default=None, ge=0)

    @classmethod
    def from_event(cls, event: TraceEvent) -> "LiveTraceEventView":
        return cls(
            correlation_id=event.correlation_id,
            layer=event.layer,
            operation=event.operation,
            status=event.status,
            duration_ms=event.duration_ms,
            result_count=event.result_count,
        )


_NODE_IDS = (
    "question",
    "scope",
    "guard",
    "agent",
    "memory",
    "asset",
    "knowledge",
    "workorders",
    "dense",
    "sparse",
    "fusion",
    "evidence",
    "answer",
    "withhold",
    "denied",
)


def _selected_source(events: Sequence[LiveTraceEventView]) -> str:
    for event in reversed(events):
        if "search_work_order_history" in event.operation:
            return "workorders"
        if "search_property_knowledge" in event.operation:
            return "knowledge"
    return "knowledge"


def event_node(event: LiveTraceEventView) -> str:
    if event.layer == "authorization":
        return "scope"
    if event.layer == "request_guard":
        return "guard"
    if event.layer == "memory" or "get_relevant_memory" in event.operation:
        return "memory"
    if "get_asset_profile" in event.operation:
        return "asset"
    if "search_property_knowledge" in event.operation:
        return "knowledge"
    if "search_work_order_history" in event.operation:
        return "workorders"
    if event.layer == "retrieval.dense":
        return "dense"
    if event.layer == "retrieval.sparse":
        return "sparse"
    if event.layer in {"retrieval.fusion", "retrieval.router"}:
        return "fusion"
    if event.layer == "evidence_guard" or "finish_answer" in event.operation:
        return "evidence"
    if event.layer in {"agent.terminal", "request_terminal"}:
        if event.operation == "access_denied":
            return "denied"
        if event.operation == "answered":
            return "answer"
        return "withhold"
    return "agent"


def active_edges(events: Sequence[LiveTraceEventView]) -> tuple[str, ...]:
    if not events:
        return ()
    event = events[-1]
    node = event_node(event)
    source = _selected_source(events)
    if node == "scope":
        return ("question_scope",)
    if event.layer == "request_guard":
        return (
            ("guard_agent",)
            if event.status == "success"
            else ("scope_guard",)
        )
    if node == "guard":
        return ("scope_guard",)
    if node == "memory":
        return ("agent_memory",)
    if node == "asset":
        return ("agent_asset",)
    if node == "knowledge":
        return ("agent_knowledge",)
    if node == "workorders":
        return ("agent_workorders",)
    if node == "dense":
        return (f"{source}_dense",)
    if node == "sparse":
        return (f"{source}_sparse",)
    if node == "fusion" and event.layer == "retrieval.fusion":
        return ("dense_fusion", "sparse_fusion")
    if node == "fusion":
        return ("fusion_agent",)
    if node == "evidence":
        return ("agent_evidence",)
    if node == "answer":
        return ("evidence_answer",)
    if node == "denied":
        return ("guard_denied",)
    if node == "withhold":
        return (
            ("evidence_withhold",)
            if any(event_node(item) == "evidence" for item in events)
            else ("agent_withhold",)
        )
    if node == "agent":
        previous_nodes = [event_node(item) for item in events[:-1]]
        if "fusion" in previous_nodes:
            return ("fusion_agent",)
        if "memory" in previous_nodes:
            return ("memory_agent",)
        if "asset" in previous_nodes:
            return ("asset_agent",)
        return ("guard_agent",)
    return ()


def _node_class(
    node_id: str,
    events: Sequence[LiveTraceEventView],
) -> str:
    if not events:
        return "idle"
    visited = {"question"}
    visited.update(event_node(event) for event in events)
    latest_node = event_node(events[-1])
    if node_id == latest_node:
        if events[-1].status in {"failed", "timeout"}:
            return "failed"
        if node_id == "denied":
            return "denied"
        return "active"
    return "complete" if node_id in visited else "idle"


def _path(
    path_id: str,
    d: str,
    active: set[str],
) -> str:
    state = " active" if path_id in active else ""
    return f'<path id="{path_id}" class="journey-line{state}" d="{d}" />'


def _node(
    node_id: str,
    x: int,
    y: int,
    label: str,
    sublabel: str,
    events: Sequence[LiveTraceEventView],
    *,
    width: int = 118,
    height: int = 58,
) -> str:
    state = _node_class(node_id, events)
    left = x - width // 2
    top = y - height // 2
    return f"""
      <g class="journey-node {state}" data-node="{node_id}">
        <rect x="{left}" y="{top}" width="{width}" height="{height}" rx="{height // 2}" />
        <text class="node-label" x="{x}" y="{y - 3}" text-anchor="middle">{label}</text>
        <text class="node-sub" x="{x}" y="{y + 14}" text-anchor="middle">{sublabel}</text>
      </g>
    """


def _model_display_name(configured: Optional[str], fallback: str) -> str:
    """Return a compact, HTML-safe model family label for the SVG."""

    if not configured:
        return fallback
    model_name = configured.rsplit("/", 1)[-1]
    known_families = (
        (r"Qwen3-30B", "Qwen3 30B"),
        (r"DeepSeek-V4-Flash", "DeepSeek V4 Flash"),
    )
    for pattern, label in known_families:
        if re.search(pattern, model_name, flags=re.IGNORECASE):
            return label
    compact = re.sub(r"-(?:Instruct-)?\d{4}$", "", model_name)
    compact = compact.replace("-", " ")
    return html.escape(compact[:24], quote=True)


def render_agentic_canvas(
    events: Sequence[LiveTraceEventView],
    *,
    agent_model: Optional[str] = None,
    verifier_model: Optional[str] = None,
) -> str:
    """Render one content-free journey with a signal on the latest real edge."""

    active = active_edges(events)
    active_set = set(active)
    agent_model_label = _model_display_name(agent_model, "Agent model")
    verifier_model_label = _model_display_name(
        verifier_model or agent_model,
        "Verifier model",
    )
    paths = (
        _path("question_scope", "M145 290 L190 290", active_set)
        + _path("scope_guard", "M310 290 L340 290", active_set)
        + _path("guard_agent", "M458 290 C490 290 500 290 515 290", active_set)
        + _path("guard_denied", "M400 320 C400 420 315 520 250 540", active_set)
        + _path("agent_memory", "M550 230 C505 190 465 155 455 125", active_set)
        + _path("memory_agent", "M500 125 C550 155 590 190 605 225", active_set)
        + _path("agent_asset", "M610 226 C635 180 665 145 680 125", active_set)
        + _path("asset_agent", "M720 125 C705 180 670 225 630 250", active_set)
        + _path("agent_knowledge", "M640 305 C680 330 705 370 725 410", active_set)
        + _path("agent_workorders", "M632 325 C660 405 690 475 725 505", active_set)
        + _path("knowledge_dense", "M795 410 L845 410", active_set)
        + _path("knowledge_sparse", "M780 435 C810 470 820 500 845 505", active_set)
        + _path("workorders_dense", "M780 480 C805 450 820 420 845 415", active_set)
        + _path("workorders_sparse", "M795 505 L845 505", active_set)
        + _path("dense_fusion", "M925 410 C955 410 975 435 995 455", active_set)
        + _path("sparse_fusion", "M925 505 C955 500 975 475 995 455", active_set)
        + _path("fusion_agent", "M1020 490 C940 600 690 600 605 350", active_set)
        + _path("agent_evidence", "M640 270 C790 205 930 205 1030 250", active_set)
        + _path("evidence_answer", "M1120 240 C1155 225 1180 210 1205 205", active_set)
        + _path("evidence_withhold", "M1120 270 C1160 290 1180 320 1205 340", active_set)
        + _path("agent_withhold", "M640 315 C820 315 1030 350 1205 345", active_set)
    )
    nodes = (
        _node("question", 85, 290, "Question", "operator input", events, width=120)
        + _node("scope", 250, 290, "Identity + scope", "trusted context", events, width=125)
        + _node("guard", 400, 290, "Request guard", "authorize intent", events, width=120)
        + _node("agent", 585, 290, "AGENT LLM", agent_model_label, events, width=108, height=108)
        + _node("memory", 470, 95, "Memory", "preferences only", events, width=116)
        + _node("asset", 700, 95, "Asset catalog", "structured truth", events, width=122)
        + _node("knowledge", 750, 410, "Knowledge", "manuals + policy", events, width=110)
        + _node("workorders", 750, 505, "Work orders", "unit history", events, width=110)
        + _node("dense", 885, 410, "Dense", "semantic", events, width=82)
        + _node("sparse", 885, 505, "Sparse", "BM25 exact", events, width=82)
        + _node("fusion", 1040, 455, "Fusion", "hybrid rank", events, width=92)
        + _node("evidence", 1075, 255, "Verifier LLM", verifier_model_label, events, width=150)
        + _node("answer", 1260, 200, "Grounded answer", "citations", events, width=132)
        + _node("withhold", 1260, 345, "Safe outcome", "clarify / withhold", events, width=132)
        + _node("denied", 250, 545, "Access denied", "no downstream call", events, width=130)
    )
    correlation = events[-1].correlation_id if events else "waiting-for-request"
    return f"""
    <section class="agentic-canvas-shell">
      <div class="canvas-meta"><span>Correlation</span><code>{correlation}</code><b>{agent_model_label} agent · {verifier_model_label} verifier · 1 verifier call maximum</b></div>
      <svg class="agentic-canvas" viewBox="0 0 1360 620" role="img" aria-label="Bounded agentic RAG request flow">
        <defs>
          <marker id="journey-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" /></marker>
          <filter id="signal-glow"><feGaussianBlur stdDeviation="3" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
        </defs>
        <rect class="agent-loop-zone" x="440" y="36" width="680" height="536" rx="245" />
        <text class="loop-title" x="780" y="62" text-anchor="middle">BOUNDED AGENT LOOP · PLAN → ACT → OBSERVE → DECIDE</text>
        <rect class="rag-zone" x="680" y="354" width="448" height="198" rx="30" />
        <text class="rag-title" x="700" y="360">HYBRID RAG RETRIEVAL</text>
        {paths}
        {nodes}
      </svg>
      <div class="canvas-legend"><span><i class="legend-live"></i>Active signal</span><span><i class="legend-complete"></i>Observed stage</span><span><i class="legend-idle"></i>Available capability</span><span><i class="legend-denied"></i>Controlled stop</span></div>
    </section>
    """
