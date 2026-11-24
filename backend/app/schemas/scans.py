import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.scan_job import ScanJob


class ScanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository_url: str = Field(min_length=1, max_length=300)


class RepositoryOut(BaseModel):
    owner: str
    name: str
    default_branch: str
    url: str


class ScanOut(BaseModel):
    id: uuid.UUID
    status: str
    progress: int
    error_code: str | None
    commit_sha: str
    repository: RepositoryOut
    coverage: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_job(cls, job: ScanJob) -> "ScanOut":
        repo = job.repository
        return cls(
            id=job.id,
            status=job.status,
            progress=job.progress,
            error_code=job.error_code,
            commit_sha=job.commit_sha,
            repository=RepositoryOut(
                owner=repo.owner,
                name=repo.name,
                default_branch=repo.default_branch,
                url=f"https://github.com/{repo.owner}/{repo.name}",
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
