"""License categorization (FR-AN-7). Informational only, not legal advice.

Categories, from least to most restrictive:
permissive < weak-copyleft < strong-copyleft < network-copyleft; plus unknown.
"""

import re
from enum import StrEnum


class LicenseCategory(StrEnum):
    PERMISSIVE = "permissive"
    WEAK_COPYLEFT = "weak-copyleft"
    STRONG_COPYLEFT = "strong-copyleft"
    NETWORK_COPYLEFT = "network-copyleft"
    UNKNOWN = "unknown"


_RANK = {
    LicenseCategory.PERMISSIVE: 0,
    LicenseCategory.WEAK_COPYLEFT: 1,
    LicenseCategory.STRONG_COPYLEFT: 2,
    LicenseCategory.NETWORK_COPYLEFT: 3,
    LicenseCategory.UNKNOWN: 4,
}

_PERMISSIVE = {
    "MIT",
    "MIT-0",
    "BSD-2-CLAUSE",
    "BSD-3-CLAUSE",
    "BSD-4-CLAUSE",
    "0BSD",
    "APACHE-2.0",
    "ISC",
    "PSF-2.0",
    "PYTHON-2.0",
    "UNLICENSE",
    "ZLIB",
    "CC0-1.0",
    "BSL-1.0",
    "HPND",
    "X11",
    "WTFPL",
    "UPL-1.0",
    "NCSA",
    "ZPL-2.1",
    "BLUEOAK-1.0.0",
}
_WEAK = {"MPL-2.0", "MPL-1.1", "EPL-1.0", "EPL-2.0", "CDDL-1.0", "CDDL-1.1"}
_PREFIX_RULES = (
    ("AGPL-", LicenseCategory.NETWORK_COPYLEFT),
    ("SSPL-", LicenseCategory.NETWORK_COPYLEFT),
    ("LGPL-", LicenseCategory.WEAK_COPYLEFT),
    ("GPL-", LicenseCategory.STRONG_COPYLEFT),
    ("EUPL-", LicenseCategory.STRONG_COPYLEFT),
)
_TOKEN = re.compile(r"\s+(OR|AND)\s+", re.I)


def categorize_id(spdx_id: str) -> LicenseCategory:
    key = spdx_id.strip().strip("()").upper().removesuffix("+")
    key = key.split(" WITH ", 1)[0]  # exceptions (e.g. Classpath) do not change the family
    if key in _PERMISSIVE:
        return LicenseCategory.PERMISSIVE
    if key in _WEAK:
        return LicenseCategory.WEAK_COPYLEFT
    for prefix, category in _PREFIX_RULES:
        if key.startswith(prefix):
            return category
    return LicenseCategory.UNKNOWN


def categorize_expression(expression: str) -> LicenseCategory:
    """``A OR B`` -> least restrictive choice; ``A AND B`` -> most restrictive.

    Parentheses are flattened conservatively: any AND makes the result the most
    restrictive term. Unknown terms dominate AND, lose to known terms in OR.
    """
    text = expression.replace("(", " ").replace(")", " ").strip()
    if not text:
        return LicenseCategory.UNKNOWN
    if re.search(r"\sAND\s", text, re.I):
        parts = [p for p in _TOKEN.split(text) if p.upper() not in ("OR", "AND")]
        return max((categorize_id(p) for p in parts), key=_RANK.__getitem__)
    parts = [p for p in re.split(r"\s+OR\s+", text, flags=re.I) if p]
    known = [categorize_id(p) for p in parts if categorize_id(p) is not LicenseCategory.UNKNOWN]
    return min(known, key=_RANK.__getitem__) if known else LicenseCategory.UNKNOWN


def categorize(licenses: list[str]) -> LicenseCategory:
    """Several license entries on one package: the package needs all of them."""
    if not licenses:
        return LicenseCategory.UNKNOWN
    return max((categorize_expression(x) for x in licenses), key=_RANK.__getitem__)


# Categories reported as findings (potential compatibility concerns).
CONCERN = {
    LicenseCategory.NETWORK_COPYLEFT: ("medium", "Network copyleft license"),
    LicenseCategory.STRONG_COPYLEFT: ("medium", "Strong copyleft license"),
    LicenseCategory.UNKNOWN: ("low", "Unknown or non-standard license"),
}
