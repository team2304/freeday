"""Invite codes grant live extraction (D54)."""

import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.models import User

CODES = ["alpha-7f3k", "beta-9q2m"]


@pytest.fixture
def codes(monkeypatch):
    monkeypatch.setattr(get_settings(), "invite_codes", list(CODES))


def redeem(client, code, **headers):
    return client.post("/api/auth/invite", json={"code": code}, headers=headers)


def can_extract(db_session, email):
    db_session.expire_all()
    return db_session.scalar(select(User.can_extract).where(User.email == email))


def test_a_right_code_grants_extraction(alice, db_session, codes):
    response = redeem(alice, "beta-9q2m")

    assert response.status_code == 200
    assert response.json()["can_extract"] is True
    assert response.json()["email"] == "alice@example.com"
    assert alice.get("/api/auth/me").json()["can_extract"] is True
    assert can_extract(db_session, "alice@example.com") is True
    assert can_extract(db_session, "bob@example.com") is None  # nobody else


@pytest.mark.parametrize(
    "code", ["wrong", "ALPHA-7F3K", "alpha-7f3k ", "alpha", "alpha-7f3kx", "ünïcode", "a" * 100]
)
def test_a_wrong_code_is_400_and_grants_nothing(alice, db_session, codes, code):
    response = redeem(alice, code)

    assert response.status_code == 400
    assert response.json() == {"detail": "That invite code is not valid."}
    assert can_extract(db_session, "alice@example.com") is False


@pytest.mark.parametrize("body", [{"code": ""}, {"code": "a" * 101}, {}, {"code": 5}])
def test_a_malformed_body_is_422(alice, codes, body):
    assert alice.post("/api/auth/invite", json=body).status_code == 422


def test_no_code_works_when_none_are_configured(alice, monkeypatch):
    monkeypatch.setattr(get_settings(), "invite_codes", [])

    assert redeem(alice, "").status_code == 422
    assert redeem(alice, "anything").status_code == 400


def test_a_demo_account_cannot_redeem(client, db_session, codes):
    client.post("/api/auth/demo")

    response = redeem(client, CODES[0])

    assert response.status_code == 403
    assert db_session.scalars(select(User.can_extract)).one() is False


def test_redeeming_needs_a_login(client, codes):
    assert redeem(client, CODES[0]).status_code == 401


def test_redeeming_needs_the_csrf_header(alice, db_session, codes):
    del alice.headers["X-FreeDay-CSRF"]

    assert redeem(alice, CODES[0]).status_code == 403
    assert can_extract(db_session, "alice@example.com") is False


def test_attempts_are_limited_per_address(alice, bob, codes):
    statuses = [redeem(alice, f"guess-{n}").status_code for n in range(5)]

    assert statuses == [400] * 5
    # The sixth try is refused even with a right code, and from another account.
    assert redeem(alice, CODES[0]).status_code == 429
    assert redeem(bob, CODES[0]).status_code == 429


@pytest.mark.parametrize(
    "raw, parsed",
    [
        ("alpha,beta", ["alpha", "beta"]),
        (" alpha , ,beta ,", ["alpha", "beta"]),
        (",", []),
        ("single", ["single"]),
    ],
)
def test_codes_come_from_a_comma_separated_variable(monkeypatch, raw, parsed):
    monkeypatch.setenv("INVITE_CODES", raw)

    assert Settings(_env_file=None).invite_codes == parsed


def test_no_variable_means_no_codes(monkeypatch):
    monkeypatch.delenv("INVITE_CODES", raising=False)

    assert Settings(_env_file=None).invite_codes == []


def test_the_codes_are_not_shown_in_the_settings_repr(monkeypatch):
    monkeypatch.setenv("INVITE_CODES", "alpha-7f3k")

    assert "alpha-7f3k" not in repr(Settings(_env_file=None))
