from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.ingestion.github import RepoMetadata
from app.models.repository import Repository


def upsert_from_metadata(db: Session, meta: RepoMetadata) -> Repository:
    """Insert or refresh a repository by its stable GitHub ID (survives renames)."""
    stmt = (
        insert(Repository)
        .values(
            github_id=meta.github_id,
            owner=meta.owner,
            name=meta.name,
            default_branch=meta.default_branch,
            is_private=meta.is_private,
        )
        .on_conflict_do_update(
            index_elements=[Repository.github_id],
            set_={
                "owner": meta.owner,
                "name": meta.name,
                "default_branch": meta.default_branch,
                "is_private": meta.is_private,
                "updated_at": utcnow(),
            },
        )
        .returning(Repository.id)
    )
    repo_id = db.execute(stmt).scalar_one()
    return db.scalars(
        select(Repository).where(Repository.id == repo_id).execution_options(populate_existing=True)
    ).one()
