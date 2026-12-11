"""Database fixtures. Tests need a running PostgreSQL (see README) and use their own database."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

from app import jobs, ratelimit
from app.db import get_session, normalize_url
from app.main import app
from app.models import User
from app.security import create_token

TEST_DATABASE_URL = normalize_url(
    os.environ.get(
        "TEST_DATABASE_URL", "postgresql+psycopg://freeday:freeday@127.0.0.1:5432/freeday_test"
    )
)


def create_database_if_missing(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        found = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}
        )
        if not found:
            connection.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()


def alembic_config(url: str) -> Config:
    config = Config(Path(__file__).parents[1] / "alembic.ini")
    config.attributes["database_url"] = url
    return config


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    """No test talks to Redis: whatever would be sent to the worker is recorded instead."""
    sent = []
    monkeypatch.setattr(jobs.run_job_task, "apply_async", lambda *a, **kw: sent.append((a, kw)))
    return sent


@pytest.fixture(scope="session")
def engine():
    # The tests migrate down to nothing, so refuse any database not clearly meant for tests.
    assert make_url(TEST_DATABASE_URL).database.endswith("_test")
    create_database_if_missing(TEST_DATABASE_URL)
    config = alembic_config(TEST_DATABASE_URL)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = create_engine(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine):
    """A session whose commits are rolled back after the test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(db_session):
    """An API client on the rolled-back test database that sends the CSRF header."""
    ratelimit.reset()
    app.dependency_overrides[get_session] = lambda: db_session
    with TestClient(app, headers={"X-FreeDay-CSRF": "1"}) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def make_client(client, db_session):
    """Logged-in API clients for separate users, for owner-isolation tests."""

    def make(email: str) -> TestClient:
        user = User(email=email, password_hash="unused")
        db_session.add(user)
        db_session.commit()
        logged_in = TestClient(app, headers={"X-FreeDay-CSRF": "1"})
        logged_in.cookies.set("session", create_token(user.id))
        return logged_in

    return make


@pytest.fixture
def alice(make_client):
    return make_client("alice@example.com")


@pytest.fixture
def bob(make_client):
    return make_client("bob@example.com")
