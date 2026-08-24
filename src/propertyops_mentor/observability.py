"""Safe correlation-aware JSONL observability for application-layer operations."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Literal, Optional, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


TraceStatus = Literal["success", "not_found", "timeout", "failed", "denied"]
SAFE_IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"


class TraceEvent(BaseModel):
    """Allowlisted operation event; arbitrary fields cannot enter the trace."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    correlation_id: str = Field(
        min_length=1, max_length=128, pattern=SAFE_IDENTIFIER_PATTERN
    )
    layer: str = Field(min_length=1, max_length=80, pattern=SAFE_IDENTIFIER_PATTERN)
    operation: str = Field(
        min_length=1, max_length=120, pattern=SAFE_IDENTIFIER_PATTERN
    )
    status: TraceStatus
    duration_ms: float = Field(ge=0)
    organization_id: Optional[str] = Field(default=None, max_length=128)
    property_id: Optional[str] = Field(default=None, max_length=128)
    unit_id: Optional[str] = Field(default=None, max_length=128)
    retrieval_mode: Optional[str] = Field(default=None, max_length=32)
    result_count: Optional[int] = Field(default=None, ge=0)
    chunk_ids: tuple[str, ...] = Field(default_factory=tuple, max_length=20)
    source_types: tuple[str, ...] = Field(default_factory=tuple, max_length=10)
    claim_count: Optional[int] = Field(default=None, ge=0, le=20)
    supported_claim_count: Optional[int] = Field(default=None, ge=0, le=20)
    unsupported_claim_count: Optional[int] = Field(default=None, ge=0, le=20)
    evidence_guard_call_count: Optional[int] = Field(default=None, ge=0, le=1)
    query_length: Optional[int] = Field(default=None, ge=0)
    query_sha256: Optional[str] = Field(
        default=None, pattern=r"^[a-f0-9]{64}$"
    )
    error_code: Optional[str] = Field(
        default=None,
        max_length=80,
        pattern=r"^[A-Z][A-Z0-9_]*$",
    )
    synthetic_test_data: bool = False
    query_preview: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def preview_requires_synthetic_label(self) -> "TraceEvent":
        if self.query_preview is not None and not self.synthetic_test_data:
            raise ValueError("query previews require synthetic_test_data=true")
        return self


class TraceSink(Protocol):
    def emit(self, event: TraceEvent) -> None: ...


class InMemoryTraceSink:
    """Test sink that retains validated trace events without filesystem writes."""

    def __init__(self) -> None:
        self.events: list[TraceEvent] = []

    def emit(self, event: TraceEvent) -> None:
        self.events.append(event)


class JsonlTraceSink:
    """One active JSONL trace file with bounded rotating backups."""

    def __init__(
        self,
        path: Path,
        *,
        max_bytes: int = 5_000_000,
        backup_count: int = 3,
    ) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be greater than zero")
        if backup_count < 0:
            raise ValueError("backup_count must not be negative")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._handler = RotatingFileHandler(
            path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        self._handler.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, event: TraceEvent) -> None:
        record = logging.LogRecord(
            name="propertyops.trace",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg=event.model_dump_json(exclude_none=True),
            args=(),
            exc_info=None,
        )
        self._handler.handle(record)

    def close(self) -> None:
        self._handler.close()


class TraceRecorder:
    """Small dependency-injected facade shared by every application layer."""

    def __init__(self, sink: TraceSink) -> None:
        self._sink = sink
        self._observers: ContextVar[tuple[Callable[[TraceEvent], None], ...]] = (
            ContextVar(f"trace_observers_{id(self)}", default=())
        )

    def record(self, **values: object) -> TraceEvent:
        event = TraceEvent.model_validate(values)
        self._sink.emit(event)
        for observer in self._observers.get():
            try:
                observer(event)
            except Exception:
                # Telemetry presentation must never break the protected request.
                continue
        return event

    @contextmanager
    def observe(
        self, observer: Callable[[TraceEvent], None]
    ) -> Iterator[None]:
        """Temporarily stream validated events to one request-local observer."""

        token = self._observers.set(self._observers.get() + (observer,))
        try:
            yield
        finally:
            self._observers.reset(token)


def query_trace_fields(
    query: str,
    *,
    include_synthetic_preview: bool = False,
) -> dict[str, object]:
    """Return safe prompt metrics without retaining production prompt text."""

    fields: dict[str, object] = {
        "query_length": len(query),
        "query_sha256": hashlib.sha256(query.encode("utf-8")).hexdigest(),
    }
    if include_synthetic_preview:
        normalized = " ".join(query.split())
        fields["synthetic_test_data"] = True
        fields["query_preview"] = normalized[:160]
    return fields
