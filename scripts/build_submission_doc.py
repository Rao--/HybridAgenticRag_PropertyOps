"""Build the Google-Docs-ready PropertyOps Mentor submission report."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/project-submission-report.md"
OUTPUT = Path("/private/tmp/PropertyOps_Mentor_Project_Report-draft.docx")


def set_run_font(run, *, size: float, color: str = "000000", bold=None, italic=None):
    run.font.name = "Arial"
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Arial")
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Arial")
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def configure_styles(document: Document) -> None:
    tokens = {
        "Normal": (11, "000000", 0, 8, 1.15),
        "Heading 1": (20, "000000", 20, 6, 1.0),
        "Heading 2": (16, "000000", 18, 6, 1.0),
        "Heading 3": (14, "434343", 16, 4, 1.0),
    }
    for style_name, (size, color, before, after, spacing) in tokens.items():
        style = document.styles[style_name]
        style.font.name = "Arial"
        style._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Arial")
        style._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Arial")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = False
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.line_spacing = spacing
        if style_name.startswith("Heading"):
            style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            style.paragraph_format.left_indent = Inches(0)
            style.paragraph_format.right_indent = Inches(0)
            style.paragraph_format.first_line_indent = Inches(0)
            style.paragraph_format.keep_with_next = True

    for style_name in ("List Bullet", "List Number"):
        style = document.styles[style_name]
        style.font.name = "Arial"
        style._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Arial")
        style._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Arial")
        style.font.size = Pt(11)
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.25)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.line_spacing = 1.15


def create_numbering(document: Document, *, ordered: bool) -> int:
    numbering = document.part.numbering_part.element
    abstract_ids = [
        int(item.get(qn("w:abstractNumId")))
        for item in numbering.findall(qn("w:abstractNum"))
    ]
    number_ids = [
        int(item.get(qn("w:numId"))) for item in numbering.findall(qn("w:num"))
    ]
    abstract_id = max(abstract_ids, default=-1) + 1
    number_id = max(number_ids, default=0) + 1

    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    multi = OxmlElement("w:multiLevelType")
    multi.set(qn("w:val"), "singleLevel")
    abstract.append(multi)
    level = OxmlElement("w:lvl")
    level.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:start")
    start.set(qn("w:val"), "1")
    level.append(start)
    number_format = OxmlElement("w:numFmt")
    number_format.set(qn("w:val"), "decimal" if ordered else "bullet")
    level.append(number_format)
    level_text = OxmlElement("w:lvlText")
    level_text.set(qn("w:val"), "%1." if ordered else "●")
    level.append(level_text)
    suffix = OxmlElement("w:suff")
    suffix.set(qn("w:val"), "tab")
    level.append(suffix)
    level_ppr = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "num")
    tab.set(qn("w:pos"), "720")
    tabs.append(tab)
    level_ppr.append(tabs)
    indent = OxmlElement("w:ind")
    indent.set(qn("w:left"), "720")
    indent.set(qn("w:hanging"), "360")
    level_ppr.append(indent)
    level.append(level_ppr)
    level_rpr = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Arial")
    fonts.set(qn("w:hAnsi"), "Arial")
    level_rpr.append(fonts)
    level.append(level_rpr)
    abstract.append(level)
    numbering.insert(0, abstract)

    number = OxmlElement("w:num")
    number.set(qn("w:numId"), str(number_id))
    reference = OxmlElement("w:abstractNumId")
    reference.set(qn("w:val"), str(abstract_id))
    number.append(reference)
    numbering.append(number)
    return number_id


def apply_numbering(paragraph, number_id: int) -> None:
    properties = paragraph._p.get_or_add_pPr()
    numbering_properties = OxmlElement("w:numPr")
    level = OxmlElement("w:ilvl")
    level.set(qn("w:val"), "0")
    number = OxmlElement("w:numId")
    number.set(qn("w:val"), str(number_id))
    numbering_properties.append(level)
    numbering_properties.append(number)
    properties.append(numbering_properties)


def add_text(
    document: Document,
    text: str,
    *,
    style: str | None = None,
    number_id: int | None = None,
):
    paragraph = document.add_paragraph(style=style)
    if number_id is not None:
        apply_numbering(paragraph, number_id)
        paragraph.paragraph_format.keep_together = True
        paragraph.paragraph_format.space_after = Pt(4)
        paragraph.paragraph_format.line_spacing = 1.15
    run = paragraph.add_run(text.replace("`", ""))
    set_run_font(run, size=11)
    return paragraph


def add_image(document: Document, source: Path, alt_text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(8)
    paragraph.paragraph_format.space_after = Pt(3)
    run = paragraph.add_run()
    run.add_picture(str(source), width=Inches(6.5))
    inline_shape = document.inline_shapes[-1]
    inline_shape._inline.docPr.set("descr", alt_text)

    caption = document.add_paragraph()
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(0)
    caption.paragraph_format.space_after = Pt(10)
    caption_run = caption.add_run(alt_text)
    set_run_font(caption_run, size=9, color="555555", italic=True)


def build() -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(1)
    section.right_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    configure_styles(document)
    bullet_number_id = create_numbering(document, ordered=False)
    ordered_number_id = create_numbering(document, ordered=True)

    document.core_properties.title = "PropertyOps Mentor Project Report"
    document.core_properties.subject = (
        "Tenant-safe, evidence-grounded Agentic RAG for property maintenance"
    )
    document.core_properties.author = "PropertyOps Mentor Project Team"
    document.core_properties.keywords = (
        "Agentic RAG, tenant isolation, hybrid retrieval, evidence verification"
    )

    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    paragraph_buffer: list[str] = []
    title_seen = False
    subtitle_seen = False
    metadata_seen = False

    def flush_paragraph() -> None:
        if not paragraph_buffer:
            return
        text = " ".join(part.strip() for part in paragraph_buffer).strip()
        paragraph_buffer.clear()
        if text:
            add_text(document, text)

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            continue

        image_match = re.fullmatch(r"!\[(.+)]\((.+)\)", line)
        if image_match:
            flush_paragraph()
            alt_text, relative_path = image_match.groups()
            add_image(document, (SOURCE.parent / relative_path).resolve(), alt_text)
            continue

        if line.startswith("# ") and not title_seen:
            flush_paragraph()
            title_seen = True
            title = document.add_paragraph()
            title.paragraph_format.space_before = Pt(0)
            title.paragraph_format.space_after = Pt(3)
            title.paragraph_format.keep_with_next = True
            title_run = title.add_run(line[2:].strip())
            set_run_font(title_run, size=26, bold=False)
            continue

        if line.startswith("## ") and title_seen and not subtitle_seen:
            flush_paragraph()
            subtitle_seen = True
            subtitle = document.add_paragraph()
            subtitle.paragraph_format.space_before = Pt(0)
            subtitle.paragraph_format.space_after = Pt(5)
            subtitle.paragraph_format.keep_with_next = True
            subtitle_run = subtitle.add_run(line[3:].strip())
            set_run_font(subtitle_run, size=15, color="555555", bold=False)
            continue

        if subtitle_seen and not metadata_seen and not line.startswith("#"):
            flush_paragraph()
            metadata_seen = True
            metadata = document.add_paragraph()
            metadata.paragraph_format.space_before = Pt(0)
            metadata.paragraph_format.space_after = Pt(14)
            metadata_run = metadata.add_run(line.replace("·", "|"))
            set_run_font(metadata_run, size=10, color="555555")
            continue

        if line.startswith("## "):
            flush_paragraph()
            paragraph = document.add_paragraph(line[3:].strip(), style="Heading 1")
            paragraph.paragraph_format.left_indent = Inches(0)
            paragraph.paragraph_format.first_line_indent = Inches(0)
            paragraph.paragraph_format.keep_with_next = True
            continue
        if line.startswith("### "):
            flush_paragraph()
            paragraph = document.add_paragraph(line[4:].strip(), style="Heading 2")
            paragraph.paragraph_format.left_indent = Inches(0)
            paragraph.paragraph_format.first_line_indent = Inches(0)
            paragraph.paragraph_format.keep_with_next = True
            continue
        if line.startswith("#### "):
            flush_paragraph()
            paragraph = document.add_paragraph(line[5:].strip(), style="Heading 3")
            paragraph.paragraph_format.left_indent = Inches(0)
            paragraph.paragraph_format.first_line_indent = Inches(0)
            paragraph.paragraph_format.keep_with_next = True
            continue
        if line.startswith("- "):
            flush_paragraph()
            add_text(document, line[2:].strip(), number_id=bullet_number_id)
            continue
        if re.match(r"^\d+\. ", line):
            flush_paragraph()
            add_text(
                document,
                re.sub(r"^\d+\. ", "", line),
                number_id=ordered_number_id,
            )
            continue

        paragraph_buffer.append(line)

    flush_paragraph()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
