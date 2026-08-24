"""Strict memory contracts; no policy or operational fact write model exists."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class MemoryKind(str, Enum):
    USER_PREFERENCE = "user_preference"
    SESSION_PROGRESS = "session_progress"


class ResponseStyle(str, Enum):
    CONCISE = "concise"
    DETAILED = "detailed"
    NUMBERED_CHECKLIST = "numbered_checklist"


class SessionProgress(str, Enum):
    FILTER_INSPECTED = "filter_inspected"
    DRAIN_HOSE_PENDING = "drain_hose_pending"
    DRAIN_HOSE_INSPECTED = "drain_hose_inspected"
    ESCALATION_REQUESTED = "escalation_requested"


class MemoryStatus(str, Enum):
    SUCCESS = "success"
    NOT_FOUND = "not_found"
    TIMEOUT = "timeout"
    FAILED = "failed"


class MemorySearchInput(BaseModel):
    """LLM-visible semantic query; identity remains server-owned."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=5)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query must not be blank")
        return cleaned


class MemoryRecord(BaseModel):
    """Bounded, non-evidentiary memory returned to application code."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    memory_id: str = Field(min_length=1, max_length=200)
    kind: MemoryKind
    content: str = Field(min_length=1, max_length=300)
    score: Optional[float] = Field(default=None, ge=0)


class MemorySearchResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    correlation_id: str = Field(min_length=1)
    status: MemoryStatus
    memories: tuple[MemoryRecord, ...] = Field(default_factory=tuple, max_length=5)
    error_code: Optional[str] = None

    @model_validator(mode="after")
    def status_matches_memories(self) -> "MemorySearchResult":
        if self.status == MemoryStatus.SUCCESS and not self.memories:
            raise ValueError("success requires at least one memory")
        if self.status != MemoryStatus.SUCCESS and self.memories:
            raise ValueError("non-success result cannot contain memories")
        if self.status == MemoryStatus.SUCCESS and self.error_code is not None:
            raise ValueError("success cannot contain an error code")
        if self.status != MemoryStatus.SUCCESS and not self.error_code:
            raise ValueError("non-success result requires an error code")
        return self
