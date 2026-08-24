"""LLM-visible inputs and server-owned structured tool results."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.retrieval import RetrievalHit
from propertyops_mentor.retrieval.scope import metadata_is_permitted


class ToolStatus(str, Enum):
    SUCCESS = "success"
    NOT_FOUND = "not_found"
    TIMEOUT = "timeout"
    FAILED = "failed"


class ToolIsolationViolation(RuntimeError):
    """Raised when retrieved evidence conflicts with server-owned scope."""


class KnowledgeSearchInput(BaseModel):
    """LLM-visible inputs; tenant identifiers are deliberately absent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query must not be blank")
        return cleaned


class WorkOrderSearchInput(KnowledgeSearchInput):
    """Separate type documents the reviewed-history capability."""


class AssetProfileInput(BaseModel):
    """Exact structured-data reference visible to the LLM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_reference: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[str] = Field(default=None, min_length=1, max_length=80)

    @field_validator("asset_reference")
    @classmethod
    def normalize_reference(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("asset_reference must not be blank")
        return cleaned

    @field_validator("category")
    @classmethod
    def normalize_category(cls, value: Optional[str]) -> Optional[str]:
        return value.strip().casefold() if value is not None else None

    @model_validator(mode="after")
    def require_reference_or_category(self) -> "AssetProfileInput":
        if self.asset_reference is None and self.category is None:
            raise ValueError("asset_reference or category is required")
        return self


class Evidence(BaseModel):
    """Bounded cited content retained with trusted tenant lineage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    organization_id: str = Field(min_length=1)
    property_id: str = Field(min_length=1)
    scope_level: str = Field(default="property", pattern=r"^(property|unit)$")
    unit_id: Optional[str] = None
    title: str = Field(min_length=1)
    source_type: str = Field(min_length=1)
    source_location: str = Field(min_length=1)
    excerpt: str = Field(min_length=1, max_length=500)
    score: float
    score_kind: str = Field(min_length=1)


class AssetProfile(BaseModel):
    """Deterministic structured asset data, without incidents or work orders."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    organization_id: str
    property_id: str
    unit_id: str
    name: str
    category: str
    manufacturer: str
    model_number: str
    location: str


class EvidenceToolResult(BaseModel):
    """Predictable result used for knowledge and work-order tool branches."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    correlation_id: str = Field(min_length=1)
    status: ToolStatus
    evidence: tuple[Evidence, ...] = Field(default_factory=tuple, max_length=10)
    error_code: Optional[str] = None

    @model_validator(mode="after")
    def status_matches_evidence(self) -> "EvidenceToolResult":
        if self.status == ToolStatus.SUCCESS and not self.evidence:
            raise ValueError("success requires evidence")
        if self.status != ToolStatus.SUCCESS and self.evidence:
            raise ValueError("non-success result cannot contain evidence")
        if self.status == ToolStatus.SUCCESS and self.error_code is not None:
            raise ValueError("success cannot contain an error code")
        if self.status != ToolStatus.SUCCESS and not self.error_code:
            raise ValueError("non-success result requires an error code")
        return self


class AssetToolResult(BaseModel):
    """Predictable result used by the structured asset lookup branch."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    correlation_id: str = Field(min_length=1)
    status: ToolStatus
    asset: Optional[AssetProfile] = None
    error_code: Optional[str] = None

    @model_validator(mode="after")
    def status_matches_asset(self) -> "AssetToolResult":
        if self.status == ToolStatus.SUCCESS and self.asset is None:
            raise ValueError("success requires an asset")
        if self.status != ToolStatus.SUCCESS and self.asset is not None:
            raise ValueError("non-success result cannot contain an asset")
        if self.status == ToolStatus.SUCCESS and self.error_code is not None:
            raise ValueError("success cannot contain an error code")
        if self.status != ToolStatus.SUCCESS and not self.error_code:
            raise ValueError("non-success result requires an error code")
        return self


def evidence_from_hit(hit: RetrievalHit, scope: TenantScope) -> Evidence:
    """Validate lineage again before a retrieval hit becomes agent evidence."""

    if not metadata_is_permitted(hit.metadata, scope):
        raise ToolIsolationViolation("retrieval evidence is outside TenantScope")
    required = ("document_id", "title", "source_type", "source_location")
    missing = [field for field in required if not hit.metadata.get(field)]
    if missing:
        raise ToolIsolationViolation(
            "retrieval evidence is missing trusted lineage: " + ", ".join(missing)
        )
    normalized = " ".join(hit.page_content.split())
    excerpt = normalized if len(normalized) <= 500 else normalized[:497].rstrip() + "..."
    return Evidence(
        chunk_id=hit.chunk_id,
        document_id=str(hit.metadata["document_id"]),
        organization_id=scope.organization_id,
        property_id=scope.property_id,
        scope_level=str(hit.metadata["scope_level"]),
        unit_id=(
            str(hit.metadata["unit_id"])
            if hit.metadata.get("unit_id") is not None
            else None
        ),
        title=str(hit.metadata["title"]),
        source_type=str(hit.metadata["source_type"]),
        source_location=str(hit.metadata["source_location"]),
        excerpt=excerpt,
        score=hit.score,
        score_kind=hit.score_kind,
    )
