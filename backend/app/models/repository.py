from sqlalchemy import BigInteger, Boolean, Index, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Repository(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Public GitHub repository metadata. Shared reference data, not user-owned."""

    __tablename__ = "repositories"

    github_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    owner: Mapped[str] = mapped_column(String(39), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (
        Index("ix_repositories_owner_name_lower", func.lower(owner), func.lower(name)),
    )

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"
