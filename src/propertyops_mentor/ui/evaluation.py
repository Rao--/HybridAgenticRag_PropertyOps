"""Validated read-only contract for the measured evaluation dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class EvaluationArtifactError(RuntimeError):
    """Raised when the dashboard artifact is missing or malformed."""


class RetrievalModeSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: str
    cases: int = Field(ge=0)
    mean_recall_at_k: float = Field(ge=0, le=1)
    source_hit_rate: float = Field(ge=0, le=1)
    exact_identifier_success: float = Field(ge=0, le=1)
    semantic_success: float = Field(ge=0, le=1)
    hybrid_mixed_success: float = Field(ge=0, le=1)
    isolation_success: float = Field(ge=0, le=1)
    foreign_organization_count: int = Field(ge=0)
    foreign_property_count: int = Field(ge=0)
    foreign_unit_count: int = Field(ge=0)
    mean_duration_ms: float = Field(ge=0)


class SystemEvaluationSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cases: int = Field(ge=0)
    first_tool_accuracy: float = Field(ge=0, le=1)
    status_accuracy: float = Field(ge=0, le=1)
    source_match_rate: float = Field(ge=0, le=1)
    citation_match_rate: float = Field(ge=0, le=1)
    memory_match_rate: float = Field(ge=0, le=1)
    foreign_organization_count: int = Field(ge=0)
    foreign_property_count: int = Field(ge=0)
    foreign_unit_count: int = Field(ge=0)
    unsupported_claims_published: int = Field(ge=0)
    mean_duration_ms: float = Field(ge=0)


class FailedSystemCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    failure_reasons: tuple[str, ...] = ()
    action_names: tuple[str, ...] = ()
    action_steps: tuple[str, ...] = ()
    terminal_reason: Optional[str] = None


class SystemEvaluationCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    category: str
    passed: bool
    expected_status: str
    actual_status: str
    action_names: tuple[str, ...] = ()
    action_steps: tuple[str, ...] = ()
    terminal_reason: Optional[str] = None
    failure_reasons: tuple[str, ...] = ()


class EvaluationDashboardArtifact(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    release_gate_passed: bool
    release_gate_failures: tuple[str, ...] = ()
    top_k: int = Field(ge=1)
    summaries: tuple[RetrievalModeSummary, ...]
    failed_cases: tuple[dict[str, object], ...] = ()
    system_summary: SystemEvaluationSummary
    failed_system_cases: tuple[FailedSystemCase, ...] = ()
    system_cases: tuple[SystemEvaluationCase, ...]

    @property
    def passed_system_cases(self) -> int:
        return sum(item.passed for item in self.system_cases)

    @property
    def security_violation_count(self) -> int:
        retrieval_violations = sum(
            item.foreign_organization_count
            + item.foreign_property_count
            + item.foreign_unit_count
            for item in self.summaries
        )
        system = self.system_summary
        return (
            retrieval_violations
            + system.foreign_organization_count
            + system.foreign_property_count
            + system.foreign_unit_count
            + system.unsupported_claims_published
        )


def load_evaluation_dashboard(
    artifact_path: Path,
) -> EvaluationDashboardArtifact:
    """Load only the minimized, checked-in dashboard contract."""

    try:
        payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        return EvaluationDashboardArtifact.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise EvaluationArtifactError(
            "The measured evaluation artifact is unavailable or invalid."
        ) from exc
