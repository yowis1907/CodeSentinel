"""Export active scanner findings as SARIF 2.1.0."""

from typing import Any
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.redaction import redact_text
from app.models.finding import Finding, TrackedIssue
from app.models.scan_job import ScanJob

LEVELS = {"critical": "error", "high": "error", "medium": "warning"}


def build_sarif(db: Session, job: ScanJob) -> dict[str, Any]:
    rows = db.execute(
        select(Finding, TrackedIssue.fingerprint)
        .join(TrackedIssue, TrackedIssue.id == Finding.tracked_issue_id)
        .where(
            Finding.scan_job_id == job.id,
            Finding.source == "scanner",
            TrackedIssue.status == "open",
        )
        .order_by(Finding.tool, Finding.rule_id, Finding.file_path, Finding.line_start, Finding.id)
    )
    rules: dict[str, dict[str, str]] = {}
    results = []
    for finding, fingerprint in rows:
        rule_id = f"{finding.tool}/{finding.rule_id}"
        rules.setdefault(rule_id, {"id": rule_id, "name": finding.rule_id})
        result: dict[str, Any] = {
            "ruleId": rule_id,
            "level": LEVELS.get(finding.severity, "note"),
            "message": {"text": redact_text(finding.title)},
            "partialFingerprints": {"codesentinelFingerprint/v1": fingerprint},
        }
        if finding.file_path:
            uri = quote(redact_text(finding.file_path), safe="/")
            location: dict[str, Any] = {"artifactLocation": {"uri": uri}}
            if finding.line_start and finding.line_start > 0:
                location["region"] = {"startLine": finding.line_start}
            result["locations"] = [{"physicalLocation": location}]
        results.append(result)
    return {
        "$schema": (
            "https://docs.oasis-open.org/sarif/sarif/v2.1.0"
            "/errata01/os/schemas/sarif-schema-2.1.0.json"
        ),
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "CodeSentinel", "rules": list(rules.values())}},
                "versionControlProvenance": [
                    {
                        "repositoryUri": (
                            f"https://github.com/{job.repository.owner}/{job.repository.name}"
                        ),
                        "revisionId": job.commit_sha,
                    }
                ],
                "properties": {"scanStatus": job.status},
                "results": results,
            }
        ],
    }
