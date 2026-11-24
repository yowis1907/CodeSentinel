"""Findings, dependencies and SBOM APIs: real analyzers end-to-end, filters,
ownership, no secret leakage. OSV-Scanner needs network access."""

import io
import tarfile
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.github import GitHubClient
from app.models.finding import FindingStatusHistory
from app.models.scan_job import ScanJob
from app.services import scan_runner
from tests.analyzers.fixtures import FAKE_GITHUB_TOKEN, write_vulnerable_repo
from tests.fakes import FakeGitHub
from tests.integration.helpers import signup_and_login

pytestmark = pytest.mark.network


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


def test_real_scan_produces_findings_from_all_tools(
    client: TestClient, scanned: str, db_session: Session
) -> None:
    scan = client.get(f"/api/v1/scans/{scanned}").json()
    assert scan["status"] == "completed", scan["coverage"].get("analyzers")
    analyzers = scan["coverage"]["analyzers"]
    assert {k: v["status"] for k, v in analyzers.items()} == {
        "bandit": "ok",
        "gitleaks": "ok",
        "ruff": "ok",
        "osv-scanner": "ok",
        "syft": "ok",
    }
    assert all(v["version"] for v in analyzers.values())

    page = client.get(f"/api/v1/scans/{scanned}/findings?limit=200").json()
    tools = {f["tool"] for f in page["items"]}
    assert tools == {"bandit", "gitleaks", "ruff", "osv-scanner"}
    assert page["counts"]["category"].keys() >= {"security", "secret", "quality", "dependency"}
    assert all(f["status"] == "open" for f in page["items"])
    deps = scan["coverage"]["dependencies"]
    assert deps["total"] >= 1 and deps["vulnerable"] >= 1
    assert deps["sbom"]["format"] == "cyclonedx-json"


def test_dependencies_endpoint_and_filters(client: TestClient, scanned: str) -> None:
    base = f"/api/v1/scans/{scanned}/dependencies"
    page = client.get(base).json()
    jinja = next(d for d in page["items"] if d["name"] == "jinja2")
    assert jinja["version"] in ("2.10", "2.10.0")  # OSV-Scanner normalizes versions
    assert jinja["is_direct"] is True and jinja["is_pinned"] is True
    assert jinja["vulnerabilities"]
    assert all(v["osv_id"] for v in jinja["vulnerabilities"])
    assert jinja["recommended_version"]

    vulnerable = client.get(f"{base}?vulnerable=true").json()["items"]
    assert vulnerable and all(d["vulnerabilities"] for d in vulnerable)
    assert client.get(f"{base}?q=jinja").json()["total"] == 1
    assert client.get(f"{base}?license_category=bogus").status_code == 422


def test_sbom_download(client: TestClient, scanned: str) -> None:
    response = client.get(f"/api/v1/scans/{scanned}/sbom")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.cyclonedx+json")
    assert "attachment" in response.headers["content-disposition"]
    assert len(response.headers["x-content-sha256"]) == 64
    sbom = response.json()
    assert sbom["bomFormat"] == "CycloneDX"
    assert any(c.get("name") == "jinja2" for c in sbom["components"])
    assert FAKE_GITHUB_TOKEN not in response.text


def test_other_users_cannot_read_dependencies_or_sbom(
    app: FastAPI, client: TestClient, scanned: str
) -> None:
    with TestClient(app, base_url="https://testserver") as bob:
        signup_and_login(bob, "bob@example.com")
        assert bob.get(f"/api/v1/scans/{scanned}/dependencies").status_code == 404
        assert bob.get(f"/api/v1/scans/{scanned}/sbom").status_code == 404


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
    assert set(job.tool_versions) == {"bandit", "gitleaks", "ruff", "osv-scanner", "syft"}


