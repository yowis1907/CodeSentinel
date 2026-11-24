import pytest

from app.analyzers.models import (
    Category,
    Confidence,
    NormalizedFinding,
    Severity,
    normalize_path,
)
from app.analyzers.redaction import MASK


def finding(**kw: object) -> NormalizedFinding:
    base: dict[str, object] = {
        "category": Category.SECURITY,
        "tool": "bandit",
        "rule_id": "B602",
        "severity": Severity.HIGH,
        "confidence": Confidence.HIGH,
        "title": "t",
        "description": "d",
        "file_path": "app.py",
        "line_start": 3,
        "evidence": "subprocess.call(cmd, shell=True)",
    }
    base.update(kw)
    return NormalizedFinding(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("raw", "root", "expected"),
    [
        ("./app/main.py", None, "app/main.py"),
        ("app\\main.py", None, "app/main.py"),
        ("/work/src/app/x.py", "/work/src", "app/x.py"),
        ("C:\\w\\src\\a.py", "C:\\w\\src", "a.py"),
        ("../etc/passwd", None, None),
        ("a/../../b", None, None),
        ("/etc/passwd", None, None),
        ("/other/root/x.py", "/work/src", None),
        ("bad\x00name.py", None, None),
        ("", None, None),
    ],
)
def test_normalize_path(raw: str, root: str | None, expected: str | None) -> None:
    assert normalize_path(raw, root) == expected


def test_fingerprint_ignores_line_moves_and_whitespace() -> None:
    a = finding(line_start=3, evidence="subprocess.call(cmd,  shell=True)")
    b = finding(line_start=40, evidence="  subprocess.call(cmd, shell=True)\n")
    assert a.fingerprint == b.fingerprint


@pytest.mark.parametrize(
    "change",
    [{"rule_id": "B603"}, {"file_path": "other.py"}, {"tool": "ruff"}, {"evidence": "eval(x)"}],
)
def test_fingerprint_changes_with_identity_fields(change: dict[str, object]) -> None:
    assert finding().fingerprint != finding(**change).fingerprint


def test_fingerprint_without_evidence_uses_line() -> None:
    assert (
        finding(evidence="", line_start=1).fingerprint
        != finding(evidence="", line_start=2).fingerprint
    )


def test_text_fields_are_redacted_and_bounded() -> None:
    f = finding(
        title="x" * 1000,
        description="password = 'hunter2hunter2'",
        evidence="token = 'abcdefgh12345678'\n" * 500,
    )
    assert len(f.title) == 300
    assert "hunter2hunter2" not in f.description
    assert MASK in f.evidence
    assert len(f.evidence) <= 2000


def test_invalid_cwe_and_lines_are_dropped() -> None:
    f = finding(cwe="CWE-78; DROP TABLE", line_start=0, line_end=-5)
    assert f.cwe is None
    assert f.line_start is None and f.line_end is None
    assert finding(cwe="CWE-78").cwe == "CWE-78"
