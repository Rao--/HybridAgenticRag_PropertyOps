from datetime import date
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from propertyops_mentor.context import Role
from propertyops_mentor.ingestion import (
    DocumentOwnershipMismatch,
    IngestionContext,
    SourceStatus,
    SourceType,
    UnsupportedSourceFormat,
    load_source,
)


PROJECT_ROOT = Path(__file__).parents[1]
DATA_ROOT = PROJECT_ROOT / "datasets" / "northstar" / "maple-grove"


def make_context(
    document_id: str,
    title: str,
    source_type: SourceType,
) -> IngestionContext:
    return IngestionContext(
        document_id=document_id,
        organization_id="northstar",
        property_id="maple-grove",
        title=title,
        source_type=source_type,
        status=SourceStatus.APPROVED,
        effective_date=date(2025, 3, 1),
        allowed_roles=(Role.MANAGER, Role.COORDINATOR, Role.TECHNICIAN),
    )


@pytest.mark.parametrize(
    ("path", "context", "expected_text", "location_prefix"),
    [
        (
            PROJECT_ROOT / "output/pdf/northstar-maple-grove-bosch-manual.pdf",
            make_context(
                "northstar-maple-grove-bosch-shem63w55n-v1",
                "Bosch SHEM63W55N Service Manual",
                SourceType.MANUFACTURER_MANUAL,
            ),
            "E24 indicates",
            "page ",
        ),
        (
            DATA_ROOT / "work_orders/reviewed_work_orders.csv",
            make_context(
                "northstar-maple-grove-reviewed-work-orders-v1",
                "Reviewed dishwasher work orders",
                SourceType.WORK_ORDER_HISTORY,
            ),
            "northstar-maple-grove-wo-1001",
            "row ",
        ),
        (
            DATA_ROOT / "assets/dishwashers.json",
            make_context(
                "northstar-maple-grove-dishwasher-assets-v1",
                "Maple Grove dishwasher inventory",
                SourceType.ASSET_INVENTORY,
            ),
            "SHEM63W55N",
            "asset_id=",
        ),
        (
            DATA_ROOT / "policies/after-hours-dishwasher.md",
            make_context(
                "northstar-maple-grove-after-hours-dishwasher-v1",
                "After-hours dishwasher response",
                SourceType.POLICY,
            ),
            "NorthStar on-call coordinator",
            "heading=",
        ),
    ],
)
def test_supported_formats_produce_normalized_langchain_documents(
    path: Path,
    context: IngestionContext,
    expected_text: str,
    location_prefix: str,
) -> None:
    documents = load_source(path, context)

    assert documents
    assert any(expected_text in document.page_content for document in documents)
    for document in documents:
        assert document.page_content.strip()
        assert document.metadata["document_id"] == context.document_id
        assert document.metadata["organization_id"] == "northstar"
        assert document.metadata["property_id"] == "maple-grove"
        assert document.metadata["title"] == context.title
        assert document.metadata["source_type"] == context.source_type.value
        assert document.metadata["status"] == "approved"
        assert document.metadata["effective_date"] == "2025-03-01"
        assert document.metadata["allowed_roles"] == [
            "manager",
            "coordinator",
            "technician",
        ]
        assert document.metadata["source_location"].startswith(location_prefix)


def test_unsupported_format_fails_loudly() -> None:
    context = make_context(
        "northstar-maple-grove-unsupported-v1",
        "Unsupported source",
        SourceType.POLICY,
    )

    with pytest.raises(UnsupportedSourceFormat, match="Unsupported source format '.exe'"):
        load_source("malicious-policy.exe", context)


def test_pdf_loader_skips_blank_pages_but_keeps_usable_pages(tmp_path: Path) -> None:
    source = tmp_path / "manual-with-blank-page.pdf"
    pdf = canvas.Canvas(str(source))
    pdf.showPage()
    pdf.drawString(72, 720, "Usable troubleshooting instructions")
    pdf.save()

    documents = load_source(
        source,
        make_context(
            "northstar-maple-grove-manual-with-blank-page-v1",
            "Manual with blank page",
            SourceType.MANUFACTURER_MANUAL,
        ),
    )

    assert len(documents) == 1
    assert "Usable troubleshooting instructions" in documents[0].page_content
    assert documents[0].metadata["source_location"] == "page 2"


@pytest.mark.parametrize(
    "organization_declaration",
    (
        "Organization: NorthStar",
        "Organization-ID: northstar",
        "organization_id: northstar",
    ),
)
def test_explicit_document_ownership_conflict_is_rejected(
    tmp_path: Path, organization_declaration: str
) -> None:
    source = tmp_path / "misfiled-policy.md"
    source.write_text(
        "# Misfiled policy\n\n"
        f"{organization_declaration}\n"
        "Property: Maple Grove\n",
        encoding="utf-8",
    )
    urbannest_context = IngestionContext(
        document_id="urbannest-cedar-court-misfiled-policy-v1",
        organization_id="urbannest",
        property_id="cedar-court",
        title="Misfiled policy",
        source_type=SourceType.POLICY,
        status=SourceStatus.APPROVED,
        effective_date=date(2025, 3, 1),
        allowed_roles=(Role.MANAGER,),
    )

    with pytest.raises(
        DocumentOwnershipMismatch,
        match="organization conflicts with trusted ingestion context",
    ):
        load_source(source, urbannest_context)
