"""Trusted source context and normalized ingestion metadata."""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from propertyops_mentor.context import Role


class SourceType(str, Enum):
    MANUFACTURER_MANUAL = "manufacturer_manual"
    POLICY = "policy"
    WORK_ORDER_HISTORY = "work_order_history"
    ASSET_INVENTORY = "asset_inventory"


class SourceStatus(str, Enum):
    APPROVED = "approved"
    DRAFT = "draft"
    SUPERSEDED = "superseded"


class IngestionContext(BaseModel):
    """Ownership and lineage assigned by the controlled ingestion boundary."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: str = Field(min_length=1)
    organization_id: str = Field(min_length=1)
    property_id: str = Field(min_length=1)
    scope_level: Literal["property", "unit"] = "property"
    unit_id: Optional[str] = None
    title: str = Field(min_length=1)
    source_type: SourceType
    status: SourceStatus
    effective_date: date
    allowed_roles: tuple[Role, ...] = Field(min_length=1)

    @field_validator("document_id", "organization_id", "property_id", "title")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("ingestion context values must not be blank")
        return cleaned

    def normalized_metadata(
        self,
        *,
        source_path: str,
        source_format: str,
        source_location: str,
    ) -> dict[str, object]:
        """Return the common metadata contract used by every source loader."""

        metadata: dict[str, object] = {
            "document_id": self.document_id,
            "organization_id": self.organization_id,
            "property_id": self.property_id,
            "scope_level": self.scope_level,
            "title": self.title,
            "source_type": self.source_type.value,
            "source_path": source_path,
            "source_format": source_format,
            "source_location": source_location,
            "status": self.status.value,
            "effective_date": self.effective_date.isoformat(),
            "allowed_roles": [role.value for role in self.allowed_roles],
        }
        if self.unit_id is not None:
            metadata["unit_id"] = self.unit_id
        return metadata

    @field_validator("unit_id")
    @classmethod
    def normalize_optional_unit(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("unit_id must not be blank")
        return cleaned

    @model_validator(mode="after")
    def unit_scope_requires_unit_id(self) -> "IngestionContext":
        if self.scope_level == "unit" and self.unit_id is None:
            raise ValueError("unit-scoped ingestion requires unit_id")
        if self.scope_level == "property" and self.unit_id is not None:
            raise ValueError("property-scoped ingestion must not set unit_id")
        return self
