"""Download approved official manuals and verify them before publication."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Optional
from urllib.request import Request, urlopen


REPOSITORY_ROOT = Path(__file__).parents[1]
SOURCE_ROOT = REPOSITORY_ROOT / "src"
sys.path.insert(0, str(SOURCE_ROOT))

from propertyops_mentor.ingestion.manual_manifest import (  # noqa: E402
    load_manual_manifest,
    resolve_manual_path,
    validate_manual_pdf,
)


def download_manual(source_url: str, destination: Path) -> Path:
    """Download to a temporary file so a valid existing PDF remains untouched."""

    destination.parent.mkdir(parents=True, exist_ok=True)
    request = Request(source_url, headers={"User-Agent": "PropertyOpsMentor/1.0"})
    temporary_path: Optional[Path] = None
    with urlopen(request, timeout=60) as response:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, suffix=".download", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            while chunk := response.read(1024 * 1024):
                temporary_file.write(chunk)
    if temporary_path is None:
        raise RuntimeError("manual download did not create a temporary file")
    return temporary_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        type=Path,
        default=REPOSITORY_ROOT / "datasets/manufacturer_manuals/manifest.json",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    manifest = load_manual_manifest(args.manifest)
    for manual in manifest.manuals:
        destination = resolve_manual_path(manual, REPOSITORY_ROOT)
        if destination.exists() and not args.force:
            validate_manual_pdf(manual, destination)
            print(f"verified {manual.document_id}")
            continue

        temporary_path = download_manual(manual.source_url, destination)
        try:
            validate_manual_pdf(manual, temporary_path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
        temporary_path.replace(destination)
        print(f"downloaded and verified {manual.document_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
