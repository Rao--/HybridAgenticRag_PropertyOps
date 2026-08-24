"""Immutable application-owned state for the bounded agent loop."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.memory.models import MemoryKind, MemoryRecord
from propertyops_mentor.tools import AssetProfile, Evidence, ToolStatus


class AgentOutcome(str, Enum):
    RUNNING = "running"
    ANSWERED = "answered"
    CLARIFY = "clarify"
    ABSTAIN = "abstain"
    ESCALATE = "escalate"
    STEP_LIMIT_REACHED = "step_limit_reached"
    TOOL_LIMIT_REACHED = "tool_limit_reached"


class AgentDecision(BaseModel):
    """One model-proposed action; application code validates its arguments."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action_name: str = Field(
        min_length=1,
        max_length=120,
        pattern=r"^[A-Za-z][A-Za-z0-9_]*$",
    )
    arguments: dict[str, Any]
    call_id: str = Field(default="model-action", min_length=1, max_length=200)


class ToolObservation(BaseModel):
    """Structured observation returned to the model on the next step."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_name: str
    status: ToolStatus
    evidence: tuple[Evidence, ...] = Field(default_factory=tuple, max_length=10)
    asset: Optional[AssetProfile] = None
    memories: tuple[MemoryRecord, ...] = Field(default_factory=tuple, max_length=5)
    error_code: Optional[str] = None


class AgentActionRecord(BaseModel):
    """Safe action history without prompts, arguments, or private reasoning."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step: int = Field(ge=1)
    action_name: str
    status: str


class AgentState(BaseModel):
    """Trusted orchestration state; counters are never model-owned."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: TenantScope
    question: str = Field(min_length=1, max_length=4000)
    step_count: int = Field(default=0, ge=0)
    tool_call_count: int = Field(default=0, ge=0)
    evidence_guard_call_count: int = Field(default=0, ge=0)
    called_signatures: tuple[str, ...] = ()
    observations: tuple[ToolObservation, ...] = ()
    evidence: tuple[Evidence, ...] = Field(default_factory=tuple, max_length=20)
    memories: tuple[MemoryRecord, ...] = Field(default_factory=tuple, max_length=5)
    asset: Optional[AssetProfile] = None
    action_history: tuple[AgentActionRecord, ...] = ()
    outcome: AgentOutcome = AgentOutcome.RUNNING
    final_answer: Optional[str] = None
    clarification_question: Optional[str] = None
    citation_chunk_ids: tuple[str, ...] = ()
    terminal_reason: Optional[str] = None


class AgentResult(BaseModel):
    """Public structured result from one completed bounded run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    correlation_id: str
    outcome: AgentOutcome
    answer: Optional[str] = None
    clarification_question: Optional[str] = None
    citation_chunk_ids: tuple[str, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    memory_used: tuple[MemoryKind, ...] = ()
    asset: Optional[AssetProfile] = None
    steps_used: int
    tool_calls_used: int
    evidence_guard_calls_used: int
    terminal_reason: Optional[str] = None
    action_history: tuple[AgentActionRecord, ...] = ()

    @classmethod
    def from_state(cls, state: AgentState) -> "AgentResult":
        return cls(
            correlation_id=state.scope.correlation_id,
            outcome=state.outcome,
            answer=state.final_answer,
            clarification_question=state.clarification_question,
            citation_chunk_ids=state.citation_chunk_ids,
            evidence=state.evidence,
            memory_used=tuple(dict.fromkeys(item.kind for item in state.memories)),
            asset=state.asset,
            steps_used=state.step_count,
            tool_calls_used=state.tool_call_count,
            evidence_guard_calls_used=state.evidence_guard_call_count,
            terminal_reason=state.terminal_reason,
            action_history=state.action_history,
        )
