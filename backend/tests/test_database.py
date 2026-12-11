import pytest
from alembic import command
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError

from app.db import normalize_url
from app.models import User
from tests.conftest import TEST_DATABASE_URL, alembic_config


def test_users_table_matches_the_spec(engine):
    inspector = inspect(engine)

    columns = {column["name"]: column["nullable"] for column in inspector.get_columns("users")}
    unique = [c["column_names"] for c in inspector.get_unique_constraints("users")]

    expected = ["id", "email", "password_hash", "is_demo", "can_extract", "created_at"]
    assert columns == dict.fromkeys(expected, False)
    assert ["email"] in unique


def test_new_user_gets_safe_defaults(db_session):
    user = User(email="a@example.com", password_hash="x")
    db_session.add(user)
    db_session.commit()

    assert user.is_demo is False
    assert user.can_extract is False
    assert user.created_at.tzinfo is not None


def test_email_is_unique(db_session):
    db_session.add(User(email="a@example.com", password_hash="x"))
    db_session.commit()
    db_session.add(User(email="a@example.com", password_hash="y"))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_commits_do_not_leak_between_tests(db_session):
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


def test_migrations_go_down_and_up(engine):
    config = alembic_config(TEST_DATABASE_URL)
    engine.dispose()

    command.downgrade(config, "base")
    assert not inspect(engine).has_table("users")
    command.upgrade(config, "head")
    assert inspect(engine).has_table("users")


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_hosted_database_urls_use_psycopg(scheme):
    url = normalize_url(f"{scheme}://u:p@host/db?sslmode=require")

    assert url == "postgresql+psycopg://u:p@host/db?sslmode=require"
