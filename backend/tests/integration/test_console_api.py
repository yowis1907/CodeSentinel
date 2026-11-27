"""Console data APIs: overview, scan list query, finding sort/groups, dependency summary.

Rows are seeded directly so the tests are fast and need no scanners or network.
"""

import itertools
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dependency import Dependency
from app.models.finding import Finding, TrackedIssue
from app.models.repository import Repository
from app.models.scan_job import ScanJob
from app.models.user import User
from tests.integration.helpers import signup_and_login

T0 = datetime(2026, 11, 1, tzinfo=UTC)
_ids = itertools.count(1000)


@dataclass
class Seeder:
    db: Session
    user_id: uuid.UUID

    def repo(self, owner: str, name: str) -> Repository:
        repo = Repository(github_id=next(_ids), owner=owner, name=name, default_branch="main")
        self.db.add(repo)
        self.db.flush()
        return repo

    def scan(
        self, repo: Repository, *, day: int, status: str = "completed", risk: str | None = None
    ) -> ScanJob:
        job = ScanJob(
            user_id=self.user_id,
            repository_id=repo.id,
            commit_sha=f"{next(_ids):040x}",
            status=status,
            progress=100 if status in ("completed", "partial") else 10,
            risk_score=Decimal(risk) if risk is not None else None,
            coverage={"risk": {"assessment": "issues_found"}} if risk else {},
        )
        self.db.add(job)
        self.db.flush()
        job.created_at = T0 + timedelta(days=day)
        self.db.flush()
        return job

    def finding(
        self,
        job: ScanJob,
        *,
        severity: str,
        path: str = "app.py",
        rule: str = "B105",
        tool: str = "bandit",
        category: str = "security",
        status: str = "open",
        source: str = "scanner",
        title: str = "Finding",
    ) -> Finding:
        issue = TrackedIssue(
            user_id=self.user_id,
            repository_id=job.repository_id,
            fingerprint=f"{next(_ids):064x}",
            status=status,
            first_seen_scan_id=job.id,
            last_seen_scan_id=job.id,
        )
        self.db.add(issue)
        self.db.flush()
        finding = Finding(
            scan_job_id=job.id,
            tracked_issue_id=issue.id,
            category=category,
            source=source,
            tool=tool,
            rule_id=rule,
            severity=severity,
            confidence="medium",
            title=title,
            description="d",
            file_path=path,
            line_start=1,
        )
        self.db.add(finding)
        self.db.flush()
        return finding


def _seeder(client: TestClient, db: Session, email: str) -> Seeder:
    signup_and_login(client, email)
    user = db.scalars(select(User).where(User.email == email)).one()
    return Seeder(db, user.id)


@pytest.fixture
def alice(client: TestClient, db_session: Session) -> Seeder:
    return _seeder(client, db_session, "alice@example.com")


# --- overview ------------------------------------------------------------------


def test_overview_reports_totals_trends_and_current_exposure(
    client: TestClient, alice: Seeder
) -> None:
    api = alice.repo("octo", "api")
    old = alice.scan(api, day=1, risk="70")
    alice.finding(old, severity="critical")  # superseded by the newer scan
    mid = alice.scan(api, day=2, status="failed")
    latest = alice.scan(api, day=3, risk="40")
    alice.finding(latest, severity="high", category="secret", tool="gitleaks")
    alice.finding(latest, severity="low")
    alice.finding(latest, severity="medium", status="false_positive")  # not open
    alice.finding(latest, severity="info", source="ai")  # not a scanner finding
    web = alice.repo("octo", "web")
    alice.scan(web, day=4, status="running")

    body = client.get("/api/v1/overview").json()

    assert body["scans"] == {
        "total": 4,
        "active": 1,
        "by_status": {"completed": 2, "failed": 1, "running": 1},
    }
    assert body["repositories_total"] == 2
    web_out, api_out = body["repositories"]  # most recently scanned first
    assert (web_out["name"], web_out["latest_scan"]["status"]) == ("web", "running")
    assert web_out["risk_history"] == []
    assert api_out["scan_count"] == 3
    assert api_out["latest_scan"]["id"] == str(latest.id)
    assert api_out["latest_scan"]["assessment"] == "issues_found"
    assert [p["risk"] for p in api_out["risk_history"]] == [70.0, 40.0]  # oldest first
    assert str(mid.id) not in {p["scan_id"] for p in api_out["risk_history"]}
    assert body["exposure"] == {
        "open_findings": 2,
        "by_severity": {"high": 1, "low": 1},
        "by_category": {"secret": 1, "security": 1},
        "repositories_considered": 1,
    }


