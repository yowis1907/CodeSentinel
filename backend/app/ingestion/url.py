"""Strict parsing of user-submitted GitHub repository URLs (T-ING-1).

Only the owner and repository name are extracted. The submitted URL itself is
never requested; outbound URLs are always built from these two validated parts.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.ingestion.errors import InvalidRepositoryUrlError

MAX_URL_LENGTH = 300

# GitHub logins: 1-39 alphanumerics or single hyphens, no leading/trailing hyphen.
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")
# Repository names: letters, digits, '.', '_', '-' (max 100).
_REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


def parse_github_url(raw: str) -> RepoRef:
    """Return the owner/name of a public GitHub repository URL or raise."""
    if not isinstance(raw, str):
        raise InvalidRepositoryUrlError("URL must be a string")
    url = raw.strip()
    if not url or len(url) > MAX_URL_LENGTH:
        raise InvalidRepositoryUrlError("URL is empty or too long")
    if any(ord(ch) < 0x21 or ord(ch) == 0x7F for ch in url):
        raise InvalidRepositoryUrlError("URL contains whitespace or control characters")

    parts = urlsplit(url)
    if parts.scheme != "https":
        raise InvalidRepositoryUrlError("Only https:// URLs are accepted")
    # netloc must be exactly the host: no credentials, no port, no lookalikes.
    if parts.netloc.lower() != "github.com":
        raise InvalidRepositoryUrlError("Only github.com repositories are supported")
    if parts.query or parts.fragment:
        raise InvalidRepositoryUrlError("URL must not contain a query or fragment")

    path = parts.path.rstrip("/")
    path = path.removesuffix(".git")
    segments = path.strip("/").split("/")
    if len(segments) != 2:
        raise InvalidRepositoryUrlError("Expected https://github.com/<owner>/<repository>")

    owner, name = segments
    if not _OWNER.fullmatch(owner):
        raise InvalidRepositoryUrlError("Invalid repository owner")
    if not _REPO.fullmatch(name) or name in {".", ".."}:
        raise InvalidRepositoryUrlError("Invalid repository name")
    return RepoRef(owner=owner, name=name)
