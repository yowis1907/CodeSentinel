import uuid
from datetime import datetime

from pydantic import BaseModel


class ScanTotalsOut(BaseModel):
    total: int
    active: int
    by_status: dict[str, int]


class RiskPointOut(BaseModel):
    scan_id: uuid.UUID
    created_at: datetime
    risk: float


class LatestScanOut(BaseModel):
    id: uuid.UUID
    status: str
    created_at: datetime
    finished_at: datetime | None
    risk: float | None
    assessment: str | None


class RepositorySummaryOut(BaseModel):
    owner: str
    name: str
    url: str
    scan_count: int
    last_scanned_at: datetime
    latest_scan: LatestScanOut | None
    # Scored scans, oldest first, at most ``history`` points.
    risk_history: list[RiskPointOut]


class ExposureOut(BaseModel):
    """Open scanner findings in each repository's latest completed or partial scan."""

    open_findings: int
    by_severity: dict[str, int]
    by_category: dict[str, int]
    repositories_considered: int


class OverviewOut(BaseModel):
    scans: ScanTotalsOut
    repositories_total: int
    # Most recently scanned first, capped by ``repositories``.
    repositories: list[RepositorySummaryOut]
    exposure: ExposureOut
