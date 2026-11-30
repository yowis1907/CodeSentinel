"""Hardened subprocess execution for external analyzers (T-ING-5, T-ING-7).

- Argument lists only, never a shell.
- A minimal environment: application secrets (database URL, tokens) are never
  inherited by tools that parse attacker-controlled files.
- Per-tool timeout; the whole process tree is killed on timeout.
- Output is written to a temporary file and read with a size cap.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_BYTES = 64 * 1024 * 1024

# Variables a tool may need; everything else (CS_*, credentials) is dropped.
_ENV_ALLOWLIST = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG", "LC_ALL")


class ToolNotFoundError(Exception):
    pass


class ToolTimeoutError(Exception):
    pass


class ToolOutputTooLargeError(Exception):
    pass


@dataclass(frozen=True)
class ToolResult:
    returncode: int
    stdout: str
    stderr: str
    duration_ms: int


def resolve_tool(name: str, extra_dirs: tuple[Path, ...] = ()) -> str:
    """Find an executable: next to the running interpreter (venv), extra dirs, then PATH."""
    candidates = [Path(sys.executable).parent, *extra_dirs]
    for directory in candidates:
        found = shutil.which(name, path=str(directory))
        if found:
            return found
    found = shutil.which(name)
    if not found:
        raise ToolNotFoundError(name)
    return found


def minimal_env(home: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_ALLOWLIST}
    env.update({"HOME": str(home), "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    return env


def _kill_tree(proc: subprocess.Popen[bytes]) -> None:
    try:
        if sys.platform != "win32":
            os.killpg(proc.pid, signal.SIGKILL)  # whole process group
        else:
            proc.kill()
    except ProcessLookupError:
        pass


def read_capped(path: Path, limit: int) -> str:
    """Read a tool's output file, refusing anything above ``limit`` bytes."""
    if path.stat().st_size > limit:
        raise ToolOutputTooLargeError
    return path.read_text(encoding="utf-8", errors="replace")


def _read_head(path: Path, limit: int) -> str:
    with path.open("rb") as fh:
        return fh.read(limit).decode("utf-8", errors="replace")


def run_tool(
    argv: list[str],
    *,
    cwd: Path,
    timeout_s: float,
    max_output_bytes: int = MAX_OUTPUT_BYTES,
    osv_cache: Path | None = None,
) -> ToolResult:
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="cs-tool-") as tmp:
        tmp_dir = Path(tmp)
        out_path, err_path = tmp_dir / "stdout", tmp_dir / "stderr"
        env = minimal_env(tmp_dir)
        if osv_cache is not None:
            env["OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"] = str(osv_cache)
        with out_path.open("wb") as out, err_path.open("wb") as err:
            proc = subprocess.Popen(  # noqa: S603 - fixed tool path and argument list
                argv,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                env=env,
                shell=False,
                start_new_session=os.name == "posix",
            )
            try:
                proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired as exc:
                _kill_tree(proc)
                proc.wait()
                raise ToolTimeoutError(argv[0]) from exc
            except BaseException:
                # e.g. Celery's SoftTimeLimitExceeded: never leave the tool running.
                _kill_tree(proc)
                proc.wait()
                raise
        return ToolResult(
            returncode=proc.returncode,
            stdout=read_capped(out_path, max_output_bytes),
            stderr=_read_head(err_path, 16 * 1024),
            duration_ms=int((time.monotonic() - start) * 1000),
        )
