"""Privacy-safe aggregation of structured UI request traces."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from math import ceil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from propertyops_mentor.observability import TraceEvent


StageStatus = Literal["healthy", "attention", "idle"]


class ObservabilityStageView(BaseModel):
    """Aggregated activity for one non-overlapping architecture stage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    label: str
    detail: str
    event_count: int = Field(ge=0)
    mean_duration_ms: float = Field(ge=0)
    p95_duration_ms: float = Field(ge=0)
    status: StageStatus


class RecentRequestView(BaseModel):
    """Content-free request summary safe for the observability screen."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    correlation_id: str
    outcome: str
    duration_ms: float = Field(ge=0)
    event_count: int = Field(ge=0)
    completed_at: datetime


class ObservabilityDashboard(BaseModel):
    """Bounded aggregate metrics derived from allowlisted trace fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_count: int = Field(ge=0)
    completed_count: int = Field(ge=0)
    in_flight_count: int = Field(ge=0)
    answered_count: int = Field(ge=0)
    clarified_count: int = Field(ge=0)
    abstained_count: int = Field(ge=0)
    denied_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    mean_duration_ms: float = Field(ge=0)
    p95_duration_ms: float = Field(ge=0)
    mean_retrieval_ms: float = Field(ge=0)
    p95_retrieval_ms: float = Field(ge=0)
    claim_support_rate: float = Field(ge=0, le=1)
    verified_claim_count: int = Field(ge=0)
    unsupported_claim_count: int = Field(ge=0)
    unauthorized_downstream_calls: int = Field(ge=0)
    malformed_event_count: int = Field(ge=0)
    stage_metrics: tuple[ObservabilityStageView, ...] = ()
    recent_requests: tuple[RecentRequestView, ...] = ()


_STAGES = (
    (
        "authorization",
        "Identity & tenant scope",
        "Trusted request context becomes a property and unit boundary.",
        frozenset({"authorization"}),
    ),
    (
        "request_guard",
        "Request authorization",
        "Cross-scope and instruction-override attempts stop before AI calls.",
        frozenset({"request_guard"}),
    ),
    (
        "agent",
        "Bounded agent",
        "The model selects only approved tools within step and call limits.",
        frozenset({"agent.model"}),
    ),
    (
        "retrieval",
        "Hybrid retrieval",
        "Dense and sparse candidates are fused inside the authorized scope.",
        frozenset({"retrieval.router"}),
    ),
    (
        "evidence_guard",
        "Evidence verification",
        "Claims and citations are checked before an answer can be published.",
        frozenset({"evidence_guard"}),
    ),
    (
        "terminal",
        "Controlled response",
        "The request ends as answered, clarified, abstained, denied, or failed.",
        frozenset({"request_terminal", "agent.terminal"}),
    ),
)

_DOWNSTREAM_LAYERS = frozenset(
    {
        "agent.model",
        "agent.decision",
        "agent.tool",
        "retrieval.dense",
        "retrieval.sparse",
        "retrieval.fusion",
        "retrieval.router",
        "tool",
        "evidence_guard",
        "memory",
    }
)


