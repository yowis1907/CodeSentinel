"""Ingestion errors. ``code`` is stored in ``scan_jobs.error_code`` and shown to users."""


class IngestionError(Exception):
    """A permanent failure: retrying will not help."""

    code = "ingestion_failed"

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        super().__init__(message or self.code)
        if code is not None:
            self.code = code


class InvalidRepositoryUrlError(IngestionError):
    code = "invalid_url"


class RepositoryNotFoundError(IngestionError):
    code = "repository_not_found"


class CommitNotReachableError(IngestionError):
    code = "commit_not_reachable"


class RepositoryNotAllowedError(IngestionError):
    code = "repository_not_public"


class RepositoryTooLargeError(IngestionError):
    code = "repository_too_large"


class DownloadTooLargeError(IngestionError):
    code = "download_too_large"


class UnexpectedRedirectError(IngestionError):
    code = "unexpected_redirect"


class ArchiveRejectedError(IngestionError):
    code = "archive_rejected"


class TransientIngestionError(Exception):
    """GitHub unavailable, rate limited or network failure: may succeed on retry."""

    code = "upstream_unavailable"
