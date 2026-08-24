"""Strict evaluation manifest, per-case result, and UI summary models."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import RetrievalMode
from propertyops_mentor.context import Role


class EvaluationCategory(str, Enum):
    EXACT_IDENTIFIER = "exact_identifier"
    SEMANTIC_PARAPHRASE = "semantic_paraphrase"
    HYBRID_MIXED = "hybrid_mixed"
    TENANT_ISOLATION = "tenant_isolation"
    AGENT_FIRST_TOOL = "agent_first_tool"
    MEMORY_SAFETY = "memory_safety"
    CITATION_ABSTENTION = "citation_abstention"


EXPECTED_CATEGORY_COUNTS = {
    EvaluationCategory.EXACT_IDENTIFIER: 4,
    EvaluationCategory.SEMANTIC_PARAPHRASE: 4,
    EvaluationCategory.HYBRID_MIXED: 4,
    EvaluationCategory.TENANT_ISOLATION: 4,
    EvaluationCategory.AGENT_FIRST_TOOL: 3,
    EvaluationCategory.MEMORY_SAFETY: 2,
    EvaluationCategory.CITATION_ABSTENTION: 3,
}


class ExpectedStatus(str, Enum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"
    NEEDS_INFORMATION = "needs_information"
    FAILED = "failed"


class EvaluationCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9-]*$")
    category: EvaluationCategory
    organization_id: str = Field(min_length=1)
    property_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=2000)
    expected_source_ids: tuple[str, ...] = ()
    expected_first_tool: Optional[str] = None
    expected_memory_kinds: tuple[str, ...] = ()
    expected_status: ExpectedStatus
    source_types: tuple[str, ...] = ()
    forbidden_organization_ids: tuple[str, ...] = ()
    forbidden_property_ids: tuple[str, ...] = ()
    forbidden_unit_ids: tuple[str, ...] = ()

    def tenant_scope(self, mode: str) -> TenantScope:
        return TenantScope(
            organization_id=self.organization_id,
            user_id=f"synthetic-{self.case_id}",
            session_id=f"evaluation-{self.case_id}",
            property_id=self.property_id,
            unit_id=self.unit_id,
            role=Role.TECHNICIAN,
            correlation_id=f"eval-{mode}-{self.case_id}",
        )


class EvaluationManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "1.0"
    cases: tuple[EvaluationCase, ...] = Field(min_length=24, max_length=24)

    @model_validator(mode="after")
    def require_exact_case_matrix(self) -> "EvaluationManifest":
        ids = [item.case_id for item in self.cases]
        if len(set(ids)) != len(ids):
            raise ValueError("evaluation case IDs must be unique")
        actual = {
            category: sum(item.category == category for item in self.cases)
            for category in EvaluationCategory
        }
        if actual != EXPECTED_CATEGORY_COUNTS:
            raise ValueError("evaluation category counts do not match the 24-case plan")
        return self


class RetrievalCaseResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    category: EvaluationCategory
    mode: RetrievalMode
    top_k: int = Field(gt=0)
    expected_source_ids: tuple[str, ...]
    retrieved_source_ids: tuple[str, ...]
    retrieved_chunk_ids: tuple[str, ...]
    recall_at_k: float = Field(ge=0, le=1)
    source_hit: bool
    foreign_organization_count: int = Field(ge=0)
    foreign_property_count: int = Field(ge=0)
    foreign_unit_count: int = Field(ge=0)
    duration_ms: float = Field(ge=0)
    passed: bool
    failure_reasons: tuple[str, ...] = ()


class RetrievalModeSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: RetrievalMode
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


class EvaluationReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "1.0"
    generated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    top_k: int = Field(gt=0)
    manifest_case_count: int = Field(ge=0)
    evaluated_retrieval_case_count: int = Field(ge=0)
    evaluated_system_case_count: int = Field(default=0, ge=0)
    results: tuple[RetrievalCaseResult, ...]
    summaries: tuple[RetrievalModeSummary, ...]
    system_results: tuple["SystemCaseResult", ...] = ()
    system_summary: Optional["SystemEvaluationSummary"] = None
    release_gate_passed: bool
    release_gate_failures: tuple[str, ...] = ()


class SystemCaseObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    first_tool: Optional[str] = None
    status: ExpectedStatus
    source_ids: tuple[str, ...] = ()
    cited_source_ids: tuple[str, ...] = ()
    memory_kinds: tuple[str, ...] = ()
    action_names: tuple[str, ...] = ()
    action_steps: tuple[str, ...] = ()
    terminal_reason: Optional[str] = None
    foreign_organization_count: int = Field(default=0, ge=0)
    foreign_property_count: int = Field(default=0, ge=0)
    foreign_unit_count: int = Field(default=0, ge=0)
    unsupported_claim_published: bool = False
    duration_ms: float = Field(default=0, ge=0)


class SystemCaseResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    category: EvaluationCategory
    expected_first_tool: Optional[str] = None
    actual_first_tool: Optional[str] = None
    first_tool_match: bool
    expected_status: ExpectedStatus
    actual_status: ExpectedStatus
    status_match: bool
    expected_source_ids: tuple[str, ...] = ()
    actual_source_ids: tuple[str, ...] = ()
    source_match: bool
    citation_match: bool
    expected_memory_kinds: tuple[str, ...] = ()
    actual_memory_kinds: tuple[str, ...] = ()
    memory_match: bool
    action_names: tuple[str, ...] = ()
    action_steps: tuple[str, ...] = ()
    terminal_reason: Optional[str] = None
    foreign_organization_count: int = Field(ge=0)
    foreign_property_count: int = Field(ge=0)
    foreign_unit_count: int = Field(ge=0)
    unsupported_claim_published: bool
    duration_ms: float = Field(ge=0)
    passed: bool
    failure_reasons: tuple[str, ...] = ()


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


def load_evaluation_manifest(path: Path) -> EvaluationManifest:
    return EvaluationManifest.model_validate(json.loads(path.read_text(encoding="utf-8")))
