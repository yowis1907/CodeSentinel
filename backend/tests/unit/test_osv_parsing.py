"""OSV-Scanner output conversion, using a recorded-shape report (no network)."""

from pathlib import Path
from typing import Any

import pytest

from app.analyzers.models import Category, Confidence, Severity
from app.analyzers.osv import (
    OsvScannerAnalyzer,
    fixed_versions,
    next_safe_version,
    severity_from_score,
)


def vuln(vid: str, fixed: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "id": vid,
        "aliases": extra.pop("aliases", []),
        "affected": [
            {
                "package": {"name": "jinja2", "ecosystem": "PyPI"},
                "ranges": [
                    {"type": "GIT", "events": [{"introduced": "0"}, {"fixed": "abc123"}]},
                    {
                        "type": "ECOSYSTEM",
                        "events": [{"introduced": "0"}, *({"fixed": f} for f in fixed)],
                    },
                ],
            }
        ],
        **extra,
    }


def report(
    root: Path, *, version: str = "2.10", licenses: list[str] | None = None
) -> dict[str, Any]:
    return {
        "results": [
            {
                "source": {"path": str(root / "requirements.txt"), "type": "lockfile"},
                "packages": [
                    {
                        "package": {"name": "jinja2", "version": version, "ecosystem": "PyPI"},
                        "licenses": licenses if licenses is not None else ["BSD-3-Clause"],
                        "vulnerabilities": [
                            vuln("PYSEC-2019-217", ["2.10.1"], aliases=["CVE-2019-10906"]),
                            vuln(
                                "GHSA-462w-v97r-4m45",
                                ["2.10.1"],
                                summary="Sandbox escape",
                                database_specific={"cwe_ids": ["CWE-693"]},
                            ),
                            vuln("GHSA-cpwx-vrp4-4pq7", ["3.1.6"], summary="Another issue"),
                        ],
                        "groups": [
                            {
                                "ids": ["PYSEC-2019-217", "GHSA-462w-v97r-4m45"],
                                "max_severity": "8.6",
                            },
                            {"ids": ["GHSA-cpwx-vrp4-4pq7"], "max_severity": ""},
                        ],
                    }
                ],
            },
            {
                "source": {"path": "/etc/elsewhere/requirements.txt", "type": "lockfile"},
                "packages": [{"package": {"name": "x", "version": "1", "ecosystem": "PyPI"}}],
            },
        ]
    }


def convert(root: Path, data: dict[str, Any]) -> tuple[list[Any], int, dict[str, Any]]:
    analyzer = OsvScannerAnalyzer()
    analyzer.artifacts = {}
    findings, dropped = analyzer._convert(data, root)
    return findings, dropped, analyzer.artifacts


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ("9.8", Severity.CRITICAL),
        ("7.0", Severity.HIGH),
        ("5.3", Severity.MEDIUM),
        ("2.0", Severity.LOW),
        ("0", Severity.INFO),
        ("", None),
        ("n/a", None),
        (None, None),
    ],
)
def test_severity_from_cvss_score(score: str | None, expected: Severity | None) -> None:
    assert severity_from_score(score) is expected


def test_next_safe_version() -> None:
    records = [vuln("A", ["2.10.1"]), vuln("B", ["3.1.6"])]
    assert next_safe_version("2.10", records, "jinja2", "PyPI") == "3.1.6"
    assert next_safe_version("4.0", records, "jinja2", "PyPI") is None
    assert next_safe_version("not-a-version", records, "jinja2", "PyPI") is None
    records.append(vuln("C", []))
    assert next_safe_version("2.10", records, "jinja2", "PyPI") is None


def test_semver_candidate_must_clear_reintroduced_vulnerability() -> None:
    package = {"name": "example", "ecosystem": "npm"}
    record = {
        "affected": [
            {
                "package": package,
                "ranges": [
                    {
                        "type": "SEMVER",
                        "events": [
                            {"introduced": "0"},
                            {"fixed": "1.1.0"},
                            {"introduced": "2.0.0"},
                            {"fixed": "2.2.0"},
                        ],
                    }
                ],
            }
        ],
    }
    second = {
        "affected": [
            {
                "package": package,
                "ranges": [
                    {
                        "type": "SEMVER",
                        "events": [{"introduced": "0"}, {"fixed": "2.1.0"}],
                    }
                ],
            }
        ],
    }
    assert fixed_versions([record], "example") == ["1.1.0", "2.2.0"]
    assert next_safe_version("1.0.0", [record, second], "example", "npm") == "2.2.0"


def test_fixed_versions_ignore_git_commits_and_other_packages() -> None:
    records = [
        vuln("A", ["2.0"]),
        {
            "affected": [
                {
                    "package": {"name": "other"},
                    "ranges": [{"type": "ECOSYSTEM", "events": [{"fixed": "9.9"}]}],
                }
            ]
        },
    ]
    assert fixed_versions(records, "jinja2") == ["2.0"]


def test_groups_become_one_finding_each_with_aliases(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("jinja2==2.10\n")
    findings, dropped, artifacts = convert(tmp_path, report(tmp_path))
    vulns = [f for f in findings if f.category is Category.DEPENDENCY]
    assert [f.rule_id for f in vulns] == ["GHSA-462w-v97r-4m45", "GHSA-cpwx-vrp4-4pq7"]
    first = vulns[0]
    assert first.severity is Severity.HIGH
    assert first.confidence is Confidence.HIGH
    assert first.cwe == "CWE-693"
    assert set(first.details["aliases"]) >= {"PYSEC-2019-217", "CVE-2019-10906"}
    assert "2.10.1" in first.remediation
    assert first.file_path == "requirements.txt"
    # Missing CVSS falls back to medium and says so.
    assert vulns[1].severity is Severity.MEDIUM
    assert vulns[1].details["severity_from"] == "default"
    # Package from a path outside the repository is dropped.
    assert dropped == 1
    dep = artifacts["dependencies"][0]
    assert (dep["name"], dep["is_direct"], dep["is_pinned"]) == ("jinja2", True, True)
    assert dep["recommended_version"] == "3.1.6"  # clears both groups


def test_unpinned_dependency_gets_low_confidence_and_note(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("jinja2>=2\n")
    findings, _, _ = convert(tmp_path, report(tmp_path, version="2"))
    vulns = [f for f in findings if f.category is Category.DEPENDENCY]
    assert all(f.confidence is Confidence.LOW for f in vulns)
    assert "not pinned" in vulns[0].description


@pytest.mark.parametrize(
    ("licenses", "expected_rule"),
    [
        (["GPL-3.0-only"], "license-strong-copyleft"),
        (["AGPL-3.0"], "license-network-copyleft"),
        (["non-standard"], "license-unknown"),
        ([], "license-unknown"),
        (["MIT"], None),
    ],
)
def test_license_findings(tmp_path: Path, licenses: list[str], expected_rule: str | None) -> None:
    (tmp_path / "requirements.txt").write_text("jinja2==2.10\n")
    findings, _, _ = convert(tmp_path, report(tmp_path, licenses=licenses))
    rules = [f.rule_id for f in findings if f.category is Category.LICENSE]
    assert rules == ([expected_rule] if expected_rule else [])
    for f in findings:
        if f.category is Category.LICENSE:
            assert "not legal advice" in f.description
