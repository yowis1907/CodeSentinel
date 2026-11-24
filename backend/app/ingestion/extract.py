"""Safe extraction of GitHub tarballs (T-ING-2, T-ING-3, T-ING-4).

Only regular files and directories are extracted. Links and special files are
skipped and counted. Python's ``data`` filter additionally rejects absolute
paths and paths that would leave the destination directory. File-count and
total-size caps are enforced from tar headers *before* any data is written.
"""

import tarfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from app.ingestion.errors import ArchiveRejectedError

# Directories that are dependencies, build output or VCS data, not project code.
EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "bower_components",
        ".venv",
        "venv",
        "site-packages",
        "__pycache__",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
        ".next",
        "target",
        "vendor",
    }
)

# Bounds header processing even if every member is skipped.
MAX_MEMBERS_FACTOR = 3


@dataclass
class ExtractionResult:
    files: int = 0
    bytes: int = 0
    skipped: Counter[str] = field(default_factory=Counter)

    def as_dict(self) -> dict[str, object]:
        return {"files": self.files, "bytes": self.bytes, "skipped": dict(self.skipped)}


def _strip_top_level(name: str) -> PurePosixPath | None:
    """GitHub wraps content in ``<owner>-<repo>-<sha>/``; drop that component."""
    parts = PurePosixPath(name).parts
    if len(parts) <= 1:
        return None
    return PurePosixPath(*parts[1:])


def _classify(member: tarfile.TarInfo) -> tuple[PurePosixPath | None, str | None]:
    """Return (relative path, skip reason). Links and special files are never extracted."""
    if member.issym() or member.islnk():
        return None, "link"
    if not (member.isfile() or member.isdir()):
        return None, "special_file"
    relative = _strip_top_level(member.name)
    if relative is not None and any(part in EXCLUDED_DIRS for part in relative.parts):
        return None, "excluded_directory"
    return relative, None


def extract_tarball(
    archive: Path, dest: Path, *, max_files: int, max_total_bytes: int
) -> ExtractionResult:
    dest.mkdir(parents=True, exist_ok=True)
    result = ExtractionResult()
    members_seen = 0

    try:
        with tarfile.open(archive, mode="r:gz") as tar:
            for member in tar:
                members_seen += 1
                if members_seen > max_files * MAX_MEMBERS_FACTOR:
                    raise ArchiveRejectedError("Too many archive entries", code="too_many_files")

                relative, skip_reason = _classify(member)
                if skip_reason is not None:
                    result.skipped[skip_reason] += 1
                    continue
                if relative is None:
                    continue

                if member.isfile():
                    result.files += 1
                    result.bytes += member.size
                    if result.files > max_files:
                        raise ArchiveRejectedError("Too many files", code="too_many_files")
                    if result.bytes > max_total_bytes:
                        raise ArchiveRejectedError("Extracted size too large", code="too_large")

                safe_member = member.replace(name=str(relative), deep=False)
                tar.extract(safe_member, dest, filter="data")
    except tarfile.FilterError as exc:
        raise ArchiveRejectedError("Unsafe path in archive", code="unsafe_archive_path") from exc
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise ArchiveRejectedError("Corrupt or unreadable archive", code="corrupt_archive") from exc
    return result
