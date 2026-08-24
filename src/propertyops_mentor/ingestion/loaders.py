"""LangChain loaders wrapped by trusted metadata normalization."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from langchain_community.document_loaders import (
    CSVLoader,
    JSONLoader,
    PyPDFLoader,
    TextLoader,
)
from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import Document

from propertyops_mentor.ingestion.metadata import IngestionContext


class IngestionError(RuntimeError):
    """Base error for controlled ingestion failures."""


class UnsupportedSourceFormat(IngestionError):
    """Raised when no approved loader is registered for a file extension."""


class DocumentLoadError(IngestionError):
    """Raised when an approved loader cannot produce usable content."""


class DocumentOwnershipMismatch(IngestionError):
    """Raised when explicit document ownership conflicts with trusted context."""


LoaderFactory = Callable[[Path], BaseLoader]


def _pdf_loader(path: Path) -> BaseLoader:
    return PyPDFLoader(str(path))


def _csv_loader(path: Path) -> BaseLoader:
    return CSVLoader(file_path=str(path), encoding="utf-8")


def _json_loader(path: Path) -> BaseLoader:
    return JSONLoader(
        file_path=str(path),
        jq_schema=".[]",
        text_content=False,
    )


def _markdown_loader(path: Path) -> BaseLoader:
    return TextLoader(str(path), encoding="utf-8")


LOADER_REGISTRY: dict[str, LoaderFactory] = {
    ".pdf": _pdf_loader,
    ".csv": _csv_loader,
    ".json": _json_loader,
    ".md": _markdown_loader,
    ".markdown": _markdown_loader,
}


def _scope_readable_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(Path.cwd().resolve()))
    except ValueError:
        return path.name


def _extract_value(page_content: str, key: str) -> str | None:
    flexible_key = r"[_ -]?".join(re.escape(part) for part in key.split("_"))
    patterns = (
        rf"(?im)^\s*{flexible_key}\s*:\s*([^\n]+?)\s*$",
        rf'(?i)"{re.escape(key)}"\s*:\s*"([^"]+)"',
    )
    for pattern in patterns:
        match = re.search(pattern, page_content)
        if match:
            return match.group(1).strip()
    return None


def _normalized_identifier(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _validate_explicit_ownership(
    document: Document, context: IngestionContext
) -> None:
    declared_organization = _extract_value(
        document.page_content, "organization_id"
    ) or _extract_value(document.page_content, "organization")
    declared_property = _extract_value(
        document.page_content, "property_id"
    ) or _extract_value(document.page_content, "property")

    conflicts = (
        ("organization", declared_organization, context.organization_id),
        ("property", declared_property, context.property_id),
    )
    for label, declared, trusted in conflicts:
        if declared and _normalized_identifier(declared) != _normalized_identifier(
            trusted
        ):
            raise DocumentOwnershipMismatch(
                f"Document {label} conflicts with trusted ingestion context"
            )


def _content_record_id(page_content: str, field_name: str) -> str | None:
    value = _extract_value(page_content, field_name)
    if value:
        return value
    try:
        parsed = json.loads(page_content)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict) and parsed.get(field_name):
        return str(parsed[field_name])
    return None


def _source_location(
    extension: str, raw_document: Document, position: int
) -> str:
    raw_metadata = raw_document.metadata
    if extension == ".pdf":
        page_number = int(raw_metadata.get("page", position)) + 1
        return f"page {page_number}"
    if extension == ".csv":
        row_number = int(raw_metadata.get("row", position)) + 2
        record_id = _content_record_id(raw_document.page_content, "work_order_id")
        suffix = f"; work_order_id={record_id}" if record_id else ""
        return f"row {row_number}{suffix}"
    if extension == ".json":
        record_id = _content_record_id(raw_document.page_content, "asset_id")
        if record_id:
            return f"asset_id={record_id}"
        sequence = int(raw_metadata.get("seq_num", position + 1))
        return f"record {sequence}"

    heading = re.search(r"(?m)^#{1,6}\s+(.+?)\s*$", raw_document.page_content)
    return f"heading={heading.group(1).strip()}" if heading else "document"


def load_source(path: str | Path, context: IngestionContext) -> list[Document]:
    """Load one approved source and replace loader metadata with trusted metadata."""

    source_path = Path(path)
    extension = source_path.suffix.lower()
    loader_factory = LOADER_REGISTRY.get(extension)
    if loader_factory is None:
        supported = ", ".join(sorted(LOADER_REGISTRY))
        raise UnsupportedSourceFormat(
            f"Unsupported source format '{extension or '<none>'}'. "
            f"Supported formats: {supported}"
        )
    if not source_path.is_file():
        raise DocumentLoadError(f"Source file was not found: {source_path.name}")

    try:
        loaded_documents = loader_factory(source_path).load()
    except Exception as exc:
        raise DocumentLoadError(
            f"Could not load approved {extension} source: {source_path.name}"
        ) from exc

    if not loaded_documents:
        raise DocumentLoadError(f"Loader returned no documents: {source_path.name}")

    normalized_documents: list[Document] = []
    safe_path = _scope_readable_path(source_path)
    for position, raw_document in enumerate(loaded_documents):
        page_content = raw_document.page_content.strip()
        if not page_content:
            # Real manuals commonly contain intentional blank pages. They have no
            # retrievable value, but must not invalidate the usable pages.
            continue
        _validate_explicit_ownership(raw_document, context)
        normalized_documents.append(
            Document(
                page_content=page_content,
                metadata=context.normalized_metadata(
                    source_path=safe_path,
                    source_format=extension.removeprefix("."),
                    source_location=_source_location(
                        extension, raw_document, position
                    ),
                ),
            )
        )

    if not normalized_documents:
        raise DocumentLoadError(
            f"Loader returned no usable content: {source_path.name}"
        )
    return normalized_documents
