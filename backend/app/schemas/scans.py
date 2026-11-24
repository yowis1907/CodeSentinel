import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.ai_review import AiReview
from app.models.scan_job import ScanJob


class ScanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository_url: str = Field(min_length=1, max_length=300)
    commit_sha: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    # Opt-in: sends short, redacted excerpts of flagged code to the AI provider.
    ai_review: bool = False


class RepositoryOut(BaseModel):
    owner: str
    name: str
    default_branch: str
    url: str


class RiskOut(BaseModel):
    """0 = lowest risk, 100 = highest. ``assessment`` qualifies what the numbers mean."""

    overall: float | None
    security: float | None
    secrets: float | None
    dependencies: float | None
    quality: float | None
    assessment: str | None
    model_version: int | None


def _num(value: Any) -> float | None:
    return float(value) if value is not None else None


class ScanOut(BaseModel):
    id: uuid.UUID
    status: str
    progress: int
    error_code: str | None
    commit_sha: str
    ai_review: bool
    repository: RepositoryOut
    risk: RiskOut
    coverage: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_job(cls, job: ScanJob) -> "ScanOut":
        repo = job.repository
        risk_meta = (job.coverage or {}).get("risk") or {}
        return cls(
            id=job.id,
            status=job.status,
            progress=job.progress,
            error_code=job.error_code,
            commit_sha=job.commit_sha,
            ai_review=job.ai_enabled,
            repository=RepositoryOut(
                owner=repo.owner,
                name=repo.name,
                default_branch=repo.default_branch,
                url=f"https://github.com/{repo.owner}/{repo.name}",
            ),
            risk=RiskOut(
                overall=_num(job.risk_score),
                security=_num(job.security_score),
                secrets=_num(job.secrets_score),
                dependencies=_num(job.dependency_score),
                quality=_num(job.quality_score),
                assessment=risk_meta.get("assessment"),
                model_version=risk_meta.get("model_version"),
            ),
            coverage=job.coverage,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class ScanPage(BaseModel):
    items: list[ScanOut]
    total: int
    limit: int
    offset: int


class AiFindingReviewOut(BaseModel):
    finding_id: uuid.UUID
    explanation: str
    false_positive_likelihood: str
    suggested_fix: str


class AiReviewOut(BaseModel):
    """Unverified AI output. Never part of the risk score (ADR-0007)."""

    label: str = "AI-generated suggestions; not verified scanner results"
    status: str
    error: str | None
    model: str | None
    prompt_version: int
    summary: str
    reviews: list[AiFindingReviewOut]
    findings_sent: int
    dropped: int
    created_at: datetime

    @classmethod
    def from_row(cls, row: AiReview) -> "AiReviewOut":
        return cls(
            status=row.status,
            error=row.error,
            model=row.model,
            prompt_version=row.prompt_version,
            summary=row.summary,
            reviews=[AiFindingReviewOut.model_validate(r) for r in row.reviews],
            findings_sent=row.findings_sent,
            dropped=row.dropped,
            created_at=row.created_at,
        )
