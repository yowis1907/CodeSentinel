"""Analyzers against real Bandit, Ruff and Gitleaks binaries.

Gitleaks must be on PATH or in CS_SCANNER_BIN_DIR (CI and the worker image
install it; see docs/TESTING_STRATEGY.md).
"""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from app.analyzers.bandit import BanditAnalyzer
from app.analyzers.base import AnalyzerContext
from app.analyzers.gitleaks import GitleaksAnalyzer
from app.analyzers.models import AnalyzerResult, AnalyzerStatus, Category
from app.analyzers.ruff import RuffAnalyzer
from app.core.config import Settings
from tests.analyzers.fixtures import FAKE_GITHUB_TOKEN, write_vulnerable_repo


@pytest.fixture
def ctx(tmp_path: Path) -> AnalyzerContext:
    return AnalyzerContext(
        source=write_vulnerable_repo(tmp_path / "repo"),
        settings=Settings(environment="test"),
        analyzable_python_files=2,
    )


def rules(result: AnalyzerResult) -> set[str]:
    return {f.rule_id for f in result.findings}


def dump(result: AnalyzerResult) -> str:
    return json.dumps([asdict(f) for f in result.findings], default=str)


def test_bandit_finds_issues_despite_nosec_and_repo_config(ctx: AnalyzerContext) -> None:
    result = BanditAnalyzer().run(ctx)
    assert result.status is AnalyzerStatus.OK, result.error
    assert result.version
    assert {"B602", "B324", "B301"} <= rules(result)
    shell = next(f for f in result.findings if f.rule_id == "B602")
    assert shell.category is Category.SECURITY
    assert shell.file_path == "app/core.py"
    assert shell.line_start == 7
    assert shell.cwe == "CWE-78"
    assert shell.evidence.strip().startswith("subprocess.call(cmd, shell=True)")


def test_ruff_ignores_repo_config_and_noqa(ctx: AnalyzerContext) -> None:
    result = RuffAnalyzer().run(ctx)
    assert result.status is AnalyzerStatus.OK, result.error
    assert {"B006", "F821"} <= rules(result)
    assert all(f.category is Category.QUALITY for f in result.findings)
    undefined = next(f for f in result.findings if f.rule_id == "F821")
    assert undefined.file_path == "app/core.py"
    assert "missing_name" in undefined.evidence


def test_gitleaks_finds_secret_despite_repo_allowlist_and_ignore_file(
    ctx: AnalyzerContext,
) -> None:
    result = GitleaksAnalyzer().run(ctx)
    assert result.status is AnalyzerStatus.OK, result.error
    assert result.version
    secrets = [f for f in result.findings if f.file_path == "app/settings.py"]
    assert secrets, rules(result)
    assert all(f.category is Category.SECRET and f.cwe == "CWE-798" for f in secrets)


def test_no_analyzer_output_contains_the_raw_secret(ctx: AnalyzerContext) -> None:
    for analyzer in (BanditAnalyzer(), GitleaksAnalyzer(), RuffAnalyzer()):
        assert FAKE_GITHUB_TOKEN not in dump(analyzer.run(ctx)), analyzer.name


def test_python_analyzers_skip_repositories_without_python(tmp_path: Path) -> None:
    empty = AnalyzerContext(tmp_path, Settings(environment="test"), analyzable_python_files=0)
    for analyzer in (BanditAnalyzer(), RuffAnalyzer()):
        result = analyzer.run(empty)
        assert (result.status, result.error) == (AnalyzerStatus.SKIPPED, "no_python_files")


def test_missing_tool_is_reported_not_raised(
    ctx: AnalyzerContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    analyzer = GitleaksAnalyzer()
    monkeypatch.setattr(analyzer, "executable", "definitely-not-installed-tool")
    result = analyzer.run(ctx)
    assert (result.status, result.error) == (AnalyzerStatus.FAILED, "tool_not_installed")


def test_tool_timeout_is_reported(ctx: AnalyzerContext) -> None:
    fast = AnalyzerContext(
        ctx.source,
        ctx.settings.model_copy(update={"analyzer_timeout_s": 0.001}),
        ctx.analyzable_python_files,
    )
    result = BanditAnalyzer().run(fast)
    assert result.status is AnalyzerStatus.TIMEOUT


def test_findings_are_capped_per_analyzer(ctx: AnalyzerContext) -> None:
    capped = AnalyzerContext(
        ctx.source,
        ctx.settings.model_copy(update={"max_findings_per_analyzer": 1}),
        ctx.analyzable_python_files,
    )
    result = BanditAnalyzer().run(capped)
    assert len(result.findings) == 1
    assert result.dropped >= 1
    assert result.error == "truncated to 1 findings"
