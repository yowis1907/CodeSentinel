"""Scan creation, listing and ownership (FR-SCAN-1..5, T-WEB-1)."""

import uuid

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.models.scan_job import ScanJob
from tests.fakes import SHA, FakeGitHub, RecordingDispatcher
from tests.integration.helpers import signup_and_login

URL = "https://github.com/octo/repo"


def post_scan(client: TestClient, csrf: str, url: str = URL) -> httpx.Response:
    return client.post(
        "/api/v1/scans", json={"repository_url": url}, headers={"X-CSRF-Token": csrf}
    )


def test_create_scan_queues_job_and_dispatches_after_commit(
    client: TestClient, db_session: Session, dispatcher: RecordingDispatcher
) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    response = post_scan(client, csrf)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["commit_sha"] == SHA
    assert body["repository"]["url"] == URL

    job = db_session.get(ScanJob, uuid.UUID(body["id"]))
    assert job is not None
    assert dispatcher.dispatched == [job.id]
    repo = db_session.scalars(select(Repository)).one()
    assert (repo.github_id, repo.owner, repo.name) == (4242, "octo", "repo")


def test_create_scan_requires_csrf(client: TestClient) -> None:
    signup_and_login(client, "alice@example.com")
    response = client.post("/api/v1/scans", json={"repository_url": URL})
    assert response.status_code == 403


def test_create_scan_requires_login(client: TestClient) -> None:
    assert client.post("/api/v1/scans", json={"repository_url": URL}).status_code == 401


def test_invalid_url_is_rejected_without_contacting_github(
    client: TestClient, fake_github: FakeGitHub
) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    response = post_scan(client, csrf, "https://169.254.169.254/latest/meta-data")
    assert response.status_code == 422
    assert response.json()["detail"] == "invalid_url"
    assert fake_github.requests == []


def test_private_repository_is_rejected(client: TestClient, fake_github: FakeGitHub) -> None:
    fake_github.private = True
    csrf = signup_and_login(client, "alice@example.com")
    response = post_scan(client, csrf)
    assert response.status_code == 422
    assert response.json()["detail"] == "repository_not_public"


def test_duplicate_active_scan_of_same_commit_is_rejected(client: TestClient) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    assert post_scan(client, csrf).status_code == 202
    response = post_scan(client, csrf)
    assert response.status_code == 409
    assert response.json()["detail"] == "scan_already_active"


def test_active_scan_cap_per_user(client: TestClient, fake_github: FakeGitHub) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    for i in range(2):
        fake_github.commit_sha = f"{i}" * 40
        assert post_scan(client, csrf).status_code == 202
    fake_github.commit_sha = "c" * 40
    response = post_scan(client, csrf)
    assert response.status_code == 429


def test_github_outage_returns_503(client: TestClient, fake_github: FakeGitHub) -> None:
    fake_github.metadata_status = 502
    csrf = signup_and_login(client, "alice@example.com")
    assert post_scan(client, csrf).status_code == 503


def test_broker_failure_marks_job_failed(
    app: FastAPI, client: TestClient, db_session: Session
) -> None:
    from app.api.deps import get_scan_dispatcher

    app.dependency_overrides[get_scan_dispatcher] = lambda: RecordingDispatcher(fail=True)
    csrf = signup_and_login(client, "alice@example.com")
    assert post_scan(client, csrf).status_code == 503
    job = db_session.scalars(select(ScanJob)).one()
    assert (job.status, job.error_code) == ("failed", "queue_unavailable")


def test_users_only_see_their_own_scans(client: TestClient, app: FastAPI) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    alice_scan = post_scan(client, csrf).json()["id"]

    with TestClient(app, base_url="https://testserver") as bob:
        signup_and_login(bob, "bob@example.com")
        assert bob.get(f"/api/v1/scans/{alice_scan}").status_code == 404
        listing = bob.get("/api/v1/scans").json()
        assert listing["total"] == 0
        assert listing["items"] == []

    assert client.get(f"/api/v1/scans/{alice_scan}").status_code == 200
    assert client.get("/api/v1/scans").json()["total"] == 1


def test_unknown_and_malformed_scan_ids(client: TestClient) -> None:
    signup_and_login(client, "alice@example.com")
    assert client.get(f"/api/v1/scans/{uuid.uuid4()}").status_code == 404
    assert client.get("/api/v1/scans/not-a-uuid").status_code == 422


def test_list_pagination_bounds(client: TestClient) -> None:
    signup_and_login(client, "alice@example.com")
    assert client.get("/api/v1/scans?limit=1000").status_code == 422
    assert client.get("/api/v1/scans?offset=-1").status_code == 422
