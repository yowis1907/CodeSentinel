"""Shared fixtures.

Unit tests need nothing external. Integration tests (``tests/integration``)
start one real PostgreSQL container per test session via Testcontainers and
run every test inside a transaction that is rolled back afterwards.
"""

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
POSTGRES_IMAGE = "postgres:17-alpine"


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def _use_current_docker_context() -> None:
    """Point the Docker SDK at the active CLI context.

    Docker Desktop on Windows exposes ``dockerDesktopLinuxEngine`` rather than the
    SDK's default ``docker_engine`` pipe, so without this Testcontainers cannot
    connect. An explicit DOCKER_HOST always wins.
    """
    if os.environ.get("DOCKER_HOST") or not shutil.which("docker"):
        return
    result = subprocess.run(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    host = result.stdout.strip()
    if result.returncode == 0 and host:
        os.environ["DOCKER_HOST"] = host


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Real PostgreSQL. Set CS_TEST_DATABASE_URL to reuse an existing server."""
    external = os.environ.get("CS_TEST_DATABASE_URL")
    if external:
        yield external
        return
    _use_current_docker_context()
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver="psycopg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def migrated_engine(postgres_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_connection(migrated_engine: Engine) -> Iterator[Connection]:
    """Outer transaction per test; everything is rolled back at the end."""
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.fixture
def db_session(db_connection: Connection) -> Iterator[Session]:
    # Service-level commit() releases a SAVEPOINT instead of the outer transaction.
    session = Session(
        bind=db_connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def settings(postgres_url: str) -> Settings:
    return Settings(
        environment="test",
        database_url=SecretStr(postgres_url),
        cookie_secure=True,
    )


@pytest.fixture
def app(settings: Settings, db_session: Session) -> FastAPI:
    application = create_app(settings)
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_db] = lambda: db_session
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # https base URL so Secure cookies are stored and sent back like in a browser.
    with TestClient(app, base_url="https://testserver") as test_client:
        yield test_client
