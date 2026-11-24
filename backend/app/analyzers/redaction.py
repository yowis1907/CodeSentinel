"""Secondary redaction of credential-like values in any text we store (T-SEC-1, NFR-SEC-2).

Gitleaks already redacts what it detects. This pass also covers evidence from
other tools (a Bandit code excerpt can contain a hardcoded password). It favors
over-redaction: a masked non-secret is cheap, a leaked secret is not.
"""

import re

MASK = "[REDACTED]"

_PATTERNS: tuple[re.Pattern[str], ...] = (
    # PEM private key blocks
    re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)",
        re.S,
    ),
    # Well-known token formats
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,255}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,255}\b"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),  # JWT
    # Credentials embedded in URLs: scheme://user:password@host
    re.compile(r"(?<=://)[^\s:/@]+:[^\s@/]+(?=@)"),
)

# key = "value" / key: value where the key name suggests a secret
_ASSIGNMENT = re.compile(
    r"""(?ix)
    (?P<key>[\w.-]*(?:pass(?:word|wd)?|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential|auth)[\w.-]*)
    (?P<sep>["']?\s*[:=]\s*|["']?\s*=>\s*)
    (?P<quote>["']?)
    (?P<value>[^\s"',;)]{4,})
    (?P=quote)
    """
)


def redact_text(text: str) -> str:
    if not text:
        return text
    for pattern in _PATTERNS:
        text = pattern.sub(MASK, text)
    return _ASSIGNMENT.sub(
        lambda m: (
            f"{m.group('key')}{m.group('sep')}{m.group('quote')}{MASK}{m.group('quote')}"
            if m.group("value") != MASK
            else m.group(0)
        ),
        text,
    )
