"""Ruff adapter: code quality and likely bugs (FR-AN-3)."""

from pathlib import Path
from typing import Any

from app.analyzers.base import (
    Analyzer,
    AnalyzerContext,
    AnalyzerOutputError,
    parse_json,
    read_snippet,
)
from app.analyzers.models import Category, Confidence, NormalizedFinding, Severity, normalize_path
from app.analyzers.process import run_tool

# Quality-focused rules. Security rules are Bandit's job (ADR-0006).
SELECTED_RULES = (
    "F",  # pyflakes: undefined names, unused imports, ...
    "E9",  # syntax and I/O errors
    "B",  # bugbear: likely bugs and design problems
    "C901",  # McCabe complexity (default threshold 10)
    "BLE",  # blind except
    "PLR0911",  # too many return statements
    "PLR0912",  # too many branches
    "PLR0913",  # too many arguments
    "PLR0915",  # too many statements
    "SIM",  # simplifiable code
)

_MEDIUM = ("F821", "F822", "F823", "F811", "B006", "B008", "B904", "BLE001")


def _severity(code: str) -> Severity:
    if code.startswith("E9"):
        return Severity.INFO  # file could not be parsed; reported as a coverage gap
    if code.startswith(_MEDIUM):
        return Severity.MEDIUM
    return Severity.LOW


class RuffAnalyzer(Analyzer):
    name = "ruff"
    executable = "ruff"

    def should_skip(self, ctx: AnalyzerContext) -> str | None:
        return None if ctx.analyzable_python_files else "no_python_files"

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        argv = [
            self.tool_path(ctx),
            "check",
            ".",
            # Ignore the repository's own ruff config and noqa comments: the
            # scanned project must not choose what we report.
            "--isolated",
            "--ignore-noqa",
            "--no-cache",
            "--exit-zero",
            "--output-format",
            "json",
            "--select",
            ",".join(SELECTED_RULES),
        ]
        result = run_tool(argv, cwd=ctx.source, timeout_s=ctx.settings.analyzer_timeout_s)
        if result.returncode != 0:
            raise AnalyzerOutputError(f"ruff exited with {result.returncode}")
        data = parse_json(result.stdout or "[]")
        if not isinstance(data, list):
            raise AnalyzerOutputError("unexpected ruff output")

        findings: list[NormalizedFinding] = []
        dropped = 0
        for item in data:
            finding = self._convert(item, ctx.source)
            if finding is None:
                dropped += 1
            else:
                findings.append(finding)
        return findings, dropped

    @staticmethod
    def _convert(item: dict[str, Any], root: Path) -> NormalizedFinding | None:
        path = normalize_path(str(item.get("filename", "")), str(root))
        if path is None:
            return None
        code = str(item.get("code") or "E999")
        start = (item.get("location") or {}).get("row")
        end = (item.get("end_location") or {}).get("row", start)
        start = start if isinstance(start, int) else None
        end = end if isinstance(end, int) else start
        url = str(item.get("url") or "")
        message = str(item.get("message", ""))
        return NormalizedFinding(
            category=Category.QUALITY,
            tool="ruff",
            rule_id=code,
            severity=_severity(code),
            confidence=Confidence.HIGH,  # deterministic static checks
            title=f"{code}: {message}",
            description=message,
            file_path=path,
            line_start=start,
            line_end=end,
            evidence=read_snippet(root, path, start, end),
            remediation="See the rule documentation for the recommended fix.",
            details={"rule_url": url} if url.startswith("https://") else {},
        )
