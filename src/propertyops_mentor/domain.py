"""Validated domain records used by ingestion and retrieval slices."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DomainRecord(BaseModel):
    """Immutable base model for synthetic and persisted domain records."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def reject_blank_strings(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("text values must not be blank")
            return cleaned
        return value


class Organization(DomainRecord):
    organization_id: str
    name: str


class Property(DomainRecord):
    property_id: str
    organization_id: str
    name: str
    address: str


class Unit(DomainRecord):
    unit_id: str
    organization_id: str
    property_id: str
    label: str


class AssetCategory(str, Enum):
    DISHWASHER = "dishwasher"
    HVAC = "hvac"
    WATER_HEATER = "water_heater"
    FIRE_SAFETY = "fire_safety"


class Asset(DomainRecord):
    asset_id: str
    organization_id: str
    property_id: str
    unit_id: str
    name: str
    category: AssetCategory
    manufacturer: str
    model_number: str
    location: str


class PolicyDocument(DomainRecord):
    document_id: str
    organization_id: str
    property_id: str
    title: str
    body: str
    effective_date: date


class WorkOrder(DomainRecord):
    work_order_id: str
    organization_id: str
    property_id: str
    unit_id: str
    asset_id: str
    issue_summary: str
    reviewed_resolution: str
    completed_at: datetime
    reviewer_id: str
    safety_tags: tuple[str, ...] = Field(default_factory=tuple)
