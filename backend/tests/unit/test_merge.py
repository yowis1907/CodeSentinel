"""Duplicate merging happens before the per-analyzer cap (found in a real scan)."""

from pathlib import Path

from app.analyzers.base import Analyzer, AnalyzerContext, merge_duplicates
from app.analyzers.models import Category, Confidence, NormalizedFinding, Severity
from app.core.config import Settings


def nf(line: int, evidence: str) -> NormalizedFinding:
    return NormalizedFinding(
        category=Category.QUALITY,
        tool="ruff",
        rule_id="B033",
        severity=Severity.LOW,
        confidence=Confidence.HIGH,
        title="t",
        description="d",
        file_path="long_set.py",
        line_start=line,
        evidence=evidence,
    )


def test_merge_counts_occurrences() -> None:
    merged = merge_duplicates([nf(i, "'a',") for i in range(1, 6)] + [nf(9, "'b',")])
    assert len(merged) == 2
    assert merged[0].details["occurrences"] == 5
    assert "occurrences" not in merged[1].details


def test_merge_adds_existing_counts() -> None:
    a, b = nf(1, "x"), nf(2, "x")
    a.details["occurrences"], b.details["occurrences"] = 3, 4
    assert merge_duplicates([a, b])[0].details["occurrences"] == 7


class Noisy(Analyzer):
    name = executable = "noisy"

    def version(self, ctx: AnalyzerContext) -> str | None:
        return "1"

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        repeated = [nf(i, "'a',") for i in range(1000)]  # one distinct issue
        distinct = [nf(i, f"x{i}") for i in range(3)]
        return repeated + distinct, 0


def test_cap_applies_after_merging(tmp_path: Path) -> None:
    settings = Settings(environment="test", max_findings_per_analyzer=10)
    result = Noisy().run(AnalyzerContext(tmp_path, settings, 1))
    assert len(result.findings) == 4
    assert result.dropped == 0
    assert result.error is None
