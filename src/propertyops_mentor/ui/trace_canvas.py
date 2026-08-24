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
        (r"Qwen3-Embedding-8B", "Qwen3 Embedding 8B"),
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


def render_technical_stack_canvas(
    *,
    agent_model: Optional[str] = None,
    verifier_model: Optional[str] = None,
    embedding_model: Optional[str] = None,
) -> str:
    """Render the concrete technology flow behind the request journey."""

    agent_label = _model_display_name(agent_model, "Qwen agent model")
    verifier_label = _model_display_name(
        verifier_model or agent_model,
        "Verifier model",
    )
    embedding_label = _model_display_name(
        embedding_model,
        "Embedding model",
    )
    return f"""
    <section class="technical-stack-shell">
      <div class="stack-meta"><span>Implementation flow</span><b>Static map · no additional model calls</b></div>
      <svg class="technical-stack-canvas" viewBox="0 0 1360 520" role="img" aria-label="PropertyOps Mentor technical implementation stack">
        <defs>
          <marker id="stack-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" /></marker>
          <filter id="stack-glow"><feGaussianBlur stdDeviation="2.4" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
          <symbol id="brand-streamlit" viewBox="0 0 24 24"><path fill="#ff4b4b" d="M16.673 11.32l6.862-3.618c.233-.136.554.12.442.387L20.463 17.1zm-8.556-.229l3.473-5.187c.203-.328.578-.316.793-.028l7.886 11.75zm-3.375 7.25c-.28 0-.835-.284-.993-.716l-3.72-9.46c-.118-.331.139-.614.48-.464l19.474 10.306c-.149.147-.453.337-.72.334z"/></symbol>
          <symbol id="brand-python" viewBox="0 0 24 24"><path fill="#4b8bbe" d="M14.25.18l.9.2.73.26.59.3.45.32.34.34.25.34.16.33.1.3.04.26.02.2-.01.13V8.5l-.05.63-.13.55-.21.46-.26.38-.3.31-.33.25-.35.19-.35.14-.33.1-.3.07-.26.04-.21.02H8.77l-.69.05-.59.14-.5.22-.41.27-.33.32-.27.35-.2.36-.15.37-.1.35-.07.32-.04.27-.02.21v3.06H3.17l-.21-.03-.28-.07-.32-.12-.35-.18-.36-.26-.36-.36-.35-.46-.32-.59-.28-.73-.21-.88-.14-1.05-.05-1.23.06-1.22.16-1.04.24-.87.32-.71.36-.57.4-.44.42-.33.42-.24.4-.16.36-.1.32-.05.24-.01h.16l.06.01h8.16v-.83H6.18l-.01-2.75-.02-.37.05-.34.11-.31.17-.28.25-.26.31-.23.38-.2.44-.18.51-.15.58-.12.64-.1.71-.06.77-.04.84-.02 1.27.05zm6.79 5.93.28.06.32.12.35.18.36.27.36.35.35.47.32.59.28.73.21.88.14 1.04.05 1.23-.06 1.23-.16 1.04-.24.86-.32.71-.36.57-.4.45-.42.33-.42.24-.4.16-.36.09-.32.05-.24.02-.16-.01h-8.22v.82h5.84l.01 2.76.02.36-.05.34-.11.31-.17.29-.25.25-.31.24-.38.2-.44.17-.51.15-.58.13-.64.09-.71.07-.77.04-.84.01-1.27-.04-1.07-.14-.9-.2-.73-.25-.59-.3-.45-.33-.34-.34-.25-.34-.16-.33-.1-.3-.04-.25-.02-.2.01-.13v-5.34l.05-.64.13-.54.21-.46.26-.38.3-.32.33-.24.35-.2.35-.14.33-.1.3-.06.26-.04.21-.02.13-.01h5.84l.69-.05.59-.14.5-.21.41-.28.33-.32.27-.35.2-.36.15-.36.1-.35.07-.32.04-.28.02-.21V6.07h2.09z"/></symbol>
          <symbol id="brand-pydantic" viewBox="0 0 24 24"><path fill="#e92063" d="m23.826 17.316-4.23-5.866-6.847-9.496c-.348-.48-1.151-.48-1.497 0l-6.845 9.494-4.233 5.868a.925.925 0 0 0 .46 1.417l11.078 3.626h.002a.92.92 0 0 0 .572 0h.002l11.077-3.626c.28-.092.5-.31.59-.592a.916.916 0 0 0-.13-.825h.002ZM12.001 4.07l4.44 6.158-4.152-1.36c-.032-.01-.066-.008-.098-.016a.8.8 0 0 0-.096-.016c-.032-.004-.062-.016-.094-.016s-.062.012-.094.016a.74.74 0 0 0-.096.016c-.032.006-.066.006-.096.016L7.59 10.221l-.026.008 4.44-6.158h-.002Zm-6.273 8.7 4.834-1.583.516-.168v9.19L2.41 17.372l3.317-4.6Zm7.197 7.437V11.02l5.35 1.752 3.316 4.598-8.666 2.838Z"/></symbol>
          <symbol id="brand-langchain" viewBox="0 0 24 24"><path fill="#d9f5ed" d="M13.796 0a6.93 6.93 0 0 0-4.91 2.019L5.451 5.455l3.273 3.27 3.432-3.432a2.284 2.284 0 0 1 3.277 0 2.28 2.28 0 0 1 0 3.275L12 12.001l3.273 3.273 3.433-3.435c2.692-2.692 2.692-7.127 0-9.82A6.92 6.92 0 0 0 13.796 0m-5.07 8.728-3.433 3.434c-2.692 2.693-2.692 7.126 0 9.819A6.92 6.92 0 0 0 10.203 24a6.93 6.93 0 0 0 4.911-2.02l3.432-3.432-3.271-3.272-3.433 3.433a2.284 2.284 0 0 1-3.277 0 2.28 2.28 0 0 1 0-3.276L12 12z"/></symbol>
          <symbol id="brand-nebius" viewBox="0 0 96 96"><rect width="96" height="96" rx="16" fill="#daff33"/><path fill="#052b42" fill-rule="evenodd" d="m46.3331 27.4668 12.243 33.8335c4.0549 9.1563 9.2098 6.3939 9.2098 6.3939 0 4.0685-3.2659 7.8683-8.0338 7.8683-4.7678 0-7.4679-2.9684-9.5229-7.5796l-12.2487-33.8336c-4.0536-8.8496-9.7663-6.0873-9.8787-6.032.0607-.0018.0929-.0018.0929-.0018l.0083 44.5261h-10.0072l-.0083-34.6309c0-9.3288 8.8962-9.8628 9.9143-9.8934.0004-4.068 3.2587-7.8673 8.0321-7.8673 4.7737 0 8.1385 2.5999 10.1992 7.2168zm21.464-4.2986.0082 44.526s10.0072 0 10.0072-9.8951l-.0082-34.6309z"/></symbol>
          <symbol id="brand-mem0" viewBox="0 0 100 100"><rect width="100" height="100" rx="12" fill="#cbb2ff"/><g fill="#09090b"><circle cx="50" cy="50" r="8.45"/><circle cx="50" cy="22.5" r="2.5"/><circle cx="50" cy="77.5" r="2.5"/><circle cx="22.5" cy="50" r="2.5"/><circle cx="77.5" cy="50" r="2.5"/><circle cx="30.5" cy="30.5" r="2.5"/><circle cx="69.5" cy="30.5" r="2.5"/><circle cx="30.5" cy="69.5" r="2.5"/><circle cx="69.5" cy="69.5" r="2.5"/><path d="M46.1 35.6a4.37 4.37 0 0 0 6.1 1.1c1.1-.8 1.8-2 1.9-3.4.1-.9.3-2.2 1.3-2.9 1-.7 2.3-.3 3.1 0 1.3.5 2.7.3 3.9-.4a4.36 4.36 0 0 0 1.3-6l-.2-.3a4.37 4.37 0 0 0-6.1-1.1c-1.1.8-1.8 2-1.9 3.4-.1.9-.3 2.2-1.3 2.9-1 .7-2.3.3-3.1 0-1.3-.5-2.7-.3-3.9.4a4.36 4.36 0 0 0-1.3 6zm-9.6 40.7a4.37 4.37 0 0 0 6.1 1.1c1.1-.8 1.8-2 1.9-3.4.1-.9.3-2.2 1.3-2.9 1-.7 2.3-.3 3.1 0 1.3.5 2.7.3 3.9-.4a4.36 4.36 0 0 0 1.3-6l-.2-.3a4.37 4.37 0 0 0-6.1-1.1c-1.1.8-1.8 2-1.9 3.4-.1.9-.3 2.2-1.3 2.9-1 .7-2.3.3-3.1 0-1.3-.5-2.7-.3-3.9.4a4.36 4.36 0 0 0-1.3 6zm20.9-39.2a4.37 4.37 0 0 0 3.5 5c1.3.3 2.7-.1 3.8-1.1.7-.6 1.7-1.4 2.9-1.1 1.2.3 1.9 1.4 2.3 2.2.6 1.3 1.7 2.2 3 2.4a4.36 4.36 0 0 0 5.2-3.3l.1-.3a4.37 4.37 0 0 0-3.5-5c-1.3-.3-2.7.1-3.8 1.1-.7.6-1.7 1.4-2.9 1.1-1.2-.3-1.9-1.4-2.3-2.2-.6-1.3-1.7-2.2-3-2.4a4.36 4.36 0 0 0-5.2 3.3zm-35.5 22a4.37 4.37 0 0 0 3.5 5c1.3.3 2.7-.1 3.8-1.1.7-.6 1.7-1.4 2.9-1.1 1.2.3 1.9 1.4 2.3 2.2.6 1.3 1.7 2.2 3 2.4a4.36 4.36 0 0 0 5.2-3.3l.1-.3a4.37 4.37 0 0 0-3.5-5c-1.3-.3-2.7.1-3.8 1.1-.7.6-1.7 1.4-2.9 1.1-1.2-.3-1.9-1.4-2.3-2.2-.6-1.3-1.7-2.2-3-2.4a4.36 4.36 0 0 0-5.2 3.3zm42.5-13a4.37 4.37 0 0 0-1.1 6.1c.8 1.1 2 1.8 3.4 1.9.9.1 2.2.3 2.9 1.3.7 1 .3 2.3 0 3.1-.5 1.3-.3 2.7.4 3.9a4.36 4.36 0 0 0 6 1.3l.3-.2a4.37 4.37 0 0 0 1.1-6.1c-.8-1.1-2-1.8-3.4-1.9-.9-.1-2.2-.3-2.9-1.3-.7-1-.3-2.3 0-3.1.5-1.3.3-2.7-.4-3.9a4.36 4.36 0 0 0-6-1.3zm-40.7-9.5a4.37 4.37 0 0 0-1.1 6.1c.8 1.1 2 1.8 3.4 1.9.9.1 2.2.3 2.9 1.3.7 1 .3 2.3 0 3.1-.5 1.3-.3 2.7.4 3.9a4.36 4.36 0 0 0 6 1.3l.3-.2a4.37 4.37 0 0 0 1.1-6.1c-.8-1.1-2-1.8-3.4-1.9-.9-.1-2.2-.3-2.9-1.3-.7-1-.3-2.3 0-3.1.5-1.3.3-2.7-.4-3.9a4.36 4.36 0 0 0-6-1.3z"/></g></symbol>
          <symbol id="brand-pinecone" viewBox="0 0 220 220"><path fill="#d9f5ed" fill-rule="evenodd" d="m127 6.4c-2.1-2.5-5.6-3.1-8.4-1.5l-2.6 1.4-28.3 16.1 6.6 11.6 18.4-10.5-4.5 24.6 13.1 2.4 4.6-24.7 13.6 16.2 10.2-8.6-20.6-24.6h-.1zm-39.7 207.5c6.8 0 12.3-5.4 12.3-12s-5.5-12-12.3-12-12.3 5.4-12.3 12c-.1 6.6 5.5 12 12.3 12zm16.5-65.9-4.4 24.7-13.2-2.4 4.4-24.6-18.4 10.6-6.7-11.6 28.1-16.1 2.6-1.5c2.8-1.6 6.3-1 8.4 1.5l2 2.4 20.9 24.5-10.2 8.7zm10.7-59-4.4 24.7-13.2-2.4 4.4-24.5-18.3 10.5-6.6-11.6 28-16v-.2h.2l2.6-1.5c2.8-1.6 6.3-1 8.4 1.5l2 2.3 20.8 24.6-10.2 8.7zm-86.3 97.6h-.1l-2.7-.8c-2.9-.8-4.8-3.6-4.6-6.6l2.4-33.4 12.7.9-1.5 20.3 19.7-13.4 7.1 10.5-19.3 13.1 19.7 5.7-3.5 12.2zm130.7 13.8-.9 2.9c-.9 2.8-3.5 4.7-6.5 4.5l-2.8-.2-.2.1-.1-.1-31-2.1.8-12.7 20.6 1.4-13.5-18.9 10.3-7.4 13.8 19.4 6-19.6 12.1 3.7zm36.4-68.8 1.5 2.7c1.5 2.7.9 6.1-1.5 8.1l-2.2 1.9v.1h-.1l-24.1 20.4-8.4-9.9 15.8-13.4-23.7-4.2 2.3-12.8 23.9 4.2-10-18 11.3-6.3zm-24.5-55.8-21.4 11.5-6.2-11.4 21.1-11.3-19.3-7.9 4.9-12 29.4 11.9.1-.1.1.2 2.7 1.1c2.9 1.2 4.5 4.2 4 7.2l-.5 3-5.5 30.5-12.8-2.3zm-143.6 26.8 23.8 4-2.2 12.8-24-4.1 10.2 18-11.3 6.4-15.4-27.1-1.5-2.6c-1.5-2.7-.9-6.1 1.4-8.1l2.2-1.9v-.1h.1l23.8-20.5 8.5 9.9zm35.9-55.4 15.8 17.6-9.7 8.7-16.2-18-3.7 20.5-12.8-2.3 5.6-30.4.6-3.1c.5-3 3.1-5.2 6.1-5.3l2.8-.1.1-.1.1.1 31.8-1.3.5 13z"/></symbol>
          <symbol id="brand-pytest" viewBox="0 0 24 24"><path fill="#0a9edc" d="M2.6152 0v.8867h3.8399V0zm5.0215 0v.8867h3.8418V0zm4.957 0v.8867h3.8418V0zm4.9356 0v.8867h3.8418V0zM2.4473 1.8945a.935.935 0 0 0-.9356.9356c0 .517.4185.9375.9356.9375h19.1054c.5171 0 .9356-.4204.9356-.9375a.935.935 0 0 0-.9356-.9356zm.168 2.8477V24H6.455V4.7422zm5.0214 0V20.543h3.8418V4.7422zm4.957 0V15.291h3.8497V4.7422zm4.9356 0v6.4941h3.8418V4.7422z"/></symbol>
        </defs>
        <rect class="stack-runtime-zone" x="25" y="52" width="1310" height="244" rx="38" />
        <text class="stack-zone-title" x="54" y="82">PROTECTED RUNTIME PATH</text>
        <path class="stack-flow-line" d="M180 180 L220 180" />
        <path class="stack-flow-line" d="M390 180 L430 180" />
        <path class="stack-flow-line" d="M600 180 L645 180" />
        <path class="stack-flow-line" d="M970 180 L1015 180" />
        <path class="stack-flow-line" d="M1185 180 L1220 180" />
        <g class="stack-stage">
          <rect x="45" y="125" width="135" height="110" rx="25" />
          <text class="stack-stage-kicker" x="112" y="148" text-anchor="middle">EXPERIENCE</text>
          <use href="#brand-streamlit" x="103" y="157" width="18" height="18" />
          <text class="stack-stage-label" x="112" y="198" text-anchor="middle">Streamlit UI</text>
          <text class="stack-stage-sub" x="112" y="217" text-anchor="middle">3 workspaces</text>
        </g>
        <g class="stack-stage">
          <rect x="220" y="125" width="170" height="110" rx="25" />
          <text class="stack-stage-kicker" x="305" y="148" text-anchor="middle">PROTECTION</text>
          <use href="#brand-python" x="286" y="157" width="18" height="18" />
          <use href="#brand-pydantic" x="307" y="157" width="18" height="18" />
          <text class="stack-stage-label" x="305" y="198" text-anchor="middle">Scope guards</text>
          <text class="stack-stage-sub" x="305" y="217" text-anchor="middle">Python · Pydantic</text>
        </g>
        <g class="stack-stage stack-stage-agent">
          <rect x="430" y="125" width="170" height="110" rx="25" />
          <text class="stack-stage-kicker" x="515" y="148" text-anchor="middle">ORCHESTRATION</text>
          <use href="#brand-langchain" x="496" y="157" width="18" height="18" />
          <use href="#brand-nebius" x="517" y="157" width="18" height="18" />
          <text class="stack-stage-label" x="515" y="198" text-anchor="middle">Bounded agent</text>
          <text class="stack-stage-sub" x="515" y="217" text-anchor="middle">LangChain · {agent_label}</text>
        </g>
        <g class="stack-retrieval-group">
          <rect x="645" y="101" width="325" height="158" rx="28" />
          <text class="stack-stage-kicker" x="671" y="128">HYBRID RETRIEVAL</text>
          <path class="stack-inner-line" d="M749 190 L777 190" />
          <path class="stack-inner-line" d="M866 190 L890 190" />
          <g class="stack-mini-stage">
            <rect x="664" y="150" width="85" height="80" rx="18" />
            <use href="#brand-pinecone" x="699" y="157" width="15" height="15" />
            <text class="stack-mini-label" x="706" y="193" text-anchor="middle">Pinecone</text>
            <text class="stack-mini-sub" x="706" y="212" text-anchor="middle">{embedding_label}</text>
          </g>
          <g class="stack-mini-stage">
            <rect x="777" y="150" width="89" height="80" rx="18" />
            <text class="stack-mini-label" x="821" y="181" text-anchor="middle">BM25</text>
            <text class="stack-mini-sub" x="821" y="202" text-anchor="middle">exact terms</text>
          </g>
          <g class="stack-mini-stage stack-mini-fusion">
            <rect x="890" y="150" width="61" height="80" rx="18" />
            <text class="stack-mini-label" x="920" y="181" text-anchor="middle">RRF</text>
            <text class="stack-mini-sub" x="920" y="202" text-anchor="middle">fusion</text>
          </g>
        </g>
        <g class="stack-stage stack-stage-verifier">
          <rect x="1015" y="125" width="170" height="110" rx="25" />
          <text class="stack-stage-kicker" x="1100" y="148" text-anchor="middle">VERIFICATION</text>
          <use href="#brand-nebius" x="1091" y="157" width="18" height="18" />
          <text class="stack-stage-label" x="1100" y="198" text-anchor="middle">Evidence guard</text>
          <text class="stack-stage-sub" x="1100" y="217" text-anchor="middle">Nebius · {verifier_label}</text>
        </g>
        <g class="stack-stage stack-stage-output">
          <rect x="1220" y="125" width="100" height="110" rx="25" />
          <text class="stack-stage-kicker" x="1270" y="158" text-anchor="middle">OUTPUT</text>
          <text class="stack-stage-label" x="1270" y="184" text-anchor="middle">Cited</text>
          <text class="stack-stage-label" x="1270" y="202" text-anchor="middle">answer</text>
          <text class="stack-stage-sub" x="1270" y="220" text-anchor="middle">grounded</text>
        </g>
        <text class="stack-zone-title" x="54" y="340">BOUNDED SUPPORTING SERVICES</text>
        <path class="stack-support-line" d="M180 395 C205 350 260 326 305 296" />
        <path class="stack-support-line" d="M490 395 C500 355 510 326 515 296" />
        <path class="stack-support-line" d="M800 395 L800 296" />
        <path class="stack-support-line" d="M1115 395 C1110 355 1105 326 1100 296" />
        <g class="stack-support-stage">
          <rect x="55" y="395" width="250" height="82" rx="20" />
          <text class="stack-support-label" x="78" y="427">JSONL traces</text>
          <text class="stack-support-sub" x="78" y="450">Correlation-safe observability · no content</text>
        </g>
        <g class="stack-support-stage">
          <rect x="365" y="395" width="250" height="82" rx="20" />
          <use href="#brand-mem0" x="388" y="410" width="18" height="18" />
          <text class="stack-support-label" x="416" y="427">Mem0</text>
          <text class="stack-support-sub" x="388" y="450">Scoped response preferences only</text>
        </g>
        <g class="stack-support-stage">
          <rect x="675" y="395" width="250" height="82" rx="20" />
          <use href="#brand-langchain" x="698" y="410" width="18" height="18" />
          <text class="stack-support-label" x="726" y="427">Trusted ingestion</text>
          <text class="stack-support-sub" x="698" y="450">LangChain · PDF · CSV · JSON · Markdown</text>
        </g>
        <g class="stack-support-stage">
          <rect x="985" y="395" width="320" height="82" rx="20" />
          <use href="#brand-pytest" x="1008" y="410" width="18" height="18" />
          <text class="stack-support-label" x="1036" y="427">Pytest + RAG evaluations</text>
          <text class="stack-support-sub" x="1008" y="450">Security release gate · quality improvement</text>
        </g>
      </svg>
      <div class="stack-legend"><span><i class="stack-legend-runtime"></i>Protected runtime path</span><span><i class="stack-legend-support"></i>Bounded supporting capability</span><span>Technology names reflect configured project services</span></div>
    </section>
    """
