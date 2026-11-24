"""Risk model (ADR-0013): formula, exclusions, floors, aggregation and assessment."""

import math

import pytest

from app.scoring.risk import (
    CRITICAL_FLOOR,
    LAMBDA,
    NON_PRODUCTION_CAP_SHARE,
    SECRET_FLOOR,
    ScoredFinding,
    is_non_production_path,
    score,
)

COVERAGE = {"analyzers": {"bandit": {"status": "ok"}}, "inventory": {"languages": {"Python": 3}}}


def f(**kw: object) -> ScoredFinding:
    base: dict[str, object] = {
        "category": "security",
        "severity": "high",
        "confidence": "high",
        "file_path": "app/main.py",
    }
    base.update(kw)
    return ScoredFinding(**base)  # type: ignore[arg-type]


def test_clean_scan_scores_zero_and_says_what_it_means() -> None:
    r = score([], COVERAGE)
    assert r.overall == 0.0
    assert all(v == 0.0 for v in r.categories.values())
    assert r.assessment == "no_issues_detected"


def test_category_formula_is_the_documented_saturation_curve() -> None:
    r = score([f()], COVERAGE)  # one high/high security finding: P = 5
    expected = round(100 * (1 - math.exp(-5 / LAMBDA["security"])), 2)
    assert r.categories["security"] == expected
    assert r.overall == pytest.approx(0.35 * expected, abs=0.01)


def test_scores_are_bounded_and_monotonic() -> None:
    previous = 0.0
    for n in (1, 5, 20, 200):
        r = score([f(file_path=f"app/m{i}.py") for i in range(n)], COVERAGE)
        assert previous <= r.categories["security"] <= 100.0
        previous = r.categories["security"]


@pytest.mark.parametrize(
    ("finding", "reason"),
    [
        (f(source="ai"), "ai_suggestion"),
        (f(category="license"), "category_license"),
        (f(status="false_positive"), "status_false_positive"),
        (f(status="accepted_risk"), "status_accepted_risk"),
        (f(status="resolved"), "status_resolved"),
    ],
)
def test_excluded_findings_never_change_the_score(finding: ScoredFinding, reason: str) -> None:
    r = score([finding], COVERAGE)
    assert r.overall == 0.0
    assert r.excluded == {reason: 1}


def test_critical_floor_applies_only_to_production_runtime_findings() -> None:
    assert score([f(severity="critical")], COVERAGE).overall == CRITICAL_FLOOR
    assert (
        "critical_finding"
        not in score([f(severity="critical", file_path="tests/test_x.py")], COVERAGE).floors_applied
    )
    assert (
        "critical_finding"
        not in score([f(severity="critical", confidence="medium")], COVERAGE).floors_applied
    )
    dev_dep = f(category="dependency", severity="critical", scope="development", package="x")
    assert "critical_finding" not in score([dev_dep], COVERAGE).floors_applied
    runtime_dep = f(category="dependency", severity="critical", scope="runtime", package="x")
    assert score([runtime_dep], COVERAGE).overall == CRITICAL_FLOOR


def test_secret_floor() -> None:
    r = score([f(category="secret", severity="high", confidence="medium")], COVERAGE)
    assert r.overall == SECRET_FLOOR
    assert r.floors_applied == ["exposed_secret"]
    # A probable fake in a test file still raises the secrets score, but no floor.
    test_secret = score(
        [f(category="secret", confidence="medium", file_path="tests/x.py")], COVERAGE
    )
    assert test_secret.floors_applied == []
    assert test_secret.categories["secret"] > 0


def test_dependency_advisories_count_once_per_package() -> None:
    one = score([f(category="dependency", package="jinja2", scope="runtime")], COVERAGE)
    many = score(
        [
            f(category="dependency", package="jinja2", scope="runtime", severity=s)
            for s in ("high", "high", "medium", "low")
        ],
        COVERAGE,
    )
    assert one.penalties["dependency"] == many.penalties["dependency"] == 5.0


@pytest.mark.parametrize(
    ("scope", "factor"), [("runtime", 1.0), ("unknown", 0.5), ("development", 0.2)]
)
def test_dependency_scope_factor(scope: str, factor: float) -> None:
    r = score([f(category="dependency", package="p", scope=scope)], COVERAGE)
    assert r.penalties["dependency"] == pytest.approx(5.0 * factor)


def test_non_production_code_is_discounted_and_capped() -> None:
    assert score([f(file_path="tests/test_a.py")], COVERAGE).penalties["security"] == 1.25
    flood = [f(file_path=f"examples/e{i}.py") for i in range(1000)]
    r = score(flood, COVERAGE)
    assert r.penalties["security"] == NON_PRODUCTION_CAP_SHARE * LAMBDA["security"]
    # Production findings are never capped.
    r2 = score([*flood, f()], COVERAGE)
    assert r2.penalties["security"] == NON_PRODUCTION_CAP_SHARE * LAMBDA["security"] + 5.0


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_app.py", True),
        ("src/pkg/tests/helpers.py", True),
        ("examples/demo.py", True),
        ("docs/conf.py", True),
        ("app/conftest.py", True),
        ("app/module_test.py", True),
        ("app/testing_utils.py", False),
        ("app/main.py", False),
        ("contest/app.py", False),
    ],
)
def test_non_production_paths(path: str, expected: bool) -> None:
    assert is_non_production_path(path) is expected


@pytest.mark.parametrize(
    ("coverage", "expected"),
    [
        ({**COVERAGE, "incomplete_analyzers": ["bandit"]}, "analysis_incomplete"),
        (
            {"analyzers": {"bandit": {"status": "skipped"}}, "inventory": {}},
            "no_issues_in_analyzed_files",
        ),
        ({"analyzers": {}, "inventory": {"languages": {"Go": 4}}}, "no_issues_in_analyzed_files"),
        (
            {"analyzers": {}, "inventory": {"skipped": {"too_large": 1}}},
            "no_issues_in_analyzed_files",
        ),
        (
            {"analyzers": {}, "inventory": {"languages": {"Python": 1, "Markdown": 2}}},
            "no_issues_detected",
        ),
    ],
)
def test_assessment_never_overstates_a_clean_result(
    coverage: dict[str, object], expected: str
) -> None:
    assert score([], coverage).assessment == expected


def test_incomplete_analysis_wins_over_issue_count() -> None:
    r = score([f()], {**COVERAGE, "incomplete_analyzers": ["gitleaks"]})
    assert r.assessment == "analysis_incomplete"
