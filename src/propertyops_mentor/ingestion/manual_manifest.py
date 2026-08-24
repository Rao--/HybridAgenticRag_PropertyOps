"""Controlled catalog and integrity checks for official manufacturer manuals."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pypdf import PdfReader


TRUSTED_DOWNLOAD_HOSTS = frozenset(
    {
        "images.salsify.com",
        "media3.bosch-home.com",
    }
)
TRUSTED_SUPPORT_HOSTS = frozenset(
    {
        "products.geappliances.com",
        "www.bosch-home.com",
    }
)


class ManualValidationError(RuntimeError):
    """Raised when a downloaded manual does not match its trusted manifest."""


class ManufacturerManual(BaseModel):
    """Identity, provenance, and access rule for one approved manual."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: str = Field(min_length=1)
    manufacturer: str = Field(min_length=1)
    models: tuple[str, ...] = Field(min_length=1)
    title: str = Field(min_length=1)
    document_number: str = Field(min_length=1)
    source_type: Literal["manufacturer_manual"]
    source_url: str
    support_url: str
    local_path: str = Field(min_length=1)
    sha256: str
    size_bytes: int = Field(gt=0)
    page_count: int = Field(gt=0)
    identity_markers: tuple[str, ...] = Field(min_length=1)
    access_rule: Literal["requires_authorized_asset_model"]

    @field_validator("source_url")
    @classmethod
    def require_trusted_source_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("manual URLs must use HTTPS")
        if parsed.hostname not in TRUSTED_DOWNLOAD_HOSTS:
            raise ValueError("manual download host is not trusted")
        return value

    @field_validator("support_url")
    @classmethod
    def require_trusted_support_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("manual URLs must use HTTPS")
        if parsed.hostname not in TRUSTED_SUPPORT_HOSTS:
            raise ValueError("manual support host is not trusted")
        return value

    @field_validator("sha256")
    @classmethod
    def require_sha256(cls, value: str) -> str:
        cleaned = value.lower()
        if len(cleaned) != 64 or any(
            character not in "0123456789abcdef" for character in cleaned
        ):
            raise ValueError("sha256 must contain exactly 64 hexadecimal characters")
        return cleaned

    @field_validator("models")
    @classmethod
    def normalize_models(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(value.strip().upper() for value in values if value.strip())
        if not normalized:
            raise ValueError("at least one model is required")
        return normalized


class ManualManifest(BaseModel):
    """Versioned list of approved manufacturer manuals."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1]
    manuals: tuple[ManufacturerManual, ...] = Field(min_length=1)


def load_manual_manifest(path: str | Path) -> ManualManifest:
    """Load and validate a controlled manual manifest."""

    manifest_path = Path(path)
    return ManualManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))


def resolve_manual_path(manual: ManufacturerManual, repository_root: Path) -> Path:
    """Resolve a manifest path while preventing traversal outside the repository."""

    root = repository_root.resolve()
    resolved = (root / manual.local_path).resolve()
    if root not in resolved.parents or resolved.suffix.lower() != ".pdf":
        raise ManualValidationError("manual path must be a PDF inside the repository")
    return resolved


def validate_manual_pdf(manual: ManufacturerManual, path: Path) -> None:
    """Fail loudly unless a PDF matches its expected identity and integrity."""

    if not path.is_file():
        raise ManualValidationError(f"manual file is missing: {path.name}")
    if path.stat().st_size != manual.size_bytes:
        raise ManualValidationError(f"manual size mismatch: {path.name}")

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != manual.sha256:
        raise ManualValidationError(f"manual checksum mismatch: {path.name}")

    try:
        reader = PdfReader(path)
        actual_page_count = len(reader.pages)
        identity_text = "\n".join(
            page.extract_text() or "" for page in reader.pages[:5]
        )
    except Exception as exc:
        raise ManualValidationError(f"manual is not a readable PDF: {path.name}") from exc

    if actual_page_count != manual.page_count:
        raise ManualValidationError(f"manual page-count mismatch: {path.name}")
    missing_markers = [
        marker for marker in manual.identity_markers if marker not in identity_text
    ]
    if missing_markers:
        raise ManualValidationError(
            f"manual identity markers are missing: {', '.join(missing_markers)}"
        )


def validate_downloaded_manual(
    manual: ManufacturerManual, repository_root: Path
) -> Path:
    """Validate the downloaded file selected by a manifest entry."""

    path = resolve_manual_path(manual, repository_root)
    validate_manual_pdf(manual, path)
    return path
