from pathlib import Path

import pytest

from propertyops_mentor.ingestion.manual_manifest import (
    ManualValidationError,
    load_manual_manifest,
    resolve_manual_path,
    validate_manual_pdf,
    validate_downloaded_manual,
)


PROJECT_ROOT = Path(__file__).parents[1]
MANIFEST_PATH = PROJECT_ROOT / "datasets/manufacturer_manuals/manifest.json"


def test_manifest_registers_exact_approved_models() -> None:
    manifest = load_manual_manifest(MANIFEST_PATH)

    assert {model for manual in manifest.manuals for model in manual.models} == {
        "SHEM63W55N",
        "GDT650SYVFS",
    }
    assert all(
        manual.access_rule == "requires_authorized_asset_model"
        for manual in manifest.manuals
    )


def test_downloaded_official_manuals_match_manifest() -> None:
    manifest = load_manual_manifest(MANIFEST_PATH)

    for manual in manifest.manuals:
        path = resolve_manual_path(manual, PROJECT_ROOT)
        if not path.exists():
            pytest.skip("official manuals are downloaded separately from git")
        assert validate_downloaded_manual(manual, PROJECT_ROOT) == path


def test_manifest_path_cannot_escape_repository() -> None:
    manifest = load_manual_manifest(MANIFEST_PATH)
    malicious = manifest.manuals[0].model_copy(
        update={"local_path": "../outside/manual.pdf"}
    )

    with pytest.raises(ManualValidationError, match="inside the repository"):
        resolve_manual_path(malicious, PROJECT_ROOT)


def test_changed_manual_fails_checksum_validation(tmp_path: Path) -> None:
    manual = load_manual_manifest(MANIFEST_PATH).manuals[0].model_copy(
        update={"size_bytes": 12}
    )
    changed_pdf = tmp_path / "changed.pdf"
    changed_pdf.write_bytes(b"%PDF-changed")

    with pytest.raises(ManualValidationError, match="checksum mismatch"):
        validate_manual_pdf(manual, changed_pdf)
