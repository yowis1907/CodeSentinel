"""Hardened subprocess runner (T-ING-5, T-ING-7)."""

import json
import sys
import time
from pathlib import Path

import pytest

from app.analyzers.process import (
    ToolOutputTooLargeError,
    ToolTimeoutError,
    run_tool,
)

PY = sys.executable


def test_application_secrets_are_not_inherited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CS_DATABASE_URL", "postgresql://user:pw@db/x")
    monkeypatch.setenv("CS_GITHUB_TOKEN", "ghp_fake")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake")
    result = run_tool(
        [PY, "-c", "import os, json; print(json.dumps(dict(os.environ)))"],
        cwd=tmp_path,
        timeout_s=30,
    )
    env = json.loads(result.stdout)
    assert not any(k.startswith("CS_") for k in env)
    assert "AWS_SECRET_ACCESS_KEY" not in env
    assert env["HOME"] != str(Path.home())


def test_arguments_are_not_interpreted_by_a_shell(tmp_path: Path) -> None:
    marker = tmp_path / "pwned"
    payload = f"x; echo hi > {marker}"
    result = run_tool(
        [PY, "-c", "import sys; print(sys.argv[1])", payload], cwd=tmp_path, timeout_s=30
    )
    assert result.stdout.strip() == payload
    assert not marker.exists()


def test_timeout_kills_the_tool(tmp_path: Path) -> None:
    start = time.monotonic()
    with pytest.raises(ToolTimeoutError):
        run_tool([PY, "-c", "import time; time.sleep(60)"], cwd=tmp_path, timeout_s=1)
    assert time.monotonic() - start < 15


def test_oversized_output_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ToolOutputTooLargeError):
        run_tool([PY, "-c", "print('x' * 5000)"], cwd=tmp_path, timeout_s=30, max_output_bytes=1000)


def test_stdin_is_closed(tmp_path: Path) -> None:
    result = run_tool(
        [PY, "-c", "import sys; print(repr(sys.stdin.read()))"], cwd=tmp_path, timeout_s=30
    )
    assert result.stdout.strip() == "''"
