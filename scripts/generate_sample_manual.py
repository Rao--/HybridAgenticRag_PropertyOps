"""Generate the small fictional PDF manual used by ingestion demos and tests."""

from __future__ import annotations

import argparse
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


DEFAULT_OUTPUT = Path("output/pdf/northstar-maple-grove-bosch-manual.pdf")


def _page_footer(canvas: object, document: object) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.HexColor("#52606D"))
    canvas.drawString(0.75 * inch, 0.5 * inch, "Fictional training source")
    canvas.drawRightString(
        7.75 * inch, 0.5 * inch, f"Page {document.page}"
    )
    canvas.restoreState()


def generate_manual(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "ManualTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=30,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#16324F"),
        spaceAfter=24,
    )
    heading = ParagraphStyle(
        "ManualHeading",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=22,
        textColor=colors.HexColor("#16324F"),
        spaceAfter=12,
    )
    body = ParagraphStyle(
        "ManualBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=11,
        leading=17,
        textColor=colors.HexColor("#243B53"),
        spaceAfter=10,
    )

    document = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title="Bosch SHEM63W55N Service Manual - Fictional Training Extract",
        author="PropertyOps Mentor",
    )
    details = Table(
        [
            ["Model", "SHEM63W55N"],
            ["Source type", "Manufacturer manual - training extract"],
            ["Effective date", "2025-03-01"],
            ["Document status", "Approved for fictional demo"],
        ],
        colWidths=[1.5 * inch, 4.75 * inch],
    )
    details.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2F8")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#243B53")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BCCCDC")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    story = [
        Spacer(1, 0.6 * inch),
        Paragraph("Bosch SHEM63W55N", title),
        Paragraph("Service Manual - Fictional Training Extract", styles["Heading2"]),
        Spacer(1, 0.35 * inch),
        details,
        Spacer(1, 0.4 * inch),
        Paragraph(
            "This document is synthetic project data. It is not an official Bosch "
            "manual and must not be used for real appliance repair.",
            body,
        ),
        PageBreak(),
        Paragraph("Troubleshooting: E24 drain condition", heading),
        Paragraph(
            "E24 indicates that the dishwasher did not drain as expected. Record "
            "the displayed code and stop the cycle before inspection.",
            body,
        ),
        Paragraph(
            "Inspect the removable filter and the accessible drain-hose routing "
            "before evaluating the drain pump. Do not replace the pump solely "
            "because an E24 code is displayed.",
            body,
        ),
        Paragraph(
            "After the approved checks are complete, run a supervised drain cycle "
            "and record the result in the work order. Escalate active leaks "
            "immediately under the property's approved policy.",
            body,
        ),
    ]
    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    generated = generate_manual(args.output)
    print(generated)


if __name__ == "__main__":
    main()
