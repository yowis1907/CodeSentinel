"""Minimal GitHub REST client for metadata and tarball download (ADR-0005).

Security properties:
- Requests go only to ``api.github.com``; redirects are followed manually and
  only to hosts in ``ALLOWED_REDIRECT_HOSTS`` (T-ING-1).
- Downloads are streamed with a hard byte cap (T-ING-4).
- The optional token is sent only to ``api.github.com``, never to redirect targets.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from app.core.config import Settings
from app.ingestion.errors import (
    CommitNotReachableError,
    DownloadTooLargeError,
    RepositoryNotAllowedError,
    RepositoryNotFoundError,
    RepositoryTooLargeError,
    TransientIngestionError,
    UnexpectedRedirectError,
)
from app.ingestion.url import RepoRef

logger = logging.getLogger(__name__)

API_BASE = "https://api.github.com"
API_HOST = "api.github.com"
ALLOWED_REDIRECT_HOSTS = frozenset({"codeload.github.com", API_HOST})
MAX_REDIRECTS = 3
MAX_JSON_BYTES = 1024 * 1024
_SHA = re.compile(r"[0-9a-f]{40}")
CHUNK_SIZE = 64 * 1024


@dataclass(frozen=True)
class RepoMetadata:
    github_id: int
    owner: str
    name: str
    default_branch: str
    is_private: bool
    size_kb: int
    commit_sha: str


class GitHubClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self._settings = settings
        self._client = httpx.Client(
            timeout=httpx.Timeout(10.0, read=30.0),
            follow_redirects=False,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "CodeSentinel",
            },
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- helpers -------------------------------------------------------------

    def _auth_headers(self, url: str) -> dict[str, str]:
        token = self._settings.github_token
        if token is not None and urlsplit(url).hostname == API_HOST:
            return {"Authorization": f"Bearer {token.get_secret_value()}"}
        return {}

    def _get_json(self, path: str) -> Any:
        url = f"{API_BASE}{path}"
        try:
            response = self._client.get(url, headers=self._auth_headers(url))
        except httpx.HTTPError as exc:
            logger.warning("github request failed", extra={"error": type(exc).__name__})
            raise TransientIngestionError(type(exc).__name__) from exc
        if response.status_code == 404:
            raise RepositoryNotFoundError
        if response.status_code in (403, 429) or response.status_code >= 500:
            logger.warning("github unavailable", extra={"status": response.status_code})
            raise TransientIngestionError(f"GitHub returned {response.status_code}")
        if response.status_code != 200:
            raise RepositoryNotFoundError(f"GitHub returned {response.status_code}")
        if len(response.content) > MAX_JSON_BYTES:
            raise TransientIngestionError("GitHub response too large")
        return response.json()

    # --- public API ----------------------------------------------------------

    def get_metadata(self, ref: RepoRef, *, commit_sha: str | None = None) -> RepoMetadata:
        owner, name = quote(ref.owner, safe=""), quote(ref.name, safe="")
        data = self._get_json(f"/repos/{owner}/{name}")
        if not isinstance(data, dict):
            raise TransientIngestionError("Unexpected metadata format")

        if data.get("private") is not False or data.get("visibility", "public") != "public":
            # Private repositories answer 404 without access; this guards anyway.
            raise RepositoryNotAllowedError
        size_kb = int(data.get("size") or 0)
        if size_kb > self._settings.max_repo_size_kb:
            raise RepositoryTooLargeError
        branch = str(data["default_branch"])

        canonical_owner = str(data["owner"]["login"])
        canonical_name = str(data["name"])
        path = f"/repos/{quote(canonical_owner, safe='')}/{quote(canonical_name, safe='')}"
        commit = self._get_json(f"{path}/commits/{quote(branch, safe='')}")
        sha = str(commit.get("sha", "")) if isinstance(commit, dict) else ""
        if not _SHA.fullmatch(sha):
            raise TransientIngestionError("Invalid commit SHA from GitHub")
        if commit_sha is not None and commit_sha != sha:
            self._require_reachable_commit(path, commit_sha, sha)
            sha = commit_sha

        return RepoMetadata(
            github_id=int(data["id"]),
            owner=canonical_owner,
            name=canonical_name,
            default_branch=branch,
            is_private=False,
            size_kb=size_kb,
            commit_sha=sha,
        )

    def _require_reachable_commit(self, path: str, sha: str, default_sha: str) -> None:
        if not _SHA.fullmatch(sha):
            raise CommitNotReachableError
        try:
            # This endpoint is scoped to branch heads in the named repository.
            heads = self._get_json(f"{path}/commits/{sha}/branches-where-head")
            if isinstance(heads, list) and any(
                isinstance(head, dict)
                and isinstance(head.get("commit"), dict)
                and head["commit"].get("sha") == sha
                for head in heads
            ):
                return
            # The named repository's default tip was resolved above. An exact
            # merge base proves the requested SHA is an ancestor of that tip.
            comparison = self._get_json(f"{path}/compare/{sha}...{default_sha}?per_page=1")
        except RepositoryNotFoundError as exc:
            raise CommitNotReachableError from exc
        if isinstance(comparison, dict):
            base = comparison.get("merge_base_commit")
            if isinstance(base, dict) and base.get("sha") == sha:
                return
        raise CommitNotReachableError

    def download_tarball(self, owner: str, name: str, commit_sha: str, dest: Path) -> int:
        """Stream the tarball of ``commit_sha`` to ``dest``. Returns bytes written."""
        if not _SHA.fullmatch(commit_sha):
            raise ValueError("commit_sha must be a 40-character hex SHA")
        url = (
            f"{API_BASE}/repos/{quote(owner, safe='')}/{quote(name, safe='')}/tarball/{commit_sha}"
        )
        limit = self._settings.max_download_bytes

        for _ in range(MAX_REDIRECTS + 1):
            try:
                with self._client.stream("GET", url, headers=self._auth_headers(url)) as resp:
                    if 300 <= resp.status_code < 400:
                        url = _validated_redirect(resp.headers.get("location", ""))
                        continue
                    if resp.status_code == 404:
                        raise RepositoryNotFoundError
                    if resp.status_code != 200:
                        raise TransientIngestionError(f"Download returned {resp.status_code}")
                    declared = resp.headers.get("content-length")
                    if declared is not None and declared.isdigit() and int(declared) > limit:
                        raise DownloadTooLargeError
                    return _stream_to_file(resp, dest, limit)
            except httpx.HTTPError as exc:
                raise TransientIngestionError(type(exc).__name__) from exc
        raise UnexpectedRedirectError("Too many redirects")


def _validated_redirect(location: str) -> str:
    parts = urlsplit(location)
    if (
        parts.scheme != "https"
        or parts.hostname not in ALLOWED_REDIRECT_HOSTS
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 443)
    ):
        logger.warning("rejected redirect", extra={"redirect_host": parts.hostname})
        raise UnexpectedRedirectError
    return location


def _stream_to_file(resp: httpx.Response, dest: Path, limit: int) -> int:
    written = 0
    with dest.open("wb") as fh:
        for chunk in resp.iter_bytes(CHUNK_SIZE):
            written += len(chunk)
            if written > limit:
                raise DownloadTooLargeError
            fh.write(chunk)
    return written
