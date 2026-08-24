"""Small deterministic corpus for the first live tenant-isolation proof."""

from __future__ import annotations

from langchain_core.documents import Document

from propertyops_mentor.context import Role
from propertyops_mentor.ingestion import SMALL_CHUNK_PROFILE, SourceType, chunk_documents
from propertyops_mentor.synthetic_data import build_synthetic_catalog


ALLOWED_RETRIEVAL_ROLES = [
    Role.MANAGER.value,
    Role.COORDINATOR.value,
    Role.TECHNICIAN.value,
]


def build_smoke_chunks() -> list[Document]:
    """Create two policies and two reviewed work orders across two tenants."""

    catalog = build_synthetic_catalog()
    selected_properties = {
        ("northstar", "maple-grove"),
        ("urbannest", "cedar-court"),
    }
    documents: list[Document] = []

    for policy in catalog.policies:
        if (policy.organization_id, policy.property_id) not in selected_properties:
            continue
        documents.append(
            Document(
                page_content=policy.body,
                metadata={
                    "document_id": policy.document_id,
                    "organization_id": policy.organization_id,
                    "property_id": policy.property_id,
                    "scope_level": "property",
                    "title": policy.title,
                    "source_type": SourceType.POLICY.value,
                    "source_path": "synthetic_catalog/policies",
                    "source_format": "structured",
                    "source_location": f"policy_id={policy.document_id}",
                    "status": "approved",
                    "effective_date": policy.effective_date.isoformat(),
                    "allowed_roles": ALLOWED_RETRIEVAL_ROLES,
                },
            )
        )

    asset_units = {item.asset_id: item.unit_id for item in catalog.assets}
    work_order_seen: set[str] = set()
    for work_order in catalog.work_orders:
        owner = (work_order.organization_id, work_order.property_id)
        if owner not in selected_properties or work_order.asset_id in work_order_seen:
            continue
        work_order_seen.add(work_order.asset_id)
        documents.append(
            Document(
                page_content=(
                    f"Issue: {work_order.issue_summary}\n"
                    f"Reviewed resolution: {work_order.reviewed_resolution}"
                ),
                metadata={
                    "document_id": work_order.work_order_id,
                    "organization_id": work_order.organization_id,
                    "property_id": work_order.property_id,
                    "scope_level": "unit",
                    "unit_id": asset_units[work_order.asset_id],
                    "title": "Reviewed dishwasher work order",
                    "source_type": SourceType.WORK_ORDER_HISTORY.value,
                    "source_path": "synthetic_catalog/work_orders",
                    "source_format": "structured",
                    "source_location": (
                        f"work_order_id={work_order.work_order_id}"
                    ),
                    "status": "approved",
                    "effective_date": work_order.completed_at.date().isoformat(),
                    "allowed_roles": ALLOWED_RETRIEVAL_ROLES,
                },
            )
        )

    return chunk_documents(documents, SMALL_CHUNK_PROFILE)
