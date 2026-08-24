import pytest
from pydantic import ValidationError

from propertyops_mentor.authorization import TenantGuard
from propertyops_mentor.context import RequestContext, Role
from propertyops_mentor.domain import Asset, AssetCategory, WorkOrder
from propertyops_mentor.synthetic_data import SyntheticCatalog, build_synthetic_catalog


def make_context() -> RequestContext:
    return RequestContext(
        organization_id="northstar",
        user_id="technician-17",
        session_id="session-003",
        role=Role.TECHNICIAN,
        allowed_property_ids={"maple-grove", "river-bend"},
        allowed_units=[
            {"property_id": "maple-grove", "unit_id": "unit-305"},
            {"property_id": "river-bend", "unit_id": "unit-210"},
        ],
        active_property_id="maple-grove",
        active_unit_id="unit-305",
        correlation_id="request-003",
    )


def test_catalog_contains_two_fictional_tenants_with_complete_property_records() -> None:
    catalog = build_synthetic_catalog()

    assert {item.organization_id for item in catalog.organizations} == {
        "northstar",
        "urbannest",
    }
    assert len(catalog.properties) == 4
    assert len(catalog.units) == 5
    assert len(catalog.assets) == 5
    assert len(catalog.policies) == len(catalog.properties)
    assert len(catalog.work_orders) == 25
    for organization_id in ("northstar", "urbannest"):
        assert (
            len(
                [
                    item
                    for item in catalog.work_orders
                    if item.organization_id == organization_id
                ]
            )
            >= 10
        )


def test_tenants_have_conflicting_workflows_and_an_intentionally_shared_model() -> None:
    catalog = build_synthetic_catalog()

    northstar_policy = next(
        item for item in catalog.policies if item.organization_id == "northstar"
    )
    urbannest_policy = next(
        item for item in catalog.policies if item.organization_id == "urbannest"
    )
    assert "internal NorthStar on-call coordinator" in northstar_policy.body
    assert "UrbanNest central maintenance hotline" in urbannest_policy.body

    shared_model_assets = [
        item for item in catalog.assets if item.model_number == "SHEM63W55N"
    ]
    assert {item.organization_id for item in shared_model_assets} == {
        "northstar",
        "urbannest",
    }


def test_scope_selection_excludes_other_properties_and_organizations() -> None:
    catalog = build_synthetic_catalog()
    scope = TenantGuard.authorize_property(make_context(), "river-bend")

    selected = catalog.for_scope(scope)

    assert selected.organization.organization_id == "northstar"
    assert selected.property.property_id == "river-bend"
    for record in (*selected.assets, *selected.policies, *selected.work_orders):
        assert record.organization_id == "northstar"
        assert record.property_id == "river-bend"


def test_shared_appliance_model_still_returns_only_authorized_scope() -> None:
    catalog = build_synthetic_catalog()
    scope = TenantGuard.authorize_property(make_context(), "maple-grove")

    selected = catalog.for_scope(scope)

    assert {item.model_number for item in selected.assets} == {"SHEM63W55N"}
    assert len(selected.work_orders) == 5
    assert all(item.organization_id == "northstar" for item in selected.work_orders)
    assert all(item.property_id == "maple-grove" for item in selected.work_orders)
    assert all("cedar-court" not in item.work_order_id for item in selected.work_orders)


def test_catalog_rejects_cross_tenant_asset_lineage() -> None:
    catalog = build_synthetic_catalog()
    invalid_asset = Asset(
        asset_id="invalid-cross-tenant-asset",
        organization_id="urbannest",
        property_id="maple-grove",
        unit_id="unit-305",
        name="Invalid fixture",
        category=AssetCategory.HVAC,
        manufacturer="Example Climate Systems",
        model_number="INVALID-1",
        location="Nowhere",
    )

    with pytest.raises(
        ValidationError, match="organization/property lineage is inconsistent"
    ):
        SyntheticCatalog(
            organizations=catalog.organizations,
            properties=catalog.properties,
            units=catalog.units,
            assets=(*catalog.assets, invalid_asset),
            policies=catalog.policies,
            work_orders=catalog.work_orders,
        )


def test_catalog_rejects_work_order_that_references_another_property_asset() -> None:
    catalog = build_synthetic_catalog()
    source = next(
        item for item in catalog.work_orders if item.property_id == "maple-grove"
    )
    cedar_asset = next(
        item for item in catalog.assets if item.property_id == "cedar-court"
    )
    invalid_work_order = WorkOrder(
        **{
            **source.model_dump(),
            "work_order_id": "northstar-maple-grove-wo-invalid-lineage",
            "asset_id": cedar_asset.asset_id,
        }
    )

    with pytest.raises(ValidationError, match="work order asset lineage is inconsistent"):
        SyntheticCatalog(
            organizations=catalog.organizations,
            properties=catalog.properties,
            units=catalog.units,
            assets=catalog.assets,
            policies=catalog.policies,
            work_orders=(*catalog.work_orders, invalid_work_order),
        )


def test_record_ids_are_stable_and_scope_readable() -> None:
    catalog = build_synthetic_catalog()

    for record in (*catalog.assets, *catalog.policies, *catalog.work_orders):
        expected_prefix = f"{record.organization_id}-{record.property_id}-"
        record_id = getattr(
            record,
            "asset_id",
            getattr(record, "document_id", getattr(record, "work_order_id", "")),
        )
        assert record_id.startswith(expected_prefix)


def test_synthetic_records_are_immutable() -> None:
    asset = build_synthetic_catalog().assets[0]

    with pytest.raises(ValidationError, match="frozen"):
        asset.property_id = "cedar-court"  # type: ignore[misc]
