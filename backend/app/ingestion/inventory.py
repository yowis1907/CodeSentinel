"""Repository inventory: languages, notable configuration files, coverage inputs.

Reads only. Never imports, builds or runs repository content.
"""

import os
from collections import Counter
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath

BINARY_SNIFF_BYTES = 8192

LANGUAGE_BY_EXTENSION = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".hpp": "C++",
    ".rs": "Rust",
    ".swift": "Swift",
    ".sh": "Shell",
    ".bash": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".json": "JSON",
    ".toml": "TOML",
    ".md": "Markdown",
}
LANGUAGE_BY_NAME = {"Dockerfile": "Dockerfile", "Makefile": "Makefile"}

# Languages the MVP analyzers support (ADR-0006).
ANALYZED_LANGUAGES = frozenset({"Python"})

# (glob on the repository-relative POSIX path, kind)
CONFIG_PATTERNS: tuple[tuple[str, str], ...] = (
    ("pyproject.toml", "python-project"),
    ("setup.py", "python-project"),
    ("setup.cfg", "python-project"),
    ("requirements*.txt", "python-requirements"),
    ("*/requirements*.txt", "python-requirements"),
    ("Pipfile", "python-requirements"),
    ("Pipfile.lock", "python-lockfile"),
    ("poetry.lock", "python-lockfile"),
    ("uv.lock", "python-lockfile"),
    ("package.json", "node-project"),
    ("package-lock.json", "node-lockfile"),
    ("yarn.lock", "node-lockfile"),
    ("pnpm-lock.yaml", "node-lockfile"),
    ("Dockerfile", "container"),
    ("*/Dockerfile", "container"),
    ("docker-compose.yml", "container"),
    ("compose.yaml", "container"),
    (".github/workflows/*.yml", "ci-workflow"),
    (".github/workflows/*.yaml", "ci-workflow"),
    (".env", "environment-file"),
    (".env.*", "environment-file"),
    ("*/.env", "environment-file"),
)

PROJECT_TYPE_BY_KIND = {
    "python-project": "python",
    "python-requirements": "python",
    "python-lockfile": "python",
    "node-project": "node",
    "node-lockfile": "node",
    "container": "docker",
    "ci-workflow": "github-actions",
}


@dataclass
class Inventory:
    total_files: int = 0
    total_bytes: int = 0
    analyzable_files: int = 0
    languages: Counter[str] = field(default_factory=Counter)
    config_files: list[dict[str, str]] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)

    @property
    def project_types(self) -> list[str]:
        kinds = {c["kind"] for c in self.config_files}
        types = {PROJECT_TYPE_BY_KIND[k] for k in kinds if k in PROJECT_TYPE_BY_KIND}
        if self.languages.get("Python"):
            types.add("python")
        return sorted(types)

    def as_dict(self) -> dict[str, object]:
        return {
            "total_files": self.total_files,
            "total_bytes": self.total_bytes,
            "analyzable_files": self.analyzable_files,
            "languages": dict(self.languages.most_common()),
            "project_types": self.project_types,
            "config_files": self.config_files[:200],
            "skipped": dict(self.skipped),
        }


def _is_binary(path: Path) -> bool:
    with path.open("rb") as fh:
        return b"\x00" in fh.read(BINARY_SNIFF_BYTES)


def _config_kind(relative: PurePosixPath) -> str | None:
    text = relative.as_posix()
    for pattern, kind in CONFIG_PATTERNS:
        if fnmatch(text, pattern):
            return kind
    return None


def build_inventory(root: Path, *, max_file_bytes: int) -> Inventory:
    inv = Inventory()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if path.is_symlink() or not path.is_file():
                inv.skipped["not_regular_file"] += 1
                continue
            relative = PurePosixPath(path.relative_to(root).as_posix())
            size = path.stat().st_size
            inv.total_files += 1
            inv.total_bytes += size

            kind = _config_kind(relative)
            if kind is not None:
                inv.config_files.append({"path": relative.as_posix(), "kind": kind})

            language = LANGUAGE_BY_NAME.get(filename) or LANGUAGE_BY_EXTENSION.get(
                path.suffix.lower()
            )
            if language is None:
                continue
            if size > max_file_bytes:
                inv.skipped["too_large"] += 1
                continue
            if _is_binary(path):
                inv.skipped["binary"] += 1
                continue
            inv.languages[language] += 1
            if language in ANALYZED_LANGUAGES:
                inv.analyzable_files += 1
    return inv
