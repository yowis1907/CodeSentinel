import pytest

from app.analyzers.licenses import (
    CONCERN,
    LicenseCategory,
    categorize,
    categorize_expression,
    categorize_id,
)

P, W, S, N, U = (
    LicenseCategory.PERMISSIVE,
    LicenseCategory.WEAK_COPYLEFT,
    LicenseCategory.STRONG_COPYLEFT,
    LicenseCategory.NETWORK_COPYLEFT,
    LicenseCategory.UNKNOWN,
)


@pytest.mark.parametrize(
    ("spdx", "expected"),
    [
        ("MIT", P),
        ("apache-2.0", P),
        ("BSD-3-Clause", P),
        ("MPL-2.0", W),
        ("LGPL-2.1-or-later", W),
        ("GPL-3.0-only", S),
        ("GPL-2.0+", S),
        ("GPL-2.0-only WITH Classpath-exception-2.0", S),
        ("AGPL-3.0-or-later", N),
        ("non-standard", U),
        ("", U),
    ],
)
def test_categorize_id(spdx: str, expected: LicenseCategory) -> None:
    assert categorize_id(spdx) is expected


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("MIT OR GPL-3.0-only", P),  # choose the least restrictive
        ("MIT AND GPL-3.0-only", S),  # must satisfy both
        ("(MIT OR Apache-2.0) AND LGPL-2.1-only", W),
        ("non-standard OR MIT", P),
        ("non-standard AND MIT", U),
        ("non-standard", U),
    ],
)
def test_categorize_expression(expr: str, expected: LicenseCategory) -> None:
    assert categorize_expression(expr) is expected


def test_multiple_license_entries_use_most_restrictive() -> None:
    assert categorize(["MIT", "GPL-3.0-only"]) is S
    assert categorize([]) is U


def test_only_concerning_categories_create_findings() -> None:
    assert set(CONCERN) == {N, S, U}
