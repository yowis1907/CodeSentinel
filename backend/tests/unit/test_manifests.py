from pathlib import Path

from app.analyzers.manifests import classify, collect_manifests


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def test_requirements_pinned_and_unpinned(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "requirements.txt": (
                "Jinja2==2.10  # comment\nflask>=2\nrequests==2.*\n-r other.txt\n"
                "git+https://example.com/x.git\n--index-url https://x\n./local\n"
            )
        },
    )
    m = collect_manifests(tmp_path)
    declared = m[""].declared
    assert set(declared) == {"jinja2", "flask", "requests"}
    assert declared["jinja2"].pinned is True
    assert declared["flask"].pinned is False
    assert declared["requests"].pinned is False  # wildcard


def test_pyproject_pep621_dependency_groups_and_poetry(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "svc/pyproject.toml": (
                "[project]\ndependencies = ['httpx>=0.28', 'attrs==23.1.0']\n"
                "[project.optional-dependencies]\nx = ['rich']\n"
                "[dependency-groups]\ndev = ['pytest', {include-group = 'lint'}]\n"
                "[tool.poetry.dependencies]\npython = '^3.12'\nDjango = '4.2.1'\n"
                "[tool.poetry.group.test.dependencies]\nhypothesis = {version = '^6'}\n"
            )
        },
    )
    declared = collect_manifests(tmp_path)["svc"].declared
    assert set(declared) == {"httpx", "attrs", "rich", "pytest", "django", "hypothesis"}
    assert declared["attrs"].pinned and declared["django"].pinned
    assert not declared["httpx"].pinned and not declared["hypothesis"].pinned


def test_pipfile(tmp_path: Path) -> None:
    write(tmp_path, {"Pipfile": "[packages]\nrequests = '==2.31.0'\nflask = '*'\n"})
    declared = collect_manifests(tmp_path)[""].declared
    assert declared["requests"].pinned and not declared["flask"].pinned


def test_malformed_files_are_ignored(tmp_path: Path) -> None:
    write(tmp_path, {"pyproject.toml": "this is [not toml", "requirements.txt": "%%%\n"})
    assert collect_manifests(tmp_path)[""].declared == {}


def test_classify_lockfile_direct_transitive_and_unknown(tmp_path: Path) -> None:
    write(tmp_path, {"pyproject.toml": "[project]\ndependencies = ['flask']\n"})
    m = collect_manifests(tmp_path)
    assert classify(m, "poetry.lock", "Flask").is_direct is True
    assert classify(m, "poetry.lock", "werkzeug").is_direct is False
    assert classify(m, "poetry.lock", "werkzeug").is_pinned is True
    # A lockfile in a directory without any manifest: relationship unknown.
    assert classify(m, "other/uv.lock", "werkzeug").is_direct is None


def test_classify_requirements_entries(tmp_path: Path) -> None:
    write(tmp_path, {"requirements.txt": "jinja2==2.10\nflask>=2\n"})
    m = collect_manifests(tmp_path)
    assert classify(m, "requirements.txt", "jinja2").is_pinned is True
    assert classify(m, "requirements.txt", "flask").is_pinned is False
    assert classify(m, "requirements.txt", "flask").is_direct is True


def test_scope_from_requirements_file_names(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "requirements.txt": "flask==3.0.0\n",
            "requirements-dev.txt": "pytest==8.0.0\n",
            "requirements/test.txt": "hypothesis==6.0.0\n",
            "dev-requirements.txt": "ruff==0.5.0\n",
        },
    )
    m = collect_manifests(tmp_path)
    assert classify(m, "requirements.txt", "flask").scope == "runtime"
    assert classify(m, "requirements-dev.txt", "pytest").scope == "development"
    assert classify(m, "requirements/test.txt", "hypothesis").scope == "development"
    assert classify(m, "dev-requirements.txt", "ruff").scope == "development"


def test_scope_from_pyproject_groups(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "pyproject.toml": (
                "[project]\ndependencies = ['httpx']\n"
                "[project.optional-dependencies]\nfast = ['orjson']\n"
                "[dependency-groups]\ndev = ['pytest']\n"
            )
        },
    )
    m = collect_manifests(tmp_path)
    assert classify(m, "uv.lock", "httpx").scope == "runtime"
    assert classify(m, "uv.lock", "orjson").scope == "runtime"  # extras ship to users
    assert classify(m, "uv.lock", "pytest").scope == "development"
    # Transitive of a project with runtime deps: could be either.
    assert classify(m, "uv.lock", "anyio").scope == "unknown"


def test_transitives_of_a_project_without_runtime_deps_are_development(tmp_path: Path) -> None:
    # e.g. a library whose lockfile only holds test and lint tooling
    write(
        tmp_path,
        {"pyproject.toml": "[project]\ndependencies = []\n[dependency-groups]\ndev = ['pytest']\n"},
    )
    m = collect_manifests(tmp_path)
    facts = classify(m, "uv.lock", "pluggy")
    assert (facts.is_direct, facts.scope) == (False, "development")


def test_runtime_wins_when_declared_in_both(tmp_path: Path) -> None:
    write(tmp_path, {"requirements.txt": "attrs\n", "requirements-dev.txt": "attrs==23.1.0\n"})
    declared = collect_manifests(tmp_path)[""].declared["attrs"]
    assert declared.dev is False and declared.pinned is True
