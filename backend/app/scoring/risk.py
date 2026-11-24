"""Transparent risk scoring (FR-RISK-1, FR-RISK-2, ADR-0013).

All scores are 0 (lowest risk) to 100 (highest risk).

    penalty(f)      = w(severity) * c(confidence) * m(context)
    m(context)      = scope factor for dependency findings (runtime 1, unknown 0.5,
                      development 0.2); 0.25 for test/example/doc code otherwise
    P_category      = sum of penalties, where
                      - dependency advisories of one package count once (the
                        highest), because one upgrade usually clears them all
                      - test/example/doc code contributes at most lambda/2
    risk_category   = 100 * (1 - exp(-P_category / lambda_category))
    overall         = sum(weight_category * risk_category)
    overall         = max(overall, floor) for the floor rules below

Counted findings: produced by a scanner (AI suggestions never count), not in
the license category (compliance, not security risk), and not marked by the
user as false positive, accepted risk or resolved.
"""

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

MODEL_VERSION = 1

SEVERITY_WEIGHT = {"critical": 10.0, "high": 5.0, "medium": 2.0, "low": 0.5, "info": 0.0}
CONFIDENCE_FACTOR = {"high": 1.0, "medium": 0.6, "low": 0.3}

# Saturation constants: the penalty at which a category reaches ~63 risk.
# Larger lambda = more findings needed; quality findings are numerous and minor.
LAMBDA = {"security": 25.0, "secret": 10.0, "dependency": 30.0, "quality": 100.0}
SCOPE_FACTOR = {"runtime": 1.0, "unknown": 0.5, "development": 0.2}
NON_PRODUCTION_CAP_SHARE = 0.5  # of lambda, per category
CATEGORY_WEIGHT = {"security": 0.35, "secret": 0.25, "dependency": 0.25, "quality": 0.15}

# Test, example and documentation code rarely ships; findings there count less.
# Secrets are exempt: a real credential in a test file is still a real credential.
NON_PRODUCTION_FACTOR = 0.25
NON_PRODUCTION_DIRS = frozenset(
    {
        "test",
        "tests",
        "testing",
        "__tests__",
        "spec",
        "specs",
        "example",
        "examples",
        "doc",
        "docs",
        "fixtures",
        "benchmark",
        "benchmarks",
        "demo",
        "demos",
        "samples",
    }
)

CRITICAL_FLOOR = 70.0  # a high-confidence critical finding outside test code
SECRET_FLOOR = 50.0  # a probable secret (confidence >= medium) outside test code

EXCLUDED_STATUSES = frozenset({"false_positive", "accepted_risk", "resolved"})

# Code languages with security rules, plus data/doc formats covered by secret
# scanning. Any other language present means part of the code was not analyzed.
ANALYZED_OR_DATA_LANGUAGES = frozenset({"Python", "Markdown", "YAML", "JSON", "TOML"})


@dataclass(frozen=True)
class ScoredFinding:
    category: str
    severity: str
    confidence: str
    file_path: str
    source: str = "scanner"
    status: str = "open"
    scope: str | None = None  # dependency findings: runtime / development / unknown
    package: str | None = None  # dependency findings: groups advisories of one package


@dataclass
class RiskResult:
    overall: float
    categories: dict[str, float]
    penalties: dict[str, float]
    floors_applied: list[str]
    counted: int
    excluded: Counter[str] = field(default_factory=Counter)
    assessment: str = "issues_detected"

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_version": MODEL_VERSION,
            "overall": self.overall,
            "categories": self.categories,
            "penalties": self.penalties,
            "floors_applied": self.floors_applied,
            "counted_findings": self.counted,
            "excluded_findings": dict(self.excluded),
            "assessment": self.assessment,
        }


def is_non_production_path(file_path: str) -> bool:
    path = PurePosixPath(file_path)
    if any(part.lower() in NON_PRODUCTION_DIRS for part in path.parts[:-1]):
        return True
    name = path.name.lower()
    return (
        name.startswith("test_")
        or name.endswith(("_test.py", "_tests.py"))
        or name == "conftest.py"
    )


