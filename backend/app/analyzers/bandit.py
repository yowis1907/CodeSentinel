"""Bandit adapter: Python security patterns (FR-AN-1)."""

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

_LEVEL = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"}
CONFIG_DIR = Path(__file__).parent / "config"


class BanditAnalyzer(Analyzer):
    name = "bandit"
    executable = "bandit"

    def should_skip(self, ctx: AnalyzerContext) -> str | None:
        return None if ctx.analyzable_python_files else "no_python_files"

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        argv = [
            self.tool_path(ctx),
            "-r",
            ".",
            "-f",
            "json",
            "-q",
            # Repository authors must not be able to silence findings (T-ING-*):
            # ignore "# nosec" and use our config files instead of the repo's
            # .bandit / pyproject.toml, which Bandit would otherwise read.
            "--ignore-nosec",
            "-c",
            str(CONFIG_DIR / "bandit.yaml"),
            "--ini",
            str(CONFIG_DIR / "bandit.ini"),
        ]
        result = run_tool(argv, cwd=ctx.source, timeout_s=ctx.settings.analyzer_timeout_s)
        if result.returncode not in (0, 1):
            raise AnalyzerOutputError(f"bandit exited with {result.returncode}")
        data = parse_json(result.stdout)
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            raise AnalyzerOutputError("unexpected bandit output")

        findings: list[NormalizedFinding] = []
        dropped = 0
        for item in data["results"]:
            finding = self._convert(item, ctx.source)
            if finding is None:
                dropped += 1
            else:
                findings.append(finding)
        return findings, dropped

    @staticmethod
    def _convert(item: dict[str, Any], root: Path) -> NormalizedFinding | None:
        path = normalize_path(str(item.get("filename", "")))
        if path is None:
            return None
        line_range = item.get("line_range") or []
        start = item.get("line_number")
        end = (
            max(line_range) if line_range and all(isinstance(x, int) for x in line_range) else start
        )
        start = start if isinstance(start, int) else None
        end = end if isinstance(end, int) else start
        cwe = item.get("issue_cwe") or {}
        test_id = str(item.get("test_id", "unknown"))
        more_info = str(item.get("more_info", ""))
        return NormalizedFinding(
            category=Category.SECURITY,
            tool="bandit",
            rule_id=test_id,
            severity=Severity(_LEVEL.get(str(item.get("issue_severity", "")).upper(), "low")),
            confidence=Confidence(_LEVEL.get(str(item.get("issue_confidence", "")).upper(), "low")),
            title=f"{test_id}: {item.get('test_name', 'issue')}",
            description=str(item.get("issue_text", "")),
            file_path=path,
            line_start=start,
            line_end=end,
            # Bandit's own "code" field adds numbered context lines, which would make
            # fingerprints change when unrelated neighbouring lines change.
            evidence=read_snippet(root, path, start, end),
            cwe=f"CWE-{cwe['id']}" if isinstance(cwe, dict) and cwe.get("id") else None,
            remediation=(
                "Review the flagged code and apply the safer pattern described in the "
                "rule documentation."
            ),
            details={"more_info": more_info} if more_info.startswith("https://") else {},
        )
