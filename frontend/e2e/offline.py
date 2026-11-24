"""Test-only process entry point. The Compose fixture network is internal."""

import io
import sys
import tarfile
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn

from app.analyzers import osv
from app.analyzers.process import ToolResult
from app.core.config import Settings, get_settings
from app.ingestion.github import GitHubClient
from app.workers.celery_app import celery_app

SHA = "a" * 40
FAKE_TOKEN = "ghp_" + "Zx9Qw3Er7Ty1Ui5Op2As6Df8Gh4Jk0Lm3Nb7V"
REPO = "/repos/fixture/offline"


def archive() -> bytes:
    buffer = io.BytesIO()
    files = {
        "fixture/src/settings.py": f"GITHUB_TOKEN = '{FAKE_TOKEN}'\n",
        "fixture/requirements.txt": "idna==3.10\n",
    }
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path, text in files.items():
            data = text.encode()
            entry = tarfile.TarInfo(path)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return buffer.getvalue()


def github(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if request.url.host != "api.github.com":
        return httpx.Response(404)
    if path == REPO:
        return httpx.Response(
            200,
            json={
                "id": 42,
                "name": "offline",
                "owner": {"login": "fixture"},
                "private": False,
                "size": 1,
                "default_branch": "main",
            },
        )
    if path == f"{REPO}/commits/main":
        return httpx.Response(200, json={"sha": SHA})
    if path == f"{REPO}/tarball/{SHA}":
        time.sleep(3)
        return httpx.Response(200, content=archive())
    return httpx.Response(404)


def offline_init(self: GitHubClient, settings: Settings) -> None:
    original_init(self, settings, transport=httpx.MockTransport(github))


def offline_osv(argv: list[str], **_kwargs: object) -> ToolResult:
    output = Path(argv[argv.index("--output") + 1])
    output.write_text('{"results":[]}', encoding="utf-8")
    return ToolResult(0, "", "", 0)


if __name__ == "__main__":
    if get_settings().environment != "test":
        raise SystemExit("Fixture requires test environment")
    original_init = GitHubClient.__init__
    with (
        patch.object(GitHubClient, "__init__", offline_init),
        patch.object(osv, "run_tool", offline_osv),
    ):
        if sys.argv[1:] == ["api"]:
            uvicorn.run("app.main:app", host="0.0.0.0", port=8000, proxy_headers=True)  # noqa: S104
        elif sys.argv[1:] == ["worker"]:
            celery_app.worker_main(["worker", "--loglevel=INFO", "--concurrency=1"])
        else:
            raise SystemExit("Expected api or worker")