def _exclusion_reason(f: ScoredFinding) -> str | None:
    if f.source != "scanner":
        return "ai_suggestion"
    if f.category not in LAMBDA:
        return f"category_{f.category}"
    if f.status in EXCLUDED_STATUSES:
        return f"status_{f.status}"
    return None


def penalty(f: ScoredFinding) -> float:
    base = SEVERITY_WEIGHT.get(f.severity, 0.0) * CONFIDENCE_FACTOR.get(f.confidence, 0.3)
    if f.category == "dependency":
        return base * SCOPE_FACTOR.get(f.scope or "unknown", SCOPE_FACTOR["unknown"])
    if f.category != "secret" and is_non_production_path(f.file_path):
        base *= NON_PRODUCTION_FACTOR
    return base


def _is_non_production(f: ScoredFinding) -> bool:
    return f.category not in ("secret", "dependency") and is_non_production_path(f.file_path)


def assess(counted: int, coverage: dict[str, Any]) -> str:
    """FR-RISK-2: never present 'nothing found' as 'secure'."""
    if coverage.get("incomplete_analyzers"):
        return "analysis_incomplete"
    if counted:
        return "issues_detected"
    analyzers = coverage.get("analyzers") or {}
    inventory = coverage.get("inventory") or {}
    unanalyzed_code = set(inventory.get("languages") or {}) - ANALYZED_OR_DATA_LANGUAGES
    gaps = (
        any(a.get("status") == "skipped" for a in analyzers.values())
        or bool(inventory.get("skipped"))
        or bool(unanalyzed_code)
    )
    return "no_issues_in_analyzed_files" if gaps else "no_issues_detected"


def score(findings: Iterable[ScoredFinding], coverage: dict[str, Any]) -> RiskResult:
    production = dict.fromkeys(LAMBDA, 0.0)
    non_production = dict.fromkeys(LAMBDA, 0.0)
    per_package: dict[tuple[str, str], float] = {}
    excluded: Counter[str] = Counter()
    floors: set[str] = set()
    counted = 0
    for f in findings:
        reason = _exclusion_reason(f)
        if reason:
            excluded[reason] += 1
            continue
        counted += 1
        value = penalty(f)
        if f.category == "dependency":
            key = (f.package or f.file_path, f.file_path)
            per_package[key] = max(per_package.get(key, 0.0), value)
        elif _is_non_production(f):
            non_production[f.category] += value
        else:
            production[f.category] += value

        in_production_code = not is_non_production_path(f.file_path)
        runtime_dependency = f.category != "dependency" or f.scope == "runtime"
        if (
            in_production_code
            and runtime_dependency
            and f.severity == "critical"
            and f.confidence == "high"
        ):
            floors.add("critical_finding")
        if in_production_code and f.category == "secret" and f.confidence in ("high", "medium"):
            floors.add("exposed_secret")

    production["dependency"] = sum(per_package.values())
    penalties = {
        c: production[c] + min(non_production[c], NON_PRODUCTION_CAP_SHARE * LAMBDA[c])
        for c in LAMBDA
    }
    categories = {c: round(100.0 * (1.0 - math.exp(-penalties[c] / LAMBDA[c])), 2) for c in LAMBDA}
    overall = sum(CATEGORY_WEIGHT[c] * categories[c] for c in LAMBDA)
    if "critical_finding" in floors:
        overall = max(overall, CRITICAL_FLOOR)
    if "exposed_secret" in floors:
        overall = max(overall, SECRET_FLOOR)
    return RiskResult(
        overall=round(overall, 2),
        categories=categories,
        penalties={c: round(p, 3) for c, p in penalties.items()},
        floors_applied=sorted(floors),
        counted=counted,
        excluded=excluded,
        assessment=assess(counted, coverage),
    )
