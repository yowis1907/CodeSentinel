"""Read Python dependency manifests to tell direct from transitive and pinned from unpinned.

Files are parsed as data (TOML / text). Nothing is installed or executed:
``setup.py`` is deliberately not evaluated (ADR-0005).
"""

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

MAX_MANIFEST_BYTES = 2 * 1024 * 1024
LOCKFILES = frozenset({"poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock"})


@dataclass
class DeclaredRequirement:
    name: str  # canonical (PEP 503)
    pinned: bool  # exact "==" version without wildcard


@dataclass
class DirectoryManifests:
    """Direct dependencies declared in one directory (requirements/pyproject/Pipfile)."""

    declared: dict[str, DeclaredRequirement] = field(default_factory=dict)
    has_manifest: bool = False


def _parse_requirement(line: str) -> DeclaredRequirement | None:
    text = line.split("#", 1)[0].strip()
    if not text or text.startswith(("-", "git+", "http:", "https:", "file:", ".")):
        return None  # options, includes, URLs and local paths are not resolved
    try:
        req = Requirement(text)
    except InvalidRequirement:
        return None
    specs = list(req.specifier)
    pinned = len(specs) == 1 and specs[0].operator in ("==", "===") and "*" not in specs[0].version
    return DeclaredRequirement(canonicalize_name(req.name), pinned)


def _add(target: DirectoryManifests, reqs: Iterable[DeclaredRequirement | None]) -> None:
    target.has_manifest = True
    for req in reqs:
        if req is not None:
            # Pinned wins when a package is declared in several files.
            existing = target.declared.get(req.name)
            if existing is None or (req.pinned and not existing.pinned):
                target.declared[req.name] = req


def _read_text(path: Path) -> str | None:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_MANIFEST_BYTES:
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def _poetry_entry(name: str, spec: object) -> DeclaredRequirement | None:
    if canonicalize_name(name) == "python":
        return None
    version = (
        spec if isinstance(spec, str) else spec.get("version") if isinstance(spec, dict) else None
    )
    pinned = isinstance(version, str) and version[:1].isdigit() and "*" not in version
    return DeclaredRequirement(canonicalize_name(name), pinned)


def _from_pyproject(text: str) -> list[DeclaredRequirement | None]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    out: list[DeclaredRequirement | None] = []
    project = data.get("project") or {}
    for line in project.get("dependencies") or []:
        out.append(_parse_requirement(str(line)))
    for group in (project.get("optional-dependencies") or {}).values():
        out.extend(_parse_requirement(str(line)) for line in group or [])
    for group in (data.get("dependency-groups") or {}).values():
        out.extend(_parse_requirement(line) for line in group or [] if isinstance(line, str))
    poetry = (data.get("tool") or {}).get("poetry") or {}
    for name, spec in (poetry.get("dependencies") or {}).items():
        out.append(_poetry_entry(name, spec))
    for group in (poetry.get("group") or {}).values():
        for name, spec in ((group or {}).get("dependencies") or {}).items():
            out.append(_poetry_entry(name, spec))
    return out


def _from_pipfile(text: str) -> list[DeclaredRequirement | None]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    out: list[DeclaredRequirement | None] = []
    for section in ("packages", "dev-packages"):
        for name, spec in (data.get(section) or {}).items():
            version = spec if isinstance(spec, str) else (spec or {}).get("version", "*")
            pinned = isinstance(version, str) and version.startswith("==") and "*" not in version
            out.append(DeclaredRequirement(canonicalize_name(name), pinned))
    return out


def collect_manifests(root: Path) -> dict[str, DirectoryManifests]:
    """Map each repository directory (POSIX, "" for root) to its declared dependencies."""
    result: dict[str, DirectoryManifests] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        name = path.name
        if not (
            (name.startswith("requirements") and name.endswith(".txt"))
            or name in ("pyproject.toml", "Pipfile")
        ):
            continue
        text = _read_text(path)
        if text is None:
            continue
        rel_dir = PurePosixPath(path.parent.relative_to(root).as_posix()).as_posix()
        key = "" if rel_dir == "." else rel_dir
        target = result.setdefault(key, DirectoryManifests())
        if name == "pyproject.toml":
            _add(target, _from_pyproject(text))
        elif name == "Pipfile":
            _add(target, _from_pipfile(text))
        else:
            _add(target, (_parse_requirement(line) for line in text.splitlines()))
    return result


@dataclass(frozen=True)
class DependencyFacts:
    is_direct: bool | None  # None: no manifest to decide from
    is_pinned: bool


def classify(
    manifests: dict[str, DirectoryManifests], source_file: str, package: str
) -> DependencyFacts:
    """Direct/transitive and pinned/unpinned for a package found in ``source_file``."""
    path = PurePosixPath(source_file)
    directory = "" if str(path.parent) == "." else path.parent.as_posix()
    name = canonicalize_name(package)
    if path.name in LOCKFILES:
        info = manifests.get(directory)
        if info is None or not info.has_manifest:
            return DependencyFacts(is_direct=None, is_pinned=True)
        return DependencyFacts(is_direct=name in info.declared, is_pinned=True)
    # requirements*.txt, Pipfile, pyproject: everything listed is declared directly.
    declared = manifests.get(directory, DirectoryManifests()).declared.get(name)
    return DependencyFacts(is_direct=True, is_pinned=bool(declared and declared.pinned))
