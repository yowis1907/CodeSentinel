from pathlib import Path

from app.ingestion.inventory import build_inventory


def make(root: Path, files: dict[str, bytes]) -> None:
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def test_inventory_counts_languages_configs_and_skips(tmp_path: Path) -> None:
    make(
        tmp_path,
        {
            "app/main.py": b"print(1)\n",
            "app/util.py": b"x = 1\n",
            "web/index.ts": b"export {}\n",
            "pyproject.toml": b"[project]\n",
            "requirements-dev.txt": b"pytest\n",
            "poetry.lock": b"",
            ".github/workflows/ci.yml": b"on: push\n",
            ".env": b"SECRET=x\n",
            "Dockerfile": b"FROM scratch\n",
            "big.py": b"#" * 2048,
            "image.py": b"\x00\x01binary",
            "notes.unknownext": b"?",
        },
    )
    inv = build_inventory(tmp_path, max_file_bytes=1024)
    data = inv.as_dict()

    assert data["total_files"] == 12
    assert data["languages"] == {
        "Python": 2,
        "TypeScript": 1,
        "TOML": 1,
        "YAML": 1,
        "Dockerfile": 1,
    }
    assert data["analyzable_files"] == 2
    assert data["skipped"] == {"too_large": 1, "binary": 1}
    kinds = {c["path"]: c["kind"] for c in inv.config_files}
    assert kinds == {
        "pyproject.toml": "python-project",
        "requirements-dev.txt": "python-requirements",
        "poetry.lock": "python-lockfile",
        ".github/workflows/ci.yml": "ci-workflow",
        ".env": "environment-file",
        "Dockerfile": "container",
    }
    assert data["project_types"] == ["docker", "github-actions", "python"]


def test_empty_repository(tmp_path: Path) -> None:
    data = build_inventory(tmp_path, max_file_bytes=1024).as_dict()
    assert data["total_files"] == 0
    assert data["analyzable_files"] == 0
    assert data["project_types"] == []
