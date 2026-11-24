"""Worker pipeline end-to-end against PostgreSQL, with GitHub faked at the HTTP layer."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import utcnow
from app.ingestion.github import GitHubClient, RepoMetadata
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User
from app.repositories import repos as repo_repo
from app.repositories import scans as scan_repo
from app.services import scan_runner
from tests.fakes import SHA, FakeGitHub, TarEntry, make_tarball


@pytest.fixture
def job(db_session: Session) -> ScanJob:
    user = User(email="worker@example.com", password_hash="x")
    db_session.add(user)
    db_session.flush()
    repo = repo_repo.upsert_from_metadata(
        db_session,
        RepoMetadata(
            github_id=4242,
            owner="octo",
            name="repo",
            default_branch="main",
            is_private=False,
            size_kb=1,
            commit_sha=SHA,
        ),
    )
    job = scan_repo.create(db_session, user_id=user.id, repository_id=repo.id, commit_sha=SHA)
    db_session.commit()
    return job


def factory(db: Session) -> Callable[[], AbstractContextManager[Session]]:
    return lambda: nullcontext(db)


def run(db: Session, job: ScanJob, fake: FakeGitHub, settings: Settings, **kw: bool) -> None:
    with GitHubClient(settings, transport=fake.transport()) as gh:
        scan_runner.run_scan(factory(db), job.id, github=gh, settings=settings, **kw)
    db.refresh(job)


def test_successful_scan_records_coverage_and_cleans_workspace(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    run(db_session, job, fake_github, settings)

    assert job.status == ScanStatus.COMPLETED.value
    assert job.progress == 100
    assert job.error_code is None
    assert job.started_at is not None and job.finished_at is not None
    inventory = job.coverage["inventory"]
    assert inventory["languages"]["Python"] == 1
    assert inventory["analyzable_files"] == 1
    assert "python" in inventory["project_types"]
    assert job.coverage["extraction"]["skipped"] == {"excluded_directory": 1}
    assert job.coverage["analyzers"] == {}
    # Repository content is deleted after the job (data retention).
    assert not (settings.workspace_root / str(job.id)).exists()


def test_malicious_archive_fails_scan_safely(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    fake_github.tarball = make_tarball([TarEntry("a/../../../evil.txt", b"x")])
    run(db_session, job, fake_github, settings)
    assert (job.status, job.error_code) == ("failed", "unsafe_archive_path")
    assert not (settings.workspace_root / str(job.id)).exists()


def test_download_too_large_fails_scan(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    small = settings.model_copy(update={"max_download_bytes": 10})
    run(db_session, job, fake_github, small)
    assert (job.status, job.error_code) == ("failed", "download_too_large")


def test_transient_error_requeues_when_retries_remain(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    fake_github.download_status = 503
    with pytest.raises(scan_runner.RetryScanError):
        run(db_session, job, fake_github, settings, final_attempt=False)
    db_session.refresh(job)
    assert job.status == ScanStatus.QUEUED.value


def test_transient_error_fails_on_final_attempt(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    fake_github.download_status = 503
    run(db_session, job, fake_github, settings, final_attempt=True)
    assert (job.status, job.error_code) == ("failed", "upstream_unavailable")


def test_finished_job_is_not_rerun(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    run(db_session, job, fake_github, settings)
    first_finish = job.finished_at
    fake_github.requests.clear()
    run(db_session, job, fake_github, settings)
    assert fake_github.requests == []
    assert job.finished_at == first_finish


def test_reaper_fails_stuck_running_and_stale_queued_jobs(
    db_session: Session, job: ScanJob, settings: Settings
) -> None:
    job.status = ScanStatus.RUNNING.value
    job.started_at = utcnow() - timedelta(seconds=settings.scan_time_limit_s + 120)
    db_session.commit()

    assert scan_runner.fail_stale_scans(db_session, settings) == 1
    db_session.refresh(job)
    assert (job.status, job.error_code) == ("failed", "worker_lost")


def test_reaper_leaves_healthy_jobs_alone(
    db_session: Session, job: ScanJob, settings: Settings
) -> None:
    assert scan_runner.fail_stale_scans(db_session, settings) == 0
    db_session.refresh(job)
    assert job.status == ScanStatus.QUEUED.value