def _percentile(values: Iterable[float], percentile: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = max(0, ceil(percentile * len(ordered)) - 1)
    return float(ordered[index])


def _mean(values: Iterable[float]) -> float:
    materialized = tuple(values)
    return sum(materialized) / len(materialized) if materialized else 0.0


def _terminal_event(events: list[TraceEvent]) -> TraceEvent | None:
    request_terminal = [
        item for item in events if item.layer == "request_terminal"
    ]
    if request_terminal:
        return max(request_terminal, key=lambda item: item.timestamp)
    agent_terminal = [
        item for item in events if item.layer == "agent.terminal"
    ]
    return (
        max(agent_terminal, key=lambda item: item.timestamp)
        if agent_terminal
        else None
    )


def _public_outcome(terminal: TraceEvent | None) -> str:
    if terminal is None:
        return "in_flight"
    return {
        "access_denied": "denied",
        "answered": "answered",
        "clarify": "clarified",
        "needs_information": "clarified",
        "abstain": "abstained",
        "abstained": "abstained",
        "escalate": "failed",
        "escalated": "failed",
        "failed": "failed",
    }.get(terminal.operation, terminal.operation)


def _request_duration(events: list[TraceEvent], terminal: TraceEvent) -> float:
    if terminal.layer == "request_terminal" and terminal.duration_ms > 0:
        return terminal.duration_ms
    started = min(item.timestamp for item in events)
    return max(0.0, (terminal.timestamp - started).total_seconds() * 1000)


def _load_ui_events(path: Path) -> tuple[list[TraceEvent], int]:
    if not path.exists():
        return [], 0
    events: list[TraceEvent] = []
    malformed = 0
    with path.open("r", encoding="utf-8") as trace_file:
        for line in trace_file:
            if not line.strip():
                continue
            try:
                event = TraceEvent.model_validate_json(line)
            except ValidationError:
                malformed += 1
                continue
            if event.correlation_id.startswith("ui-"):
                events.append(event)
    return events, malformed


def load_observability_dashboard(path: Path) -> ObservabilityDashboard:
    """Aggregate safe UI trace fields without exposing prompt or evidence text."""

    events, malformed = _load_ui_events(path)
    by_request: dict[str, list[TraceEvent]] = defaultdict(list)
    for event in events:
        by_request[event.correlation_id].append(event)
    for request_events in by_request.values():
        request_events.sort(key=lambda item: item.timestamp)

    outcomes: dict[str, int] = defaultdict(int)
    durations: list[float] = []
    recent: list[RecentRequestView] = []
    unauthorized_downstream_calls = 0
    completed = 0
    for correlation_id, request_events in by_request.items():
        terminal = _terminal_event(request_events)
        outcome = _public_outcome(terminal)
        outcomes[outcome] += 1
        if terminal is None:
            continue
        completed += 1
        duration = _request_duration(request_events, terminal)
        durations.append(duration)
        if outcome == "denied":
            unauthorized_downstream_calls += sum(
                item.layer in _DOWNSTREAM_LAYERS for item in request_events
            )
        recent.append(
            RecentRequestView(
                correlation_id=correlation_id,
                outcome=outcome,
                duration_ms=duration,
                event_count=len(request_events),
                completed_at=terminal.timestamp,
            )
        )

    retrieval_durations = [
        item.duration_ms for item in events if item.layer == "retrieval.router"
    ]
    verifier_events = [item for item in events if item.layer == "evidence_guard"]
    supported_claims = sum(item.supported_claim_count or 0 for item in verifier_events)
    unsupported_claims = sum(
        item.unsupported_claim_count or 0 for item in verifier_events
    )
    total_claims = supported_claims + unsupported_claims

    stages: list[ObservabilityStageView] = []
    for key, label, detail, layers in _STAGES:
        selected = (
            [
                terminal
                for request_events in by_request.values()
                if (terminal := _terminal_event(request_events)) is not None
            ]
            if key == "terminal"
            else [item for item in events if item.layer in layers]
        )
        stage_durations = [item.duration_ms for item in selected]
        attention = any(item.status in {"failed", "timeout"} for item in selected)
        stages.append(
            ObservabilityStageView(
                key=key,
                label=label,
                detail=detail,
                event_count=len(selected),
                mean_duration_ms=_mean(stage_durations),
                p95_duration_ms=_percentile(stage_durations, 0.95),
                status=(
                    "attention"
                    if attention
                    else "healthy"
                    if selected
                    else "idle"
                ),
            )
        )

    return ObservabilityDashboard(
        request_count=len(by_request),
        completed_count=completed,
        in_flight_count=len(by_request) - completed,
        answered_count=outcomes["answered"],
        clarified_count=outcomes["clarified"],
        abstained_count=outcomes["abstained"],
        denied_count=outcomes["denied"],
        failed_count=outcomes["failed"],
        mean_duration_ms=_mean(durations),
        p95_duration_ms=_percentile(durations, 0.95),
        mean_retrieval_ms=_mean(retrieval_durations),
        p95_retrieval_ms=_percentile(retrieval_durations, 0.95),
        claim_support_rate=(supported_claims / total_claims if total_claims else 1.0),
        verified_claim_count=supported_claims,
        unsupported_claim_count=unsupported_claims,
        unauthorized_downstream_calls=unauthorized_downstream_calls,
        malformed_event_count=malformed,
        stage_metrics=tuple(stages),
        recent_requests=tuple(
            sorted(recent, key=lambda item: item.completed_at, reverse=True)[:6]
        ),
    )