def test_overview_history_and_repository_limits(client: TestClient, alice: Seeder) -> None:
    for i in range(3):
        repo = alice.repo("octo", f"r{i}")
        for day in range(4):
            alice.scan(repo, day=i * 10 + day, risk=str(day * 10))

    body = client.get("/api/v1/overview?repositories=2&history=2").json()

    assert body["repositories_total"] == 3
    assert [r["name"] for r in body["repositories"]] == ["r2", "r1"]
    assert [p["risk"] for p in body["repositories"][0]["risk_history"]] == [20.0, 30.0]
    assert client.get("/api/v1/overview?history=1").status_code == 422
    assert client.get("/api/v1/overview?repositories=51").status_code == 422


def test_overview_is_owner_scoped(
    client: TestClient, app: FastAPI, alice: Seeder, db_session: Session
) -> None:
    alice.finding(alice.scan(alice.repo("octo", "api"), day=1, risk="50"), severity="high")
    with TestClient(app, base_url="https://testserver") as bob:
        _seeder(bob, db_session, "bob@example.com")
        body = bob.get("/api/v1/overview").json()
    assert body["scans"]["total"] == 0
    assert body["repositories"] == []
    assert body["exposure"]["open_findings"] == 0


def test_overview_requires_login(client: TestClient) -> None:
    assert client.get("/api/v1/overview").status_code == 401


# --- scan list query -----------------------------------------------------------


def test_scan_list_search_status_and_sort(client: TestClient, alice: Seeder) -> None:
    api, web = alice.repo("octo", "api"), alice.repo("acme", "web_app")
    low = alice.scan(api, day=1, risk="10")
    high = alice.scan(api, day=2, risk="90")
    failed = alice.scan(web, day=3, status="failed")

    def ids(query: str) -> list[str]:
        response = client.get(f"/api/v1/scans?{query}")
        assert response.status_code == 200, response.text
        return [item["id"] for item in response.json()["items"]]

    assert ids("") == [str(failed.id), str(high.id), str(low.id)]
    assert ids("sort=oldest") == [str(low.id), str(high.id), str(failed.id)]
    # Unscored scans sort last in both directions.
    assert ids("sort=risk_desc") == [str(high.id), str(low.id), str(failed.id)]
    assert ids("sort=risk_asc") == [str(low.id), str(high.id), str(failed.id)]
    assert ids("status=failed") == [str(failed.id)]
    assert ids("status=completed&status=failed&q=octo/a") == [str(high.id), str(low.id)]
    # LIKE wildcards are literal: "_" only matches an underscore.
    assert ids("q=web_") == [str(failed.id)]
    assert ids("q=b%25") == []
    assert client.get("/api/v1/scans?q=x").json()["total"] == 0


def test_scan_list_rejects_bad_query_values(client: TestClient, alice: Seeder) -> None:
    for query in ("sort=random", "status=done", "q=", f"q={'a' * 141}"):
        assert client.get(f"/api/v1/scans?{query}").status_code == 422, query


# --- findings ------------------------------------------------------------------


@pytest.fixture
def findings_scan(alice: Seeder) -> ScanJob:
    job = alice.scan(alice.repo("octo", "api"), day=1, risk="50")
    alice.finding(job, severity="low", path="b.py", rule="R2", tool="ruff", category="quality")
    alice.finding(job, severity="high", path="a.py", rule="B105", title="Zeta")
    alice.finding(job, severity="medium", path="a.py", rule="B105", status="resolved")
    alice.finding(job, severity="critical", path="c.py", rule="G1", tool="gitleaks", title="A")
    return job


def _rules(client: TestClient, job: ScanJob, query: str) -> list[tuple[str, str]]:
    response = client.get(f"/api/v1/scans/{job.id}/findings?{query}")
    assert response.status_code == 200, response.text
    return [(f["file_path"], f["severity"]) for f in response.json()["items"]]


