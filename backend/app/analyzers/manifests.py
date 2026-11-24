"""Read Python dependency manifests: direct vs. transitive, pinned vs. unpinned,
runtime vs. development scope.

Files are parsed as data (TOML / text). Nothing is installed or executed:
``setup.py`` is deliberately not evaluated (ADR-0005).
"""

import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

MAX_MANIFEST_BYTES = 2 * 1024 * 1024
LOCKFILES = frozenset({"poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock"})
# requirements-dev.txt, requirements/test.txt, dev-requirements.txt, ...
_DEV_REQUIREMENTS = re.compile(
    r"(^|[-_./])(dev|develop|test|tests|testing|lint|docs?|ci|typing)([-_./]|$)", re.I
)


class Scope(StrEnum):
    RUNTIME = "runtime"
    DEVELOPMENT = "development"
    UNKNOWN = "unknown"


@dataclass
class DeclaredRequirement:
    name: str  # canonical (PEP 503)
    pinned: bool  # exact "==" version without wildcard
    dev: bool = False  # declared only for development (tests, linting, docs)


@dataclass
class DirectoryManifests:
    """Direct dependencies declared in one directory (requirements/pyproject/Pipfile)."""

    declared: dict[str, DeclaredRequirement] = field(default_factory=dict)
    has_manifest: bool = False

    @property
    def has_runtime_dependencies(self) -> bool:
        return any(not r.dev for r in self.declared.values())


def _parse_requirement(line: str, *, dev: bool = False) -> DeclaredRequirement | None:
    text = line.split("#", 1)[0].strip()
    if not text or text.startswith(("-", "git+", "http:", "https:", "file:", ".")):
        return None  # options, includes, URLs and local paths are not resolved
    try:
        req = Requirement(text)
    except InvalidRequirement:
        return None
    specs = list(req.specifier)
    pinned = len(specs) == 1 and specs[0].operator in ("==", "===") and "*" not in specs[0].version
    return DeclaredRequirement(canonicalize_name(req.name), pinned, dev)


def _add(target: DirectoryManifests, reqs: Iterable[DeclaredRequirement | None]) -> None:
    target.has_manifest = True
    for req in reqs:
        if req is None:
            continue
        existing = target.declared.get(req.name)
        if existing is None:
            target.declared[req.name] = req
            continue
        # Pinned wins; runtime wins over development when declared in both.
        existing.pinned = existing.pinned or req.pinned
        existing.dev = existing.dev and req.dev


def _read_text(path: Path) -> str | None:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_MANIFEST_BYTES:
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def _poetry_entry(name: str, spec: object, *, dev: bool) -> DeclaredRequirement | None:
    if canonicalize_name(name) == "python":
        return None
    version = (
        spec if isinstance(spec, str) else spec.get("version") if isinstance(spec, dict) else None
    )
    pinned = isinstance(version, str) and version[:1].isdigit() and "*" not in version
    return DeclaredRequirement(canonicalize_name(name), pinned, dev)


def _from_pyproject(text: str) -> list[DeclaredRequirement | None]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    out: list[DeclaredRequirement | None] = []
    project = data.get("project") or {}
    for line in project.get("dependencies") or []:
        out.append(_parse_requirement(str(line)))
    # Optional extras are installable by users of the package: runtime.
    for group in (project.get("optional-dependencies") or {}).values():
        out.extend(_parse_requirement(str(line)) for line in group or [])
    # PEP 735 dependency groups are never installed with the package: development.
    for group in (data.get("dependency-groups") or {}).values():
        out.extend(
            _parse_requirement(line, dev=True) for line in group or [] if isinstance(line, str)
        )
    poetry = (data.get("tool") or {}).get("poetry") or {}
    for name, spec in (poetry.get("dependencies") or {}).items():
        out.append(_poetry_entry(name, spec, dev=False))
    for group_name, group in (poetry.get("group") or {}).items():
        for name, spec in ((group or {}).get("dependencies") or {}).items():
            out.append(_poetry_entry(name, spec, dev=group_name != "main"))
    for name, spec in (poetry.get("dev-dependencies") or {}).items():
        out.append(_poetry_entry(name, spec, dev=True))
    return out


def _from_pipfile(text: str) -> list[DeclaredRequirement | None]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    out: list[DeclaredRequirement | None] = []
    for section, dev in (("packages", False), ("dev-packages", True)):
        for name, spec in (data.get(section) or {}).items():
            version = spec if isinstance(spec, str) else (spec or {}).get("version", "*")
            pinned = isinstance(version, str) and version.startswith("==") and "*" not in version
            out.append(DeclaredRequirement(canonicalize_name(name), pinned, dev))
    return out


def is_dev_requirements_file(relative_path: str) -> bool:
    return bool(_DEV_REQUIREMENTS.search(relative_path.removesuffix(".txt")))


def collect_manifests(root: Path) -> dict[str, DirectoryManifests]:
    """Map each repository directory (POSIX, "" for root) to its declared dependencies."""
    result: dict[str, DirectoryManifests] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        name = path.name
        if not (
            (name.startswith("requirements") and name.endswith(".txt"))
            or (name.endswith("requirements.txt"))
            or name in ("pyproject.toml", "Pipfile")
        ):
            continue
        text = _read_text(path)
        if text is None:
            continue
        relative = path.relative_to(root).as_posix()
        rel_dir = PurePosixPath(relative).parent.as_posix()
        key = "" if rel_dir == "." else rel_dir
        target = result.setdefault(key, DirectoryManifests())
        if name == "pyproject.toml":
            _add(target, _from_pyproject(text))
        elif name == "Pipfile":
            _add(target, _from_pipfile(text))
        else:
            dev = is_dev_requirements_file(relative)
            _add(target, (_parse_requirement(line, dev=dev) for line in text.splitlines()))
    return result


@dataclass(frozen=True)
class DependencyFacts:
    is_direct: bool | None  # None: no manifest to decide from
    is_pinned: bool
    scope: Scope


def classify(
    manifests: dict[str, DirectoryManifests], source_file: str, package: str
) -> DependencyFacts:
    """Relationship, pin status and scope for a package found in ``source_file``."""
    path = PurePosixPath(source_file)
    directory = "" if str(path.parent) == "." else path.parent.as_posix()
    name = canonicalize_name(package)
    info = manifests.get(directory)

    if path.name in LOCKFILES:
        if info is None or not info.has_manifest:
            return DependencyFacts(is_direct=None, is_pinned=True, scope=Scope.UNKNOWN)
        declared = info.declared.get(name)
        if declared is not None:
            scope = Scope.DEVELOPMENT if declared.dev else Scope.RUNTIME
            return DependencyFacts(is_direct=True, is_pinned=True, scope=scope)
        # A transitive package of a project that declares no runtime dependencies
        # can only have been pulled in by development dependencies.
        scope = Scope.UNKNOWN if info.has_runtime_dependencies else Scope.DEVELOPMENT
        return DependencyFacts(is_direct=False, is_pinned=True, scope=scope)

    # requirements*.txt, Pipfile, pyproject: everything listed is declared directly.
    declared = (info or DirectoryManifests()).declared.get(name)
    if declared is not None:
        scope = Scope.DEVELOPMENT if declared.dev else Scope.RUNTIME
    elif path.name.endswith(".txt"):
        scope = Scope.DEVELOPMENT if is_dev_requirements_file(source_file) else Scope.RUNTIME
    else:
        scope = Scope.UNKNOWN
    return DependencyFacts(
        is_direct=True, is_pinned=bool(declared and declared.pinned), scope=scope
    )
