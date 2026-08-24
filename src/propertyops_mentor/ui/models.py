"""Immutable, content-bounded view models for the Operations screen."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class OperationsContextView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_name: str
    property_name: str
    property_address: str
    unit_label: str
    role_label: str
    user_label: str
    asset_name: str
    asset_id: str
    manufacturer: str
    model_number: str
    asset_location: str


class DemoAssignmentView(BaseModel):
    """One controlled context option exposed by the demonstration UI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    label: str
    organization_id: str
    property_id: str
    unit_id: str


class CitationView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str
    title: str
    source_type: str
    source_location: str


class ExecutionStageView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    detail: str
    status: Literal["complete", "blocked", "failed"]


class OperationResponseView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: Literal[
        "answered",
        "needs_information",
        "abstained",
        "access_denied",
        "escalated",
        "failed",
    ]
    answer: str = Field(min_length=1, max_length=4000)
    correlation_id: str
    citations: tuple[CitationView, ...] = ()
    stages: tuple[ExecutionStageView, ...] = ()
    memory_kinds: tuple[str, ...] = ()
    steps_used: int = Field(ge=0)
    tool_calls_used: int = Field(ge=0)
    evidence_guard_calls_used: int = Field(ge=0)
    duration_ms: float = Field(ge=0)
    scope_protected: bool
    evidence_verified: bool
    terminal_reason: Optional[str] = None
