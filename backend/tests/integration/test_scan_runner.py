"""Worker pipeline end-to-end against PostgreSQL, with GitHub faked at the HTTP layer."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import AiResponse
from app.analyzers.base import Analyzer, AnalyzerContext, AnalyzerOutputError
from app.analyzers.isolated import result_path
from app.analyzers.models import (
    AnalyzerResult,
    AnalyzerStatus,
    Category,
    Confidence,
    NormalizedFinding,
    Severity,
)
from app.core.config import Settings
from app.db.base import utcnow
from app.ingestion.github import GitHubClient, RepoMetadata
from app.models.ai_review import AiReview
from app.models.finding import Finding, FindingStatusHistory, TrackedIssue
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User
from app.reporting.sarif import build_sarif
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


def run(
    db: Session,
    job: ScanJob,
    fake: FakeGitHub,
    settings: Settings,
    *,
    final_attempt: bool = True,
    analyzers: list[Analyzer] | None = None,
) -> None:
    # Ingestion tests use no analyzers; analyzer behavior is covered below and in
    # tests/analyzers with the real tools.
    with GitHubClient(settings, transport=fake.transport()) as gh:
        scan_runner.run_scan(
            factory(db),
            job.id,
            github=gh,
            settings=settings,
            final_attempt=final_attempt,
            analyzers=analyzers if analyzers is not None else [],
        )
    db.refresh(job)


class StaticAnalyzer(Analyzer):
    """Returns fixed findings, or fails, without running a tool."""

    def __init__(self, name: str, findings: list[NormalizedFinding], fail: bool = False) -> None:
        self.name = name
        self.executable = name
        self._findings = findings
        self._fail = fail

    def version(self, ctx: AnalyzerContext) -> str | None:
        return "1.0"

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        if self._fail:
            raise AnalyzerOutputError("boom")
        return [replace(f) for f in self._findings], 0


def nf(
    rule: str, severity: Severity = Severity.HIGH, path: str = "src/app.py"
) -> NormalizedFinding:
    return NormalizedFinding(
        category=Category.SECURITY,
        tool="static",
        rule_id=rule,
        severity=severity,
        confidence=Confidence.HIGH,
        title=f"{rule} title",
        description="d",
        file_path=path,
        line_start=1,
        evidence=f"code for {rule}",
    )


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


def test_analyzer_findings_are_persisted_deduplicated_and_summarized(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    a = StaticAnalyzer("alpha", [nf("R1"), nf("R2", Severity.LOW)])
    b = StaticAnalyzer("beta", [nf("R1")])  # identical finding -> same fingerprint
    run(db_session, job, fake_github, settings, analyzers=[a, b])

    assert job.status == ScanStatus.COMPLETED.value
    assert job.tool_versions == {"alpha": "1.0", "beta": "1.0"}
    assert job.coverage["analyzers"]["alpha"]["findings"] == 2
    rows = db_session.scalars(select(Finding).where(Finding.scan_job_id == job.id)).all()
    assert sorted(f.rule_id for f in rows) == ["R1", "R2"]
    assert job.coverage["findings"]["total"] == 2
    assert job.coverage["findings"]["by_severity"] == {"high": 1, "low": 1}
    r1 = next(f for f in rows if f.rule_id == "R1")
    assert r1.details.get("occurrences") == 2


def test_failed_analyzer_makes_scan_partial_but_keeps_other_results(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    ok = StaticAnalyzer("ok", [nf("R1")])
    broken = StaticAnalyzer("broken", [], fail=True)
    run(db_session, job, fake_github, settings, analyzers=[ok, broken])

    assert (job.status, job.error_code) == ("partial", "analyzer_failed")
    assert job.coverage["incomplete_analyzers"] == ["broken"]
    assert job.coverage["analyzers"]["broken"]["error"] == "invalid_output"
    assert db_session.scalars(select(Finding).where(Finding.scan_job_id == job.id)).all()


@pytest.mark.parametrize("status", ["resolved", "false_positive", "accepted_risk"])
def test_tracked_issue_status_on_rescan(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings, status: str
) -> None:
    analyzer = StaticAnalyzer("alpha", [nf("R1")])
    run(db_session, job, fake_github, settings, analyzers=[analyzer])
    issue = db_session.scalars(select(TrackedIssue)).one()
    issue.status, issue.status_reason = status, "test fixture"
    db_session.commit()

    second = scan_repo.create(
        db_session, user_id=job.user_id, repository_id=job.repository_id, commit_sha="b" * 40
    )
    db_session.commit()
    fake_github.commit_sha = "b" * 40
    run(db_session, second, fake_github, settings, analyzers=[analyzer])

    db_session.expire_all()  # the upsert is a Core statement; reload ORM objects
    issues = db_session.scalars(select(TrackedIssue)).all()
    assert len(issues) == 1
    assert issues[0].status == ("open" if status == "resolved" else status)
    assert issues[0].first_seen_scan_id == job.id
    assert issues[0].last_seen_scan_id == second.id
    assert len(db_session.scalars(select(Finding)).all()) == 2
    history = db_session.scalars(select(FindingStatusHistory)).all()
    results = build_sarif(db_session, second)["runs"][0]["results"]
    if status == "resolved":
        entry = history[0]
        assert len(history) == 1
        assert entry.tracked_issue_id == issue.id and entry.actor_user_id == job.user_id
        assert (entry.old_status, entry.new_status) == ("resolved", "open")
        assert entry.reason == f"Reappeared in scan {second.id}"
        assert len(results) == 1 and results[0]["ruleId"] == "static/R1"
        assert second.risk_score == job.risk_score and second.risk_score > 0
    else:
        assert not history
        assert not results
        assert second.risk_score == 0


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


@pytest.mark.parametrize("lost", [False, True])
def test_isolated_failure_cleans_workspace(
    db_session: Session,
    job: ScanJob,
    fake_github: FakeGitHub,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lost: bool,
) -> None:
    settings = settings.model_copy(
        update={"analyzer_mode": "isolated", "results_root": tmp_path / "results"}
    )
    settings.results_root.mkdir()
    with GitHubClient(settings, transport=fake_github.transport()) as github:
        assert scan_runner.ingest_isolated(
            factory(db_session), job.id, github, settings, final_attempt=True
        )

    workspace = settings.workspace_root / str(job.id)
    artifact = result_path(settings, job.id)
    assert workspace.is_dir()
    artifact.write_text("{", encoding="utf-8")

    if lost:
        job.started_at = utcnow() - timedelta(seconds=settings.scan_time_limit_s + 120)
        db_session.commit()
        assert scan_runner.fail_stale_scans(db_session, settings) == 1
        assert job.status == ScanStatus.FAILED.value
    else:
        monkeypatch.setattr(
            scan_runner.OsvScannerAnalyzer,
            "run",
            lambda _self, _ctx: AnalyzerResult("osv-scanner", AnalyzerStatus.OK),
        )
        scan_runner.finalize_isolated(factory(db_session), job.id, settings, None)
        assert job.status == ScanStatus.PARTIAL.value
    assert not workspace.exists()
    assert not artifact.exists()


def test_isolated_worker_reingests_legacy_progress(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    job.status = ScanStatus.RUNNING.value
    job.progress = 60
    db_session.commit()

    scan_runner.finalize_isolated(factory(db_session), job.id, settings, None)
    assert job.status == ScanStatus.RUNNING.value
    with GitHubClient(settings, transport=fake_github.transport()) as github:
        assert scan_runner.ingest_isolated(
            factory(db_session), job.id, github, settings, final_attempt=True
        )
    assert "extraction" in job.coverage
    assert fake_github.requests


class ArtifactAnalyzer(Analyzer):
    """Emits a dependency inventory and an SBOM, like OSV-Scanner and Syft."""

    name = executable = "artifacts"

    def version(self, ctx: AnalyzerContext) -> str | None:
        return "1.0"

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        vuln = {
            "osv_id": "GHSA-test-0001",
            "aliases": ["CVE-2099-0001"],
            "summary": "Test advisory",
            "severity": "high",
            "cvss_score": "8.1",
            "fixed_versions": ["2.10.1"],
            "next_safe_version": "2.10.1",
        }
        self.artifacts = {
            "dependencies": [
                {
                    "ecosystem": "PyPI",
                    "name": "jinja2",
                    "version": "2.10",
                    "purl": "pkg:pypi/jinja2@2.10",
                    "is_direct": True,
                    "is_pinned": True,
                    "manifest_path": "requirements.txt",
                    "licenses": ["BSD-3-Clause"],
                    "license_category": "permissive",
                    "vulnerabilities": [vuln, vuln],
                    "recommended_version": "2.10.1",
                },
                {
                    "ecosystem": "PyPI",
                    "name": "markupsafe",
                    "version": "1.0",
                    "purl": "pkg:pypi/markupsafe@1.0",
                    "is_direct": False,
                    "is_pinned": True,
                    "manifest_path": "poetry.lock",
                    "licenses": [],
                    "license_category": "unknown",
                    "vulnerabilities": [vuln],
                    "recommended_version": None,
                },
            ],
            "sbom": {
                "bomFormat": "CycloneDX",
                "specVersion": "1.7",
                "components": [
                    {"type": "library", "name": "jinja2", "purl": "pkg:pypi/jinja2@2.10"}
                ],
            },
        }
        return [], 0


def test_dependencies_advisories_and_sbom_are_persisted(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    from app.models.dependency import Dependency, DependencyVulnerability, SbomRecord, Vulnerability

    run(db_session, job, fake_github, settings, analyzers=[ArtifactAnalyzer()])
    assert job.status == ScanStatus.COMPLETED.value
    summary = job.coverage["dependencies"]
    assert summary["total"] == 2
    assert (summary["direct"], summary["transitive"], summary["vulnerable"]) == (1, 1, 2)
    assert summary["sbom"] == {"format": "cyclonedx-json", "components": 1}

    deps = db_session.scalars(select(Dependency).where(Dependency.scan_job_id == job.id)).all()
    assert {d.name: d.vulnerability_count for d in deps} == {"jinja2": 2, "markupsafe": 1}
    # The shared advisory is stored once; duplicate links within a package are collapsed.
    assert len(db_session.scalars(select(Vulnerability)).all()) == 1
    assert len(db_session.scalars(select(DependencyVulnerability)).all()) == 2

    record = db_session.scalars(select(SbomRecord).where(SbomRecord.scan_job_id == job.id)).one()
    component = record.content["components"][0]
    assert component["licenses"] == [{"license": {"name": "BSD-3-Clause"}}]
    assert len(record.sha256) == 64


def test_risk_scores_are_stored_with_their_explanation(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    run(db_session, job, fake_github, settings, analyzers=[StaticAnalyzer("alpha", [nf("R1")])])
    assert job.risk_score is not None and float(job.risk_score) > 0
    assert float(job.security_score or 0) > 0
    risk = job.coverage["risk"]
    assert risk["model_version"] == 1
    assert risk["assessment"] == "issues_detected"
    assert risk["counted_findings"] == 1


def test_false_positive_marked_earlier_lowers_the_next_score(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    analyzer = StaticAnalyzer("alpha", [nf("R1")])
    run(db_session, job, fake_github, settings, analyzers=[analyzer])
    first = float(job.risk_score or 0)
    db_session.scalars(select(TrackedIssue)).one().status = "false_positive"
    db_session.commit()

    second = scan_repo.create(
        db_session, user_id=job.user_id, repository_id=job.repository_id, commit_sha="c" * 40
    )
    db_session.commit()
    fake_github.commit_sha = "c" * 40
    run(db_session, second, fake_github, settings, analyzers=[analyzer])
    assert first > 0
    assert float(second.risk_score or 0) == 0.0
    assert second.coverage["risk"]["excluded_findings"] == {"status_false_positive": 1}


class FakeAi:
    def __init__(self, reply: dict[str, object]) -> None:
        self.reply = reply
        self.calls = 0

    def review(self, *, system: str, user: str) -> AiResponse:
        self.calls += 1
        return AiResponse(json.dumps(self.reply), "end_turn", "fake-model", 10, 5)


def test_ai_review_is_stored_separately_and_never_scored(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    job.ai_enabled = True
    db_session.commit()
    finding = nf("R1", path="src/app.py")
    reply = {
        "summary": "Summary.",
        "finding_reviews": [
            {
                "ref": "F1",
                "explanation": "e",
                "false_positive_likelihood": "medium",
                "suggested_fix": "f",
            }
        ],
        "observations": [
            {
                "file_path": "src/app.py",
                "line": 2,
                "category": "security",
                "title": "Possible issue",
                "description": "d",
            }
        ],
    }
    ai = FakeAi(reply)
    with GitHubClient(settings, transport=fake_github.transport()) as gh:
        scan_runner.run_scan(
            factory(db_session),
            job.id,
            github=gh,
            settings=settings,
            analyzers=[StaticAnalyzer("alpha", [finding])],
            ai_client=ai,
        )
    db_session.refresh(job)

    assert ai.calls == 1
    review = db_session.scalars(select(AiReview).where(AiReview.scan_job_id == job.id)).one()
    assert (review.status, review.model, review.findings_sent) == ("ok", "fake-model", 1)
    scanner_finding = db_session.scalars(
        select(Finding).where(Finding.scan_job_id == job.id, Finding.source == "scanner")
    ).one()
    assert review.reviews[0]["finding_id"] == str(scanner_finding.id)
    ai_finding = db_session.scalars(
        select(Finding).where(Finding.scan_job_id == job.id, Finding.source == "ai")
    ).one()
    assert ai_finding.tool == "ai-review" and ai_finding.confidence == "low"
    # The AI observation is persisted but excluded from the score.
    assert job.coverage["risk"]["excluded_findings"] == {"ai_suggestion": 1}
    assert job.coverage["ai_review"]["status"] == "ok"
    assert job.status == "completed"


def test_ai_failure_never_fails_the_scan(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    class Broken:
        def review(self, *, system: str, user: str) -> AiResponse:
            raise RuntimeError("boom")

    job.ai_enabled = True
    db_session.commit()
    with GitHubClient(settings, transport=fake_github.transport()) as gh:
        scan_runner.run_scan(
            factory(db_session),
            job.id,
            github=gh,
            settings=settings,
            analyzers=[StaticAnalyzer("alpha", [nf("R1")])],
            ai_client=Broken(),
        )
    db_session.refresh(job)
    assert job.status == "completed"
    assert job.coverage["ai_review"]["status"] == "error"


def test_ai_not_requested_means_no_call(
    db_session: Session, job: ScanJob, fake_github: FakeGitHub, settings: Settings
) -> None:
    ai = FakeAi({})
    with GitHubClient(settings, transport=fake_github.transport()) as gh:
        scan_runner.run_scan(
            factory(db_session),
            job.id,
            github=gh,
            settings=settings,
            analyzers=[StaticAnalyzer("alpha", [nf("R1")])],
            ai_client=ai,
        )
    db_session.refresh(job)
    assert ai.calls == 0
    assert "ai_review" not in job.coverage
