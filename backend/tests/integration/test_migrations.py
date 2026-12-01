"""Migrations apply, roll back and match the ORM models, on a dedicated database."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url

import app.models  # noqa: F401
from app.db.base import Base
from tests.conftest import alembic_config


@pytest.fixture
def scratch_db_url(migrated_engine: Engine, postgres_url: str) -> Iterator[str]:
    name = "migration_roundtrip"
    admin = migrated_engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    yield make_url(postgres_url).set(database=name).render_as_string(hide_password=False)
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def test_upgrade_downgrade_upgrade_roundtrip(scratch_db_url: str) -> None:
    cfg = alembic_config(scratch_db_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")

    engine = create_engine(scratch_db_url)
    try:
        tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
        assert tables == set()
        command.upgrade(cfg, "head")
        assert {"users", "sessions"} <= set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_approval_migration_preserves_existing_access(scratch_db_url: str) -> None:
    cfg = alembic_config(scratch_db_url)
    command.upgrade(cfg, "e6cc07a8c3d9")
    engine = create_engine(scratch_db_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :email, :hash)"),
                {"id": uuid4(), "email": "preexisting@example.com", "hash": "fixture"},
            )
        command.upgrade(cfg, "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT role, approval_status FROM users")).one() == (
                "user",
                "approved",
            )
    finally:
        engine.dispose()


def test_models_match_migrations(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"Model changes without a migration: {diff}"
