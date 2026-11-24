from sqlalchemy import Boolean, Index, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())

    __table_args__ = (
        # Case-insensitive uniqueness: "A@x.com" and "a@x.com" are one account.
        Index("uq_users_email_lower", func.lower(email), unique=True),
    )

    def __repr__(self) -> str:  # never include the hash
        return f"User(id={self.id})"
