"""Deterministic, fictional data for tenant-isolation and retrieval exercises."""

from __future__ import annotations

from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, model_validator

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.domain import (
    Asset,
    AssetCategory,
    Organization,
    PolicyDocument,
    Property,
    Unit,
    WorkOrder,
)


class TenantPropertyData(BaseModel):
    """Records for exactly one already-authorized organization and property."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    organization: Organization
    property: Property
    unit: Unit
    assets: tuple[Asset, ...]
    policies: tuple[PolicyDocument, ...]
    work_orders: tuple[WorkOrder, ...]


class SyntheticCatalog(BaseModel):
    """Validated source catalog; consumers can only select data with a TenantScope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    organizations: tuple[Organization, ...]
    properties: tuple[Property, ...]
    units: tuple[Unit, ...]
    assets: tuple[Asset, ...]
    policies: tuple[PolicyDocument, ...]
    work_orders: tuple[WorkOrder, ...]

    @model_validator(mode="after")
    def validate_lineage(self) -> "SyntheticCatalog":
        organizations = {item.organization_id for item in self.organizations}
        if len(organizations) != len(self.organizations):
            raise ValueError("organization identifiers must be unique")

        property_owners = {
            item.property_id: item.organization_id for item in self.properties
        }
        if len(property_owners) != len(self.properties):
            raise ValueError("property identifiers must be unique")
        if not set(property_owners.values()).issubset(organizations):
            raise ValueError("every property must belong to a known organization")

        unit_owners = {
            item.unit_id: (item.organization_id, item.property_id)
            for item in self.units
        }
        if len(unit_owners) != len(self.units):
            raise ValueError("unit identifiers must be unique")
        for item in self.units:
            if property_owners.get(item.property_id) != item.organization_id:
                raise ValueError("unit organization/property lineage is inconsistent")

        asset_owners = {
            item.asset_id: (item.organization_id, item.property_id)
            for item in self.assets
        }
        if len(asset_owners) != len(self.assets):
            raise ValueError("asset identifiers must be unique")

        for item in (*self.assets, *self.policies, *self.work_orders):
            if property_owners.get(item.property_id) != item.organization_id:
                raise ValueError("record organization/property lineage is inconsistent")

        for item in (*self.assets, *self.work_orders):
            if unit_owners.get(item.unit_id) != (
                item.organization_id,
                item.property_id,
            ):
                raise ValueError("record unit lineage is inconsistent")

        for item in self.work_orders:
            if asset_owners.get(item.asset_id) != (
                item.organization_id,
                item.property_id,
            ):
                raise ValueError("work order asset lineage is inconsistent")
            asset = next(value for value in self.assets if value.asset_id == item.asset_id)
            if asset.unit_id != item.unit_id:
                raise ValueError("work order unit/asset lineage is inconsistent")

        return self

    def for_scope(self, scope: TenantScope) -> TenantPropertyData:
        """Return only records inside a scope produced by the authorization boundary."""

        organization = next(
            (
                item
                for item in self.organizations
                if item.organization_id == scope.organization_id
            ),
            None,
        )
        property_record = next(
            (
                item
                for item in self.properties
                if item.organization_id == scope.organization_id
                and item.property_id == scope.property_id
            ),
            None,
        )
        if organization is None or property_record is None:
            raise LookupError("No synthetic data is configured for the authorized scope")

        unit = next(
            (
                item
                for item in self.units
                if item.organization_id == scope.organization_id
                and item.property_id == scope.property_id
                and item.unit_id == scope.unit_id
            ),
            None,
        )
        if unit is None:
            raise LookupError("No synthetic data is configured for the authorized unit")

        belongs_to_scope = lambda item: (  # noqa: E731 - concise local predicate
            item.organization_id == scope.organization_id
            and item.property_id == scope.property_id
        )
        return TenantPropertyData(
            organization=organization,
            property=property_record,
            unit=unit,
            assets=tuple(
                item
                for item in self.assets
                if belongs_to_scope(item) and item.unit_id == scope.unit_id
            ),
            policies=tuple(item for item in self.policies if belongs_to_scope(item)),
            work_orders=tuple(
                item
                for item in self.work_orders
                if belongs_to_scope(item) and item.unit_id == scope.unit_id
            ),
        )


