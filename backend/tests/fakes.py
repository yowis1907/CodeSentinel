"""Test doubles: a fake GitHub API served through httpx.MockTransport, and tar builders.

The real ``GitHubClient`` code runs unchanged; only the network is replaced.
"""

import io
import tarfile
from collections.abc import Iterable
from dataclasses import dataclass, field

import httpx

SHA = "a" * 40


@dataclass
class TarEntry:
    name: str
    data: bytes = b""
    type: bytes = tarfile.REGTYPE
    linkname: str = ""
    size: int | None = None  # override header size (for bomb tests)


def make_tarball(entries: Iterable[TarEntry], *, prefix: str = "octo-repo-aaaaaaa/") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for e in entries:
            info = tarfile.TarInfo(
                name=e.name if e.name.startswith(("/", "..")) else prefix + e.name
            )
            info.type = e.type
            info.linkname = e.linkname
            if e.type == tarfile.REGTYPE:
                info.size = len(e.data)
                tar.addfile(info, io.BytesIO(e.data))
            else:
                tar.addfile(info)
    return buf.getvalue()


def simple_repo_tarball() -> bytes:
    return make_tarball(
        [
            TarEntry("src/", type=tarfile.DIRTYPE),
            TarEntry("src/app.py", b"import os\nprint(os.getcwd())\n"),
            TarEntry("pyproject.toml", b"[project]\nname='x'\n"),
            TarEntry("README.md", b"# hello\n"),
            TarEntry("node_modules/lib/index.js", b"module.exports = 1\n"),
        ]
    )


@dataclass
class FakeGitHub:
    owner: str = "octo"
    name: str = "repo"
    github_id: int = 4242
    private: bool = False
    size_kb: int = 10
    commit_sha: str = SHA
    tarball: bytes = field(default_factory=simple_repo_tarball)
    metadata_status: int = 200
    download_status: int = 200
    redirect_to: str | None = "https://codeload.github.com/octo/repo/legacy.tar.gz/main"
    requests: list[httpx.Request] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, path = request.url.host, request.url.path
        base = f"/repos/{self.owner}/{self.name}"
        if host == "api.github.com" and path == base:
            if self.metadata_status != 200:
                return httpx.Response(self.metadata_status, json={"message": "x"})
            return httpx.Response(
                200,
                json={
                    "id": self.github_id,
                    "name": self.name,
                    "owner": {"login": self.owner},
                    "private": self.private,
                    "visibility": "private" if self.private else "public",
                    "default_branch": "main",
                    "size": self.size_kb,
                },
            )
        if host == "api.github.com" and path in (
            f"{base}/commits/main",
            f"{base}/commits/{self.commit_sha}",
        ):
            return httpx.Response(200, json={"sha": self.commit_sha})
        if host == "api.github.com" and path == f"{base}/tarball/{self.commit_sha}":
            if self.redirect_to is not None:
                return httpx.Response(302, headers={"location": self.redirect_to})
            return self._tarball_response()
        if host == "codeload.github.com":
            return self._tarball_response()
        return httpx.Response(404)

    def _tarball_response(self) -> httpx.Response:
        if self.download_status != 200:
            return httpx.Response(self.download_status)
        return httpx.Response(200, content=self.tarball)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


class RecordingDispatcher:
    def __init__(self, fail: bool = False) -> None:
        self.dispatched: list[object] = []
        self.fail = fail

    def __call__(self, job_id: object) -> None:
        if self.fail:
            raise ConnectionError("broker down")
        self.dispatched.append(job_id)
