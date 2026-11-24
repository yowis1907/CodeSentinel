"""Scan creation, listing and ownership (FR-SCAN-1..5, T-WEB-1)."""

import uuid

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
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


def test_ai_review_request_is_rejected_when_not_configured(
    client: TestClient, settings: Settings
) -> None:
    assert not settings.ai_available
    csrf = signup_and_login(client, "alice@example.com")
    response = client.post(
        "/api/v1/scans",
        json={"repository_url": URL, "ai_review": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "ai_review_unavailable"


def test_ai_review_opt_in_is_recorded_and_rate_limited(
    app: FastAPI, client: TestClient, settings: Settings, fake_github: FakeGitHub
) -> None:
    from pydantic import SecretStr

    from app.core.config import get_settings

    configured = settings.model_copy(
        update={"anthropic_api_key": SecretStr("test-key"), "rate_limit_ai_review_user": "1/3600"}
    )
    app.dependency_overrides[get_settings] = lambda: configured
    csrf = signup_and_login(client, "alice@example.com")
    first = client.post(
        "/api/v1/scans",
        json={"repository_url": URL, "ai_review": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert first.status_code == 202
    assert first.json()["ai_review"] is True
    fake_github.commit_sha = "d" * 40
    second = client.post(
        "/api/v1/scans",
        json={"repository_url": URL, "ai_review": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert second.status_code == 429


def test_scan_defaults_to_no_ai_and_exposes_risk_block(client: TestClient) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    body = post_scan(client, csrf).json()
    assert body["ai_review"] is False
    assert body["risk"] == {
        "overall": None,
        "security": None,
        "secrets": None,
        "dependencies": None,
        "quality": None,
        "assessment": None,
        "model_version": None,
    }


def test_ai_review_endpoint_is_owner_only(app: FastAPI, client: TestClient) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    scan_id = post_scan(client, csrf).json()["id"]
    assert client.get(f"/api/v1/scans/{scan_id}/ai-review").status_code == 404  # none yet
    with TestClient(app, base_url="https://testserver") as bob:
        signup_and_login(bob, "bob@example.com")
        assert bob.get(f"/api/v1/scans/{scan_id}/ai-review").status_code == 404


def test_report_of_unfinished_scan_is_a_conflict(client: TestClient) -> None:
    csrf = signup_and_login(client, "alice@example.com")
    scan_id = post_scan(client, csrf).json()["id"]
    response = client.get(f"/api/v1/scans/{scan_id}/report")
    assert response.status_code == 409
    assert response.json()["detail"] == "scan_not_finished"
    assert client.get(f"/api/v1/scans/{uuid.uuid4()}/report").status_code == 404
    sarif = client.get(f"/api/v1/scans/{scan_id}/sarif")
    assert sarif.status_code == 409
    assert sarif.json() == {"detail": "scan_not_finished"}
    assert client.get("/api/v1/scans/invalid/sarif").status_code == 422


def test_downloads_share_budget_and_history_offset_is_bounded(
    client: TestClient, settings: Settings
) -> None:
    settings.rate_limit_download_user = "2/60"
    csrf = signup_and_login(client, "alice@example.com")
    scan_id = post_scan(client, csrf).json()["id"]
    base = f"/api/v1/scans/{scan_id}"
    assert client.get(f"{base}/report").status_code == 409
    assert client.get(f"{base}/sarif").status_code == 409
    throttled = client.get(f"{base}/sbom")
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) > 0
    assert client.get(f"{base}/findings/{uuid.uuid4()}/history?offset=100001").status_code == 422


def test_finding_updates_have_a_separate_budget(client: TestClient, settings: Settings) -> None:
    settings.rate_limit_finding_update_user = "1/60"
    csrf = signup_and_login(client, "alice@example.com")
    scan_id = post_scan(client, csrf).json()["id"]
    path = f"/api/v1/scans/{scan_id}/findings/{uuid.uuid4()}"
    body = {"status": "resolved", "reason": "Fixture"}
    headers = {"X-CSRF-Token": csrf}
    assert client.patch(path, json=body, headers=headers).status_code == 404
    assert client.patch(path, json=body, headers=headers).status_code == 429
