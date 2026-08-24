"""Read and format one correlation trace from the structured JSONL file."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from propertyops_mentor.observability import TraceEvent


class TraceReadError(RuntimeError):
    """Raised when the structured trace file is malformed."""


def read_trace(path: Path, correlation_id: str) -> list[TraceEvent]:
    if not path.exists():
        return []
    events: list[TraceEvent] = []
    with path.open("r", encoding="utf-8") as trace_file:
        for line_number, line in enumerate(trace_file, start=1):
            if not line.strip():
                continue
            try:
                event = TraceEvent.model_validate_json(line)
            except ValidationError as exc:
                raise TraceReadError(
                    f"trace file contains an invalid event at line {line_number}"
                ) from exc
            if event.correlation_id == correlation_id:
                events.append(event)
    return sorted(events, key=lambda event: event.timestamp)


def format_trace(correlation_id: str, events: Sequence[TraceEvent]) -> str:
    lines = [f"TRACE {correlation_id}"]
    current_layer = None
    for event in events:
        if event.layer != current_layer:
            lines.extend(("", f"[{event.layer.upper()}]"))
            current_layer = event.layer
        details = [event.status, f"{event.duration_ms:.2f} ms"]
        if event.retrieval_mode:
            details.append(f"mode={event.retrieval_mode}")
        if event.result_count is not None:
            details.append(f"results={event.result_count}")
        if event.claim_count is not None:
            details.append(f"claims={event.claim_count}")
        if event.supported_claim_count is not None:
            details.append(f"supported={event.supported_claim_count}")
        if event.unsupported_claim_count is not None:
            details.append(f"unsupported={event.unsupported_claim_count}")
        if event.evidence_guard_call_count is not None:
            details.append(f"guard_calls={event.evidence_guard_call_count}")
        if event.error_code:
            details.append(f"error={event.error_code}")
        lines.append(f"{event.operation} ... " + ", ".join(details))
    if not events:
        lines.extend(("", "No events found."))
    return "\n".join(lines)
