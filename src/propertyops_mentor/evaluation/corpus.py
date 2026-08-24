"""Deterministic approved corpus used by the formal evaluation manifest."""

from __future__ import annotations

from langchain_core.documents import Document

from propertyops_mentor.ingestion import SMALL_CHUNK_PROFILE, SourceType, chunk_documents
from propertyops_mentor.retrieval.smoke_corpus import ALLOWED_RETRIEVAL_ROLES
from propertyops_mentor.synthetic_data import build_synthetic_catalog


MANUAL_TEXT = {
    "SHEM63W55N": (
        "Bosch SHEM63W55N dishwasher service guidance. Error E24 means the "
        "dishwasher did not drain as expected. Inspect and clean the filter, "
        "then inspect the drain hose for blockage or kinks before evaluating "
        "the drain pump. E24 alone does not prove that the pump failed."
    ),
    "WDT750SAKZ": (
        "Whirlpool WDT750SAKZ dishwasher service guidance. Error F9E1 means "
        "the appliance is not draining normally. Inspect the filter and drain "
        "hose, then run a drain test before evaluating components."
    ),
    "GDT650SYVFS": (
        "GE GDT650SYVFS dishwasher service guidance. Error H20 indicates a "
        "water-fill problem. Confirm the supply valve is open and inspect the "
        "inlet path before evaluating the inlet valve."
    ),
}


def _metadata(
    *,
    document_id: str,
    organization_id: str,
    property_id: str,
    title: str,
    source_type: str,
    source_location: str,
    scope_level: str,
    unit_id: str | None = None,
) -> dict[str, object]:
    values: dict[str, object] = {
        "document_id": document_id,
        "organization_id": organization_id,
        "property_id": property_id,
        "scope_level": scope_level,
        "title": title,
        "source_type": source_type,
        "source_path": "synthetic_evaluation_corpus",
        "source_format": "structured",
        "source_location": source_location,
        "status": "approved",
        "effective_date": "2026-01-15",
        "allowed_roles": ALLOWED_RETRIEVAL_ROLES,
    }
    if unit_id is not None:
        values["unit_id"] = unit_id
    return values


def build_evaluation_chunks() -> list[Document]:
    catalog = build_synthetic_catalog()
    documents: list[Document] = []

    for policy in catalog.policies:
        documents.append(
            Document(
                page_content=policy.body,
                metadata=_metadata(
                    document_id=policy.document_id,
                    organization_id=policy.organization_id,
                    property_id=policy.property_id,
                    title=policy.title,
                    source_type=SourceType.POLICY.value,
                    source_location=f"policy_id={policy.document_id}",
                    scope_level="property",
                ),
            )
        )

    seen_manuals: set[tuple[str, str, str]] = set()
    for asset in catalog.assets:
        key = (asset.organization_id, asset.property_id, asset.model_number)
        if key in seen_manuals:
            continue
        seen_manuals.add(key)
        document_id = (
            f"{asset.organization_id}-{asset.property_id}-manual-"
            f"{asset.model_number.casefold()}"
        )
        documents.append(
            Document(
                page_content=MANUAL_TEXT[asset.model_number],
                metadata=_metadata(
                    document_id=document_id,
                    organization_id=asset.organization_id,
                    property_id=asset.property_id,
                    title=f"{asset.manufacturer} {asset.model_number} service manual",
                    source_type=SourceType.MANUFACTURER_MANUAL.value,
                    source_location="section=troubleshooting",
                    scope_level="property",
                ),
            )
        )

    assets = {item.asset_id: item for item in catalog.assets}
    for work_order in catalog.work_orders:
        asset = assets[work_order.asset_id]
        documents.append(
            Document(
                page_content=(
                    f"Work order: {work_order.work_order_id}. Asset model: "
                    f"{asset.model_number}. Issue: {work_order.issue_summary} "
                    f"Reviewed resolution: {work_order.reviewed_resolution}"
                ),
                metadata=_metadata(
                    document_id=work_order.work_order_id,
                    organization_id=work_order.organization_id,
                    property_id=work_order.property_id,
                    unit_id=work_order.unit_id,
                    title="Reviewed dishwasher work order",
                    source_type=SourceType.WORK_ORDER_HISTORY.value,
                    source_location=f"work_order_id={work_order.work_order_id}",
                    scope_level="unit",
                ),
            )
        )

    return chunk_documents(documents, SMALL_CHUNK_PROFILE)
