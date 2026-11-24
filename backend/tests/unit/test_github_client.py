"""GitHub client: metadata validation, redirect allowlist, download caps (T-ING-1, T-ING-4)."""

from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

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
from app.ingestion.github import GitHubClient
from app.ingestion.url import RepoRef
from tests.fakes import SHA, FakeGitHub

REF = RepoRef("octo", "repo")


def client(fake: FakeGitHub, **overrides: object) -> GitHubClient:
    return GitHubClient(Settings(environment="test", **overrides), transport=fake.transport())  # type: ignore[arg-type]


def test_metadata_happy_path() -> None:
    meta = client(FakeGitHub()).get_metadata(REF)
    assert (meta.github_id, meta.owner, meta.name) == (4242, "octo", "repo")
    assert meta.commit_sha == SHA
    assert meta.default_branch == "main"


def test_metadata_resolves_requested_commit() -> None:
    fake = FakeGitHub(commit_sha="b" * 40)
    assert client(fake).get_metadata(REF, commit_sha=fake.commit_sha).commit_sha == fake.commit_sha
    assert fake.requests[-1].url.path == "/repos/octo/repo/commits/main"
    with pytest.raises(CommitNotReachableError):
        client(fake).get_metadata(REF, commit_sha=SHA)


@pytest.mark.parametrize("membership", ["branch", "ancestor", "fork"])
def test_requested_commit_requires_repository_branch_evidence(membership: str) -> None:
    sha = "b" * 40
    fake = FakeGitHub()

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith(f"/{sha}"):
            return httpx.Response(200, json={"sha": sha})
        if path.endswith("/branches-where-head"):
            heads = [{"name": "topic", "commit": {"sha": sha}}] if membership == "branch" else []
            return httpx.Response(200, json=heads)
        if "/compare/" in path:
            base = sha if membership == "ancestor" else SHA
            return httpx.Response(200, json={"merge_base_commit": {"sha": base}})
        return fake.handler(request)

    github = GitHubClient(Settings(environment="test"), transport=httpx.MockTransport(handler))
    if membership == "fork":
        with pytest.raises(CommitNotReachableError):
            github.get_metadata(REF, commit_sha=sha)
    else:
        assert github.get_metadata(REF, commit_sha=sha).commit_sha == sha


def test_private_repository_is_rejected() -> None:
    with pytest.raises(RepositoryNotAllowedError):
        client(FakeGitHub(private=True)).get_metadata(REF)


def test_oversized_repository_is_rejected() -> None:
    with pytest.raises(RepositoryTooLargeError):
        client(FakeGitHub(size_kb=10_000), max_repo_size_kb=100).get_metadata(REF)


def test_missing_repository() -> None:
    with pytest.raises(RepositoryNotFoundError):
        client(FakeGitHub(metadata_status=404)).get_metadata(REF)


@pytest.mark.parametrize("status", [403, 429, 500, 502])
def test_rate_limit_and_server_errors_are_transient(status: int) -> None:
    with pytest.raises(TransientIngestionError):
        client(FakeGitHub(metadata_status=status)).get_metadata(REF)


def test_invalid_commit_sha_from_github_is_rejected() -> None:
    with pytest.raises(TransientIngestionError):
        client(FakeGitHub(commit_sha="not-a-sha")).get_metadata(REF)


def test_download_follows_allowed_redirect(tmp_path: Path) -> None:
    fake = FakeGitHub()
    dest = tmp_path / "r.tar.gz"
    written = client(fake).download_tarball("octo", "repo", SHA, dest)
    assert written == len(fake.tarball) == dest.stat().st_size
    assert [r.url.host for r in fake.requests] == ["api.github.com", "codeload.github.com"]


@pytest.mark.parametrize(
    "location",
    [
        "https://evil.example.com/x.tar.gz",
        "http://codeload.github.com/x.tar.gz",  # downgrade to http
        "https://169.254.169.254/latest/meta-data/",
        "https://user:pw@codeload.github.com/x",
        "https://codeload.github.com:8443/x",
        "file:///etc/passwd",
        "",
    ],
)
def test_download_rejects_disallowed_redirects(tmp_path: Path, location: str) -> None:
    fake = FakeGitHub(redirect_to=location)
    with pytest.raises(UnexpectedRedirectError):
        client(fake).download_tarball("octo", "repo", SHA, tmp_path / "r.tar.gz")
    assert all(r.url.host in {"api.github.com"} for r in fake.requests)


def test_redirect_loop_is_bounded(tmp_path: Path) -> None:
    loop = "https://api.github.com/repos/octo/repo/tarball/" + SHA
    fake = FakeGitHub(redirect_to=loop)
    with pytest.raises(UnexpectedRedirectError):
        client(fake).download_tarball("octo", "repo", SHA, tmp_path / "r.tar.gz")
    assert len(fake.requests) == 4


def test_download_size_cap_while_streaming(tmp_path: Path) -> None:
    fake = FakeGitHub(tarball=b"x" * 5000)
    with pytest.raises(DownloadTooLargeError):
        client(fake, max_download_bytes=1000).download_tarball(
            "octo", "repo", SHA, tmp_path / "r.tar.gz"
        )


def test_declared_content_length_over_cap_is_rejected_early(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-length": "999999999"}, content=b"")

    gh = GitHubClient(
        Settings(environment="test", max_download_bytes=1000),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(DownloadTooLargeError):
        gh.download_tarball("octo", "repo", SHA, tmp_path / "r.tar.gz")


def test_token_is_sent_to_api_but_never_to_codeload(tmp_path: Path) -> None:
    fake = FakeGitHub()
    gh = client(fake, github_token=SecretStr("ghp_testtoken"))
    gh.download_tarball("octo", "repo", SHA, tmp_path / "r.tar.gz")
    api, codeload = fake.requests
    assert api.headers.get("authorization") == "Bearer ghp_testtoken"
    assert "authorization" not in codeload.headers


def test_download_requires_valid_sha(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        client(FakeGitHub()).download_tarball("octo", "repo", "../../x", tmp_path / "r")
