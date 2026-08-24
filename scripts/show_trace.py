"""Display one request trace grouped by application layer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from propertyops_mentor.config import ObservabilitySettings  # noqa: E402
from propertyops_mentor.trace_viewer import format_trace, read_trace  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Show one PropertyOps request trace.")
    parser.add_argument("correlation_id")
    args = parser.parse_args()
    environment = {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }
    settings = ObservabilitySettings.from_environment(environment)
    path = REPOSITORY_ROOT / settings.trace_file
    events = read_trace(path, args.correlation_id)
    print(format_trace(args.correlation_id, events))
    return 0 if events else 1


if __name__ == "__main__":
    raise SystemExit(main())
