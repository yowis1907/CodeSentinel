"""Findings API: real analyzers end-to-end, filters, ownership, no secret leakage."""

import io
import tarfile
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.github import GitHubClient
from app.models.scan_job import ScanJob
from app.services import scan_runner
from tests.analyzers.fixtures import FAKE_GITHUB_TOKEN, write_vulnerable_repo
from tests.fakes import FakeGitHub
from tests.integration.helpers import signup_and_login


def tarball_of(root: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(root, arcname="octo-repo-aaaaaaa")
    return buf.getvalue()


@pytest.fixture
def scanned(
    client: TestClient,
    db_session: Session,
    fake_github: FakeGitHub,
    settings: Settings,
    tmp_path: Path,
) -> str:
    """Alice creates a scan of the vulnerable repo; the worker runs the real tools."""
    fake_github.tarball = tarball_of(write_vulnerable_repo(tmp_path / "vuln"))
    csrf = signup_and_login(client, "alice@example.com")
    response = client.post(
        "/api/v1/scans",
        json={"repository_url": "https://github.com/octo/repo"},
        headers={"X-CSRF-Token": csrf},
    )
    scan_id = response.json()["id"]
    with GitHubClient(settings, transport=fake_github.transport()) as gh:
        scan_runner.run_scan(
            lambda: _NoClose(db_session), uuid.UUID(scan_id), github=gh, settings=settings
        )
    return scan_id


class _NoClose:
    def __init__(self, db: Session) -> None:
        self.db = db

    def __enter__(self) -> Session:
        return self.db

    def __exit__(self, *exc: object) -> None:
        return None


def test_real_scan_produces_findings_from_all_three_tools(
    client: TestClient, scanned: str, db_session: Session
) -> None:
    scan = client.get(f"/api/v1/scans/{scanned}").json()
    assert scan["status"] == "completed", scan["coverage"].get("analyzers")
    analyzers = scan["coverage"]["analyzers"]
    assert {k: v["status"] for k, v in analyzers.items()} == {
        "bandit": "ok",
        "gitleaks": "ok",
        "ruff": "ok",
    }
    assert all(v["version"] for v in analyzers.values())

    page = client.get(f"/api/v1/scans/{scanned}/findings?limit=200").json()
    tools = {f["tool"] for f in page["items"]}
    assert tools == {"bandit", "gitleaks", "ruff"}
    assert page["counts"]["category"].keys() >= {"security", "secret", "quality"}
    assert all(f["status"] == "open" for f in page["items"])


def test_secret_never_appears_in_any_api_response(client: TestClient, scanned: str) -> None:
    bodies = [
        client.get(f"/api/v1/scans/{scanned}").text,
        client.get(f"/api/v1/scans/{scanned}/findings?limit=200").text,
        client.get("/api/v1/scans").text,
    ]
    for item in client.get(f"/api/v1/scans/{scanned}/findings?limit=200").json()["items"]:
        bodies.append(client.get(f"/api/v1/scans/{scanned}/findings/{item['id']}").text)
    assert all(FAKE_GITHUB_TOKEN not in body for body in bodies)
    assert FAKE_GITHUB_TOKEN[:12] not in "".join(bodies)


def test_filters_by_severity_category_tool_and_search(client: TestClient, scanned: str) -> None:
    base = f"/api/v1/scans/{scanned}/findings"
    high = client.get(f"{base}?severity=high").json()
    assert high["items"] and all(f["severity"] == "high" for f in high["items"])

    both = client.get(f"{base}?severity=high&severity=medium").json()
    assert {f["severity"] for f in both["items"]} <= {"high", "medium"}

    secrets = client.get(f"{base}?category=secret").json()
    assert secrets["items"] and all(f["category"] == "secret" for f in secrets["items"])

    ruff = client.get(f"{base}?tool=ruff").json()
    assert ruff["items"] and all(f["tool"] == "ruff" for f in ruff["items"])

    search = client.get(f"{base}?q=B602").json()
    assert [f["rule_id"] for f in search["items"]] == ["B602"]

    # LIKE wildcards are escaped: "%" matches a literal percent sign only.
    assert client.get(f"{base}?q=%25").json()["total"] == 0


def test_results_are_ordered_by_severity(client: TestClient, scanned: str) -> None:
    order = ["critical", "high", "medium", "low", "info"]
    items = client.get(f"/api/v1/scans/{scanned}/findings?limit=200").json()["items"]
    ranks = [order.index(f["severity"]) for f in items]
    assert ranks == sorted(ranks)


def test_invalid_filter_values_are_rejected(client: TestClient, scanned: str) -> None:
    base = f"/api/v1/scans/{scanned}/findings"
    assert client.get(f"{base}?severity=urgent").status_code == 422
    assert client.get(f"{base}?tool=semgrep").status_code == 422
    assert client.get(f"{base}?limit=500").status_code == 422


def test_other_users_cannot_read_findings(app: FastAPI, client: TestClient, scanned: str) -> None:
    finding_id = client.get(f"/api/v1/scans/{scanned}/findings").json()["items"][0]["id"]
    with TestClient(app, base_url="https://testserver") as bob:
        signup_and_login(bob, "bob@example.com")
        assert bob.get(f"/api/v1/scans/{scanned}/findings").status_code == 404
        assert bob.get(f"/api/v1/scans/{scanned}/findings/{finding_id}").status_code == 404


def test_finding_must_belong_to_the_given_scan(client: TestClient, scanned: str) -> None:
    finding_id = client.get(f"/api/v1/scans/{scanned}/findings").json()["items"][0]["id"]
    other_scan = uuid.uuid4()
    assert client.get(f"/api/v1/scans/{other_scan}/findings/{finding_id}").status_code == 404


def test_job_row_has_tool_versions(db_session: Session, scanned: str) -> None:
    job = db_session.get(ScanJob, uuid.UUID(scanned))
    assert job is not None
    assert set(job.tool_versions) == {"bandit", "gitleaks", "ruff"}
