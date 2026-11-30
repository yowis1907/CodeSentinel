"""One-shot analyzer entry point for per-job volume mounts."""

import sys
from uuid import UUID

from app.analyzers.isolated import analyze
from app.core.config import get_settings


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("expected a scan UUID")
    analyze(get_settings(), UUID(sys.argv[1]), job_mounts=True)


if __name__ == "__main__":
    main()
