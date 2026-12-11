from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.config import Settings, get_settings
from app.models import User

EMAIL = "ops@example.com"
PASSWORD = "correct-horse-battery"
CREDENTIALS = {"email": EMAIL, "password": PASSWORD}


def register(client, **overrides):
    return client.post("/api/auth/register", json={**CREDENTIALS, **overrides})


def login(client, **overrides):
    return client.post("/api/auth/login", json={**CREDENTIALS, **overrides})


def token_for(user_id, expires_in=timedelta(hours=1), secret=None):
    key = secret or get_settings().jwt_secret.get_secret_value()
    expires = datetime.now(UTC) + expires_in
    return jwt.encode({"sub": str(user_id), "exp": expires}, key, algorithm="HS256")


def me_with_token(client, token):
    client.cookies.clear()
    client.cookies.set("session", token)
    return client.get("/api/auth/me")


def test_register_creates_the_user_and_logs_in(client, db_session):
    response = register(client)

    assert response.status_code == 201
    user = db_session.scalars(select(User)).one()
    assert response.json() == {
        "id": user.id,
        "email": EMAIL,
        "is_demo": False,
        "can_extract": False,
    }
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash
    assert client.get("/api/auth/me").json()["email"] == EMAIL


def test_session_cookie_is_http_only_and_lax(client):
    cookie = register(client).headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    assert "secure" not in cookie  # plain http on the developer machine


def test_session_cookie_is_secure_outside_local(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")

    assert "secure" in register(client).headers["set-cookie"].lower()


def test_email_is_case_insensitive(client):
    register(client, email="Ops@Example.COM")

    assert register(client).status_code == 409
    assert login(client, email="OPS@example.com").status_code == 200


def test_duplicate_email_is_rejected(client):
    register(client)

    response = register(client, password="another-long-password")

    assert response.status_code == 409
    assert response.json() == {"detail": "An account with this email already exists."}


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short"},
        {"password": "x" * 129},
        {"password": " " * 12},
        {"email": "not-an-email"},
    ],
)
def test_invalid_registration_is_rejected(client, db_session, overrides):
    assert register(client, **overrides).status_code == 422
    assert db_session.scalars(select(User)).all() == []


def test_login_sets_a_working_cookie(client):
    register(client)
    client.cookies.clear()

    response = login(client)

    assert response.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_wrong_password_and_unknown_email_look_the_same(client):
    register(client)
    client.cookies.clear()

    wrong_password = login(client, password="wrong-password-123")
    unknown_email = login(client, email="nobody@example.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert "set-cookie" not in wrong_password.headers


def test_logout_ends_the_session(client):
    register(client)

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_me_without_a_cookie_is_401(client):
    assert client.get("/api/auth/me").status_code == 401


def test_expired_token_is_rejected(client):
    user_id = register(client).json()["id"]

    assert me_with_token(client, token_for(user_id)).status_code == 200
    assert me_with_token(client, token_for(user_id, timedelta(seconds=-1))).status_code == 401


def test_forged_or_broken_tokens_are_rejected(client):
    user_id = register(client).json()["id"]
    header, payload, signature = token_for(user_id).split(".")
    tampered = f"{header}.{payload}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"
    unsigned = jwt.encode({"sub": str(user_id)}, key="", algorithm="none")
    no_expiry = jwt.encode(
        {"sub": str(user_id)}, get_settings().jwt_secret.get_secret_value(), algorithm="HS256"
    )

    for token in [
        tampered,
        unsigned,
        no_expiry,
        "garbage",
        token_for(user_id, secret="some-other-secret-that-is-long-enough"),
    ]:
        assert me_with_token(client, token).status_code == 401, token


def test_token_for_a_deleted_user_is_rejected(client):
    assert me_with_token(client, token_for(999_999)).status_code == 401


@pytest.mark.parametrize("path", ["register", "login", "logout"])
def test_state_changing_requests_need_the_csrf_header(client, db_session, path):
    del client.headers["X-FreeDay-CSRF"]

    response = client.post(f"/api/auth/{path}", json=CREDENTIALS)

    assert response.status_code == 403
    assert db_session.scalars(select(User)).all() == []


def test_login_is_rate_limited_per_email(client):
    for _ in range(10):
        assert login(client, password="wrong-password-123").status_code == 401

    blocked = login(client)

    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_login_is_rate_limited_per_address(client):
    for number in range(20):
        assert login(client, email=f"user{number}@example.com").status_code == 401

    assert login(client, email="user20@example.com").status_code == 429


def test_register_is_rate_limited(client):
    for number in range(5):
        assert register(client, email=f"user{number}@example.com").status_code == 201

    assert register(client, email="user5@example.com").status_code == 429


@pytest.mark.parametrize("secret", [None, "too-short"])
def test_production_needs_a_strong_secret(secret):
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret=secret, _env_file=None)


def test_local_gets_a_random_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)

    first = Settings(_env_file=None).jwt_secret.get_secret_value()
    second = Settings(_env_file=None).jwt_secret.get_secret_value()

    assert len(first) >= 32
    assert first != second
