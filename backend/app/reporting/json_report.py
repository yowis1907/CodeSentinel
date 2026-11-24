"""JSON scan report (FR-REP-1).

Built only from stored, already-redacted data; text fields get one more
redaction pass as defense in depth (T-SEC-4). The body is deterministic for a
given scan except ``generated_at``: findings and dependencies are sorted.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.redaction import redact_text
from app.db.base import utcnow
from app.models.ai_review import AiReview
from app.models.dependency import Dependency, DependencyVulnerability, Vulnerability
from app.models.finding import Finding, TrackedIssue
from app.models.scan_job import ScanJob

REPORT_FORMAT_VERSION = 1
_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}

LIMITATIONS = [
    "Static analysis has false negatives and false positives; "
    "a low score is not proof of security.",
    "Only the scanned commit's files are analyzed; git history is not scanned for secrets.",
    "Security and quality rules cover Python; secret detection covers all text files.",
    "Dependency results for unpinned requirements assume the lowest matching version.",
    "AI suggestions (source 'ai') are unverified and excluded from the risk score.",
    "License categories are an automated classification, not legal advice.",
]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _num(value: Any) -> float | None:
    return float(value) if value is not None else None


def _finding(f: Finding, status: str) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "status": status,
        "source": f.source,
        "category": f.category,
        "tool": f.tool,
        "rule_id": f.rule_id,
        "severity": f.severity,
        "confidence": f.confidence,
        "title": redact_text(f.title),
        "description": redact_text(f.description),
        "remediation": redact_text(f.remediation),
        "location": {"file": f.file_path, "line_start": f.line_start, "line_end": f.line_end},
        "evidence": redact_text(f.evidence_redacted),
        "cwe": f.cwe,
        "details": f.details,
    }


def build_json_report(db: Session, job: ScanJob) -> dict[str, Any]:
    finding_rows = db.execute(
        select(Finding, TrackedIssue.status)
        .join(TrackedIssue, TrackedIssue.id == Finding.tracked_issue_id)
        .where(Finding.scan_job_id == job.id)
    ).all()
    findings = sorted(
        (_finding(row[0], row[1]) for row in finding_rows),
        key=lambda f: (
            _SEVERITY_RANK.get(f["severity"], 9),
            f["location"]["file"],
            f["location"]["line_start"] or 0,
            f["rule_id"],
        ),
    )

    deps = db.scalars(
        select(Dependency)
        .where(Dependency.scan_job_id == job.id)
        .order_by(Dependency.name, Dependency.version, Dependency.manifest_path)
    ).all()
    vuln_rows = db.execute(
        select(
            DependencyVulnerability.dependency_id,
            Vulnerability.osv_id,
            Vulnerability.severity,
            DependencyVulnerability.fixed_versions,
        )
        .join(Vulnerability, Vulnerability.id == DependencyVulnerability.vulnerability_id)
        .where(DependencyVulnerability.dependency_id.in_([d.id for d in deps]))
        .order_by(Vulnerability.osv_id)
    ).all()
    vulns_by_dep: dict[Any, list[dict[str, Any]]] = {}
    for dep_id, osv_id, severity, fixed in vuln_rows:
        vulns_by_dep.setdefault(dep_id, []).append(
            {"id": osv_id, "severity": severity, "fixed_versions": fixed}
        )

    ai = db.scalars(select(AiReview).where(AiReview.scan_job_id == job.id)).one_or_none()
    repo = job.repository
    coverage = job.coverage or {}
    return {
        "report": {
            "format": "codesentinel-scan-report",
            "format_version": REPORT_FORMAT_VERSION,
            "generated_at": utcnow().isoformat(),
            "generator": "CodeSentinel",
        },
        "repository": {
            "url": f"https://github.com/{repo.owner}/{repo.name}",
            "owner": repo.owner,
            "name": repo.name,
            "default_branch": repo.default_branch,
            "commit": job.commit_sha,
        },
        "scan": {
            "id": str(job.id),
            "status": job.status,
            "error_code": job.error_code,
            "created_at": _iso(job.created_at),
            "started_at": _iso(job.started_at),
            "finished_at": _iso(job.finished_at),
            "tool_versions": job.tool_versions,
        },
        "risk": {
            "overall": _num(job.risk_score),
            "security": _num(job.security_score),
            "secrets": _num(job.secrets_score),
            "dependencies": _num(job.dependency_score),
            "quality": _num(job.quality_score),
            **(coverage.get("risk") or {}),
        },
        "coverage": {
            k: coverage.get(k)
            for k in ("inventory", "extraction", "analyzers", "incomplete_analyzers")
        },
        "summary": coverage.get("findings"),
        "findings": findings,
        "dependencies": [
            {
                "ecosystem": d.ecosystem,
                "name": d.name,
                "version": d.version,
                "purl": d.purl,
                "scope": d.scope,
                "direct": d.is_direct,
                "pinned": d.is_pinned,
                "manifest": d.manifest_path,
                "licenses": d.licenses,
                "license_category": d.license_category,
                "recommended_version": d.recommended_version,
                "vulnerabilities": vulns_by_dep.get(d.id, []),
            }
            for d in deps
        ],
        "ai_review": None
        if ai is None
        else {
            "label": "AI-generated suggestions; not verified scanner results",
            "status": ai.status,
            "model": ai.model,
            "summary": redact_text(ai.summary),
            "reviews": ai.reviews,
        },
        "limitations": LIMITATIONS,
    }
