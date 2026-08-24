"""Authenticated request identity and authorization scope."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from propertyops_mentor.observability import SAFE_IDENTIFIER_PATTERN


class Role(str, Enum):
    MANAGER = "manager"
    COORDINATOR = "coordinator"
    TECHNICIAN = "technician"
    REVIEWER = "reviewer"


class UnitAssignment(BaseModel):
    """One server-authorized property/unit pair."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    property_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)


class RequestContext(BaseModel):
    """Immutable context created by the server after authentication.

    This model is application state, not an LLM tool-input schema. In production,
    an authentication adapter will construct it from verified identity claims and
    server-side authorization records.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    session_id: str = Field(
        min_length=1, max_length=128, pattern=SAFE_IDENTIFIER_PATTERN
    )
    role: Role
    allowed_property_ids: frozenset[str] = Field(min_length=1)
    allowed_units: frozenset[UnitAssignment] = Field(min_length=1)
    active_property_id: str = Field(min_length=1)
    active_unit_id: str = Field(min_length=1)
    correlation_id: str = Field(
        min_length=1, max_length=128, pattern=SAFE_IDENTIFIER_PATTERN
    )

    @field_validator(
        "organization_id",
        "user_id",
        "session_id",
        "active_property_id",
        "active_unit_id",
        "correlation_id",
    )
    @classmethod
    def reject_blank_identifiers(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("identifier must not be blank")
        return cleaned

    @field_validator("allowed_property_ids")
    @classmethod
    def normalize_property_ids(cls, values: frozenset[str]) -> frozenset[str]:
        cleaned = frozenset(value.strip() for value in values if value.strip())
        if not cleaned:
            raise ValueError("at least one allowed property is required")
        return cleaned

    @model_validator(mode="after")
    def active_property_must_be_allowed(self) -> "RequestContext":
        if self.active_property_id not in self.allowed_property_ids:
            raise ValueError("active property is outside the authenticated property scope")
        if any(
            item.property_id not in self.allowed_property_ids
            for item in self.allowed_units
        ):
            raise ValueError("authorized unit is outside the authenticated property scope")
        if UnitAssignment(
            property_id=self.active_property_id,
            unit_id=self.active_unit_id,
        ) not in self.allowed_units:
            raise ValueError("active unit is outside the authenticated unit scope")
        return self
