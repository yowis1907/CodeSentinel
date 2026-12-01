"""Import every model here so Alembic autogenerate sees the full metadata."""

from app.models.account_review import AccountReviewEvent, Notification
from app.models.ai_review import AiReview
from app.models.dependency import Dependency, DependencyVulnerability, SbomRecord, Vulnerability
from app.models.finding import Finding, FindingStatusHistory, TrackedIssue
from app.models.repository import Repository
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User
from app.models.user_session import UserSession

__all__ = [
    "AccountReviewEvent",
    "AiReview",
    "Dependency",
    "DependencyVulnerability",
    "Finding",
    "FindingStatusHistory",
    "Notification",
    "Repository",
    "SbomRecord",
    "ScanJob",
    "ScanStatus",
    "TrackedIssue",
    "User",
    "UserSession",
    "Vulnerability",
]
