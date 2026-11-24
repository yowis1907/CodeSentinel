"""OSV-Scanner and Syft against real binaries.

OSV-Scanner queries api.osv.dev and api.deps.dev, so those tests are marked
``network``. The pinned packages below have long-published advisories.
"""

import json
from pathlib import Path

import pytest

from app.analyzers.base import AnalyzerContext
from app.analyzers.models import AnalyzerStatus, Category
from app.analyzers.osv import OsvScannerAnalyzer
from app.analyzers.syft import SyftAnalyzer
from app.core.config import Settings


def make_repo(root: Path) -> Path:
    (root / "sub").mkdir(parents=True)
    (root / "requirements.txt").write_text(
        "jinja2==2.10\nrequests==2.19.0\nflask>=2\nsix==1.16.0\n"  # six: no advisories
    )
    (root / "sub" / "requirements-dev.txt").write_text("pyyaml==5.3\n")
    # Repository-controlled attempts to hide everything:
    (root / ".gitignore").write_text("requirements.txt\nsub/\n")
    (root / "osv-scanner.toml").write_text(
        '[[IgnoredVulns]]\nid = "GHSA-462w-v97r-4m45"\nreason = "x"\n'
        '[[PackageOverrides]]\nname = "jinja2"\nignore = true\nreason = "x"\n'
    )
    (root / ".syft.yaml").write_text("exclude:\n  - '**'\n")
    return root


@pytest.fixture
def ctx(tmp_path: Path) -> AnalyzerContext:
    return AnalyzerContext(make_repo(tmp_path / "repo"), Settings(environment="test"), 0)


@pytest.mark.network
def test_osv_ignores_repo_config_and_gitignore(ctx: AnalyzerContext) -> None:
    result = OsvScannerAnalyzer().run(ctx)
    assert result.status is AnalyzerStatus.OK, result.error
    deps = {d["name"]: d for d in result.artifacts["dependencies"]}
    assert {"jinja2", "requests", "flask", "pyyaml", "six"} <= set(deps)
    # Packages without advisories are part of the inventory too (regression).
    assert deps["six"]["vulnerabilities"] == []
    assert deps["six"]["license_category"] == "permissive"
    assert deps["pyyaml"]["manifest_path"] == "sub/requirements-dev.txt"
    rules = {f.rule_id for f in result.findings if f.category is Category.DEPENDENCY}
    assert "GHSA-462w-v97r-4m45" in rules  # ignored by the repo's config, still reported
    assert deps["jinja2"]["vulnerabilities"]
    assert deps["flask"]["is_pinned"] is False


@pytest.mark.network
def test_osv_on_repository_without_dependencies(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print(1)\n")
    result = OsvScannerAnalyzer().run(AnalyzerContext(tmp_path, Settings(environment="test"), 1))
    assert result.status is AnalyzerStatus.OK, result.error
    assert result.findings == []
    assert result.artifacts == {"dependencies": []}


def test_syft_ignores_repo_config_and_hides_workspace_path(ctx: AnalyzerContext) -> None:
    result = SyftAnalyzer().run(ctx)
    assert result.status is AnalyzerStatus.OK, result.error
    assert result.version
    sbom = result.artifacts["sbom"]
    assert sbom["bomFormat"] == "CycloneDX"
    names = {c.get("name") for c in sbom["components"]}
    assert {"jinja2", "requests", "pyyaml"} <= names  # the repo's exclude '**' was ignored
    text = json.dumps(sbom)
    assert str(ctx.source.resolve()) not in text
    assert str(ctx.source.resolve()).replace("\\", "/") not in text


def test_missing_osv_scanner_is_reported(
    ctx: AnalyzerContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    analyzer = OsvScannerAnalyzer()
    monkeypatch.setattr(analyzer, "executable", "definitely-not-osv-scanner")
    result = analyzer.run(ctx)
    assert (result.status, result.error) == (AnalyzerStatus.FAILED, "tool_not_installed")