def test_findings_sort_and_exact_filters(client: TestClient, findings_scan: ScanJob) -> None:
    job = findings_scan
    assert _rules(client, job, "") == [
        ("c.py", "critical"),
        ("a.py", "high"),
        ("a.py", "medium"),
        ("b.py", "low"),
    ]
    assert _rules(client, job, "sort=file") == [
        ("a.py", "high"),
        ("a.py", "medium"),
        ("b.py", "low"),
        ("c.py", "critical"),
    ]
    assert _rules(client, job, "sort=tool")[0] == ("a.py", "high")  # bandit first
    assert _rules(client, job, "sort=title")[0] == ("c.py", "critical")  # "A"
    assert _rules(client, job, "status=resolved") == [("a.py", "medium")]
    assert _rules(client, job, "status=open&file=a.py") == [("a.py", "high")]
    assert _rules(client, job, "rule=B105&sort=severity") == [("a.py", "high"), ("a.py", "medium")]
    # Exact match: no partial paths.
    assert _rules(client, job, "file=a") == []


def test_findings_groups_cover_all_pages(client: TestClient, findings_scan: ScanJob) -> None:
    url = f"/api/v1/scans/{findings_scan.id}/findings/groups"
    body = client.get(f"{url}?by=file").json()
    assert body["by"] == "file"
    assert body["total"] == 3
    assert body["items"] == [
        {"key": "c.py", "count": 1, "max_severity": "critical"},
        {"key": "a.py", "count": 2, "max_severity": "high"},
        {"key": "b.py", "count": 1, "max_severity": "low"},
    ]
    filtered = client.get(f"{url}?by=rule&status=open&limit=1").json()
    assert filtered["total"] == 3
    assert filtered["items"] == [{"key": "G1", "count": 1, "max_severity": "critical"}]
    tools = client.get(f"{url}?by=tool&severity=high&severity=medium").json()
    assert tools["items"] == [{"key": "bandit", "count": 2, "max_severity": "high"}]


def test_findings_query_validation(client: TestClient, findings_scan: ScanJob) -> None:
    base = f"/api/v1/scans/{findings_scan.id}/findings"
    for url in (
        f"{base}?sort=random",
        f"{base}?status=closed",
        f"{base}?file=",
        f"{base}?rule={'x' * 101}",
        f"{base}/groups",
        f"{base}/groups?by=severity",
        f"{base}/groups?by=file&limit=501",
    ):
        assert client.get(url).status_code == 422, url


def test_findings_groups_are_owner_scoped(
    client: TestClient, app: FastAPI, findings_scan: ScanJob, db_session: Session
) -> None:
    with TestClient(app, base_url="https://testserver") as bob:
        _seeder(bob, db_session, "bob@example.com")
        url = f"/api/v1/scans/{findings_scan.id}/findings"
        assert bob.get(f"{url}/groups?by=file").status_code == 404
        assert bob.get(f"{url}?sort=file&status=open").status_code == 404
    assert client.get(f"/api/v1/scans/{uuid.uuid4()}/findings/groups?by=file").status_code == 404


# --- dependencies --------------------------------------------------------------


def test_dependency_summary_ignores_filters_and_paging(
    client: TestClient, alice: Seeder, db_session: Session
) -> None:
    job = alice.scan(alice.repo("octo", "api"), day=1, risk="10")
    for name, pinned, direct, vulns in (
        ("a", True, True, 2),
        ("b", False, True, 0),
        ("c", False, False, 1),
        ("d", True, None, 0),
    ):
        db_session.add(
            Dependency(
                scan_job_id=job.id,
                ecosystem="PyPI",
                name=name,
                is_pinned=pinned,
                is_direct=direct,
                manifest_path="requirements.txt",
                license_category="unknown",
                vulnerability_count=vulns,
            )
        )
    db_session.flush()

    body = client.get(f"/api/v1/scans/{job.id}/dependencies?vulnerable=true&limit=1").json()

    assert body["total"] == 2
    assert len(body["items"]) == 1
    assert body["summary"] == {"total": 4, "vulnerable": 2, "unpinned": 2, "direct": 2}