def build_synthetic_catalog() -> SyntheticCatalog:
    """Create stable fictional fixtures with deliberately similar tenant records."""

    organizations = (
        Organization(
            organization_id="northstar", name="NorthStar Property Management"
        ),
        Organization(organization_id="urbannest", name="UrbanNest Living"),
    )
    properties = (
        Property(
            property_id="maple-grove",
            organization_id="northstar",
            name="Maple Grove Apartments",
            address="100 Fictional Maple Way, Madison, WI",
        ),
        Property(
            property_id="river-bend",
            organization_id="northstar",
            name="River Bend Flats",
            address="200 Fictional River Road, Madison, WI",
        ),
        Property(
            property_id="cedar-court",
            organization_id="urbannest",
            name="Cedar Court Residences",
            address="300 Fictional Cedar Street, Austin, TX",
        ),
        Property(
            property_id="sunset-lofts",
            organization_id="urbannest",
            name="Sunset Lofts",
            address="400 Fictional Sunset Avenue, Austin, TX",
        ),
    )

    units = (
        Unit(
            unit_id="unit-305",
            organization_id="northstar",
            property_id="maple-grove",
            label="Unit 305",
        ),
        Unit(
            unit_id="unit-306",
            organization_id="northstar",
            property_id="maple-grove",
            label="Unit 306",
        ),
        Unit(
            unit_id="unit-210",
            organization_id="northstar",
            property_id="river-bend",
            label="Unit 210",
        ),
        Unit(
            unit_id="unit-112",
            organization_id="urbannest",
            property_id="cedar-court",
            label="Unit 112",
        ),
        Unit(
            unit_id="unit-408",
            organization_id="urbannest",
            property_id="sunset-lofts",
            label="Unit 408",
        ),
    )

    asset_details = (
        (
            properties[0],
            units[0],
            "dishwasher-305",
            "Unit 305 Dishwasher",
            "Bosch",
            "SHEM63W55N",
            "Unit 305 kitchen",
        ),
        (
            properties[0],
            units[1],
            "dishwasher-306",
            "Unit 306 Dishwasher",
            "Bosch",
            "SHEM63W55N",
            "Unit 306 kitchen",
        ),
        (
            properties[1],
            units[2],
            "dishwasher-210",
            "Unit 210 Dishwasher",
            "Whirlpool",
            "WDT750SAKZ",
            "Unit 210 kitchen",
        ),
        (
            properties[2],
            units[3],
            "dishwasher-112",
            "Unit 112 Dishwasher",
            "Bosch",
            "SHEM63W55N",
            "Unit 112 kitchen",
        ),
        (
            properties[3],
            units[4],
            "dishwasher-408",
            "Unit 408 Dishwasher",
            "GE",
            "GDT650SYVFS",
            "Unit 408 kitchen",
        ),
    )
    assets = tuple(
        Asset(
            asset_id=(
                f"{property_record.organization_id}-{property_record.property_id}-"
                f"{asset_suffix}"
            ),
            organization_id=property_record.organization_id,
            property_id=property_record.property_id,
            unit_id=unit.unit_id,
            name=name,
            category=AssetCategory.DISHWASHER,
            manufacturer=manufacturer,
            model_number=model_number,
            location=location,
        )
        for (
            property_record,
            unit,
            asset_suffix,
            name,
            manufacturer,
            model_number,
            location,
        ) in asset_details
    )

    policies = tuple(
        PolicyDocument(
            document_id=(
                f"{property_record.organization_id}-{property_record.property_id}-"
                "after-hours-dishwasher"
            ),
            organization_id=property_record.organization_id,
            property_id=property_record.property_id,
            title="After-hours dishwasher response",
            body=(
                "For an active leak, tell the resident to stop using the appliance "
                "and escalate immediately. For other after-hours dishwasher issues, "
                "contact the internal NorthStar on-call coordinator before NorthStar "
                "Appliance Service is engaged."
                if property_record.organization_id == "northstar"
                else "For an active leak, tell the resident to stop using the "
                "appliance and escalate immediately. Report other after-hours "
                "dishwasher issues to the UrbanNest central maintenance hotline, "
                "which dispatches UrbanNest Home Systems."
            ),
            effective_date=date(2026, 1, 15),
        )
        for property_record in properties
    )

    issue_resolution_pairs = (
        (
            "Dishwasher did not drain at the end of the cycle.",
            "The technician followed the approved manual, cleaned the filter, "
            "inspected the drain hose, and verified a complete drain cycle.",
        ),
        (
            "Resident reported intermittent draining and unusual pump noise.",
            "The technician removed debris from the sump area and verified normal "
            "pump operation through two test cycles.",
        ),
        (
            "Water was visible beneath the dishwasher door.",
            "The resident stopped using the appliance. The technician inspected "
            "the door seal, replaced the damaged gasket, and completed a leak test.",
        ),
        (
            "Dishwasher would not start after the door was closed.",
            "The technician inspected and replaced the failed door-latch assembly, "
            "then confirmed the safety interlock and normal operation.",
        ),
        (
            "Resident reported odor and residue after completed cycles.",
            "The technician cleaned the filter and spray arms, checked detergent "
            "use, and confirmed water temperature and spray-arm movement.",
        ),
    )
    work_orders = tuple(
        WorkOrder(
            work_order_id=(
                f"{asset.organization_id}-{asset.property_id}-{asset.unit_id}-"
                f"wo-{1001 + index}"
            ),
            organization_id=asset.organization_id,
            property_id=asset.property_id,
            unit_id=asset.unit_id,
            asset_id=asset.asset_id,
            issue_summary=(
                f"Bosch E24: {issue}"
                if index == 0 and asset.model_number == "SHEM63W55N"
                else issue
            ),
            reviewed_resolution=resolution,
            completed_at=datetime(
                2026, 5 + index, 10 + index, 18, 30, tzinfo=timezone.utc
            ),
            reviewer_id=f"{asset.organization_id}-reviewer-1",
            safety_tags=("stop-use-on-leak", "reviewed-resolution"),
        )
        for asset in assets
        for index, (issue, resolution) in enumerate(issue_resolution_pairs)
    )

    return SyntheticCatalog(
        organizations=organizations,
        properties=properties,
        units=units,
        assets=assets,
        policies=policies,
        work_orders=work_orders,
    )
