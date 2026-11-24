"""Gitleaks adapter: hardcoded credentials (FR-AN-2, T-SEC-1).

Gitleaks runs with ``--redact=100``, so complete secret values never reach this
process, the database, logs or reports. Our own config and an empty ignore
file are passed explicitly so the scanned repository cannot suppress findings
through ``.gitleaks.toml`` or ``.gitleaksignore``.
"""

import tempfile
from pathlib import Path
from typing import Any

from app.analyzers.base import Analyzer, AnalyzerContext, AnalyzerOutputError, parse_json
from app.analyzers.models import Category, Confidence, NormalizedFinding, Severity, normalize_path
from app.analyzers.process import read_capped, run_tool
from app.analyzers.redaction import MASK

CONFIG_PATH = Path(__file__).parent / "config" / "gitleaks.toml"
MAX_REPORT_BYTES = 32 * 1024 * 1024

REMEDIATION = (
    "Treat the credential as compromised: revoke and rotate it, remove it from the "
    "code and from git history, and load it from a secret manager or environment "
    "variable instead."
)


class GitleaksAnalyzer(Analyzer):
    name = "gitleaks"
    executable = "gitleaks"

    def version(self, ctx: AnalyzerContext) -> str | None:
        try:
            out = run_tool([self.tool_path(ctx), "version"], cwd=ctx.source, timeout_s=30)
        except Exception:
            return None
        return out.stdout.strip().removeprefix("v")[:32] or None

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        source = ctx.source.resolve()
        with tempfile.TemporaryDirectory(prefix="cs-gitleaks-") as tmp:
            tmp_dir = Path(tmp)
            report = tmp_dir / "report.json"
            empty_ignore = tmp_dir / ".gitleaksignore"
            empty_ignore.write_text("")
            argv = [
                self.tool_path(ctx),
                "dir",
                str(source),
                "--config",
                str(CONFIG_PATH),
                "--gitleaks-ignore-path",
                str(empty_ignore),
                "--report-format",
                "json",
                "--report-path",
                str(report),
                "--redact=100",
                "--no-banner",
                "--no-color",
                "--log-level",
                "error",
                "--exit-code",
                "0",
                "--max-target-megabytes",
                str(max(1, ctx.settings.max_analyzed_file_bytes // (1024 * 1024))),
            ]
            # cwd is our temp dir, not the repository, so no repo files are picked up implicitly.
            result = run_tool(argv, cwd=tmp_dir, timeout_s=ctx.settings.analyzer_timeout_s)
            if result.returncode != 0:
                raise AnalyzerOutputError(f"gitleaks exited with {result.returncode}")
            data = parse_json(read_capped(report, MAX_REPORT_BYTES)) if report.exists() else []
        if not isinstance(data, list):
            raise AnalyzerOutputError("unexpected gitleaks output")

        findings: list[NormalizedFinding] = []
        dropped = 0
        for item in data:
            finding = self._convert(item, source)
            if finding is None:
                dropped += 1
            else:
                findings.append(finding)
        return findings, dropped

    @staticmethod
    def _convert(item: dict[str, Any], root: Path) -> NormalizedFinding | None:
        path = normalize_path(str(item.get("File", "")), str(root))
        if path is None:
            return None
        rule = str(item.get("RuleID", "generic"))
        # Defense in depth: even if --redact were ever lost, never keep a raw value.
        secret = str(item.get("Secret", ""))
        match = str(item.get("Match", ""))
        if secret and secret not in ("REDACTED", MASK):
            match = match.replace(secret, MASK)
        description = str(item.get("Description", "Possible hardcoded secret"))
        start, end = item.get("StartLine"), item.get("EndLine")
        return NormalizedFinding(
            category=Category.SECRET,
            tool="gitleaks",
            rule_id=rule,
            severity=Severity.HIGH,
            confidence=Confidence.MEDIUM,  # pattern + entropy based; may be a test value
            title=f"Possible secret: {description}",
            description=(
                f"A value matching the '{rule}' pattern was found. The value is redacted "
                "and was never stored."
            ),
            file_path=path,
            line_start=start if isinstance(start, int) else None,
            line_end=end if isinstance(end, int) else None,
            evidence=match.replace("REDACTED", MASK),
            cwe="CWE-798",
            remediation=REMEDIATION,
        )