def test_json_report_download_is_complete_and_redacted(client: TestClient, scanned: str) -> None:
    response = client.get(f"/api/v1/scans/{scanned}/report")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "attachment" in response.headers["content-disposition"]
    assert FAKE_GITHUB_TOKEN not in response.text
    report = response.json()
    assert report["report"]["format"] == "codesentinel-scan-report"
    assert (
        report["repository"]["commit"]
        == client.get(f"/api/v1/scans/{scanned}").json()["commit_sha"]
    )
    assert set(report["scan"]["tool_versions"]) >= {"bandit", "gitleaks", "ruff"}
    assert report["risk"]["assessment"] == "issues_detected"
    assert report["findings"] and report["dependencies"]
    assert report["limitations"]
    order = ["critical", "high", "medium", "low", "info"]
    ranks = [order.index(f["severity"]) for f in report["findings"]]
    assert ranks == sorted(ranks)


def test_json_report_is_deterministic_apart_from_timestamp(
    client: TestClient, scanned: str
) -> None:
    first = client.get(f"/api/v1/scans/{scanned}/report").json()
    second = client.get(f"/api/v1/scans/{scanned}/report").json()
    first["report"].pop("generated_at")
    second["report"].pop("generated_at")
    assert first == second


def test_json_report_is_owner_only(app: FastAPI, client: TestClient, scanned: str) -> None:
    with TestClient(app, base_url="https://testserver") as bob:
        signup_and_login(bob, "bob@example.com")
        assert bob.get(f"/api/v1/scans/{scanned}/report").status_code == 404


def test_finding_status_and_sarif(
    app: FastAPI, client: TestClient, scanned: str, db_session: Session
) -> None:
    base = f"/api/v1/scans/{scanned}"
    finding = client.get(f"{base}/findings").json()["items"][0]
    path = f"{base}/findings/{finding['id']}"
    body = {"status": "false_positive", "reason": "Reviewed fixture"}
    assert client.get(f"{path}/history").json() == []
    assert client.patch(path, json=body).status_code == 403
    with TestClient(app, base_url="https://testserver") as bob:
        csrf = signup_and_login(bob, "bob@example.com")
        assert bob.patch(path, json=body, headers={"X-CSRF-Token": csrf}).status_code == 404
        assert bob.get(f"{base}/sarif").status_code == 404
        assert bob.get(f"{path}/history").status_code == 404

    csrf = client.cookies["cs_csrf"]
    headers = {"X-CSRF-Token": csrf}
    assert client.patch(path, json={**body, "reason": " "}, headers=headers).status_code == 422
    before = client.get(f"{base}/sarif")
    assert before.status_code == 200
    assert before.headers["content-type"] == "application/sarif+json"
    assert before.json()["version"] == "2.1.0"
    assert FAKE_GITHUB_TOKEN not in before.text
    assert client.patch(path, json=body, headers=headers).json()["status"] == "false_positive"
    assert client.get(path).json()["status"] == "false_positive"
    after = client.get(f"{base}/sarif").json()
    assert len(after["runs"][0]["results"]) == len(before.json()["runs"][0]["results"]) - 1
    reopened = client.patch(path, json={**body, "status": "open"}, headers=headers)
    assert reopened.status_code == 200
    assert client.get(f"{base}/sarif").json() == before.json()
    assert client.patch(path, json={**body, "status": "open"}, headers=headers).status_code == 200
    history = db_session.scalars(
        select(FindingStatusHistory).where(
            FindingStatusHistory.tracked_issue_id == uuid.UUID(finding["tracked_issue_id"])
        )
    ).all()
    assert {(row.old_status, row.new_status, row.reason) for row in history} == {
        ("open", "false_positive", "Reviewed fixture"),
        ("false_positive", "open", "Reviewed fixture"),
    }
    assert len(history) == 2
    response = client.get(f"{path}/history")
    assert response.status_code == 200
    entries = response.json()
    assert [(e["old_status"], e["new_status"], e["reason"]) for e in entries] == [
        ("false_positive", "open", "Reviewed fixture"),
        ("open", "false_positive", "Reviewed fixture"),
    ]
    assert entries[0]["created_at"]
    assert client.get(f"{path}/history?limit=1&offset=1").json() == entries[1:]
    assert client.get(f"{path}/history?limit=101").status_code == 422
    assert (
        client.get(f"/api/v1/scans/{uuid.uuid4()}/findings/{finding['id']}/history").status_code
        == 404
    )
