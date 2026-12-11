"""Demo mode: a throwaway account with fictional sample data."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, update

from app import auth, caps, demo, ratelimit
from app.config import get_settings
from app.dashboard import get_now
from app.iso6346 import is_container_number
from app.main import app
from app.models import Container, FreeTimeRule, Shipment, User

STATUSES = {"overdue", "at_risk", "needs_discharge_date", "needs_rule", "safe", "closed"}


def start_demo(client, **headers):
    return client.post("/api/auth/demo", headers=headers)


def set_now(now):
    app.dependency_overrides[get_now] = lambda: now


def count(db_session, model):
    return db_session.scalar(select(func.count()).select_from(model))


def test_demo_creates_a_logged_in_throwaway_user(client, db_session):
    response = start_demo(client)

    assert response.status_code == 201
    user = db_session.scalars(select(User)).one()
    assert response.json() == {
        "id": user.id,
        "email": user.email,
        "is_demo": True,
        "can_extract": False,
    }
    assert user.email.startswith("demo-") and user.email.endswith("@demo.invalid")
    assert user.password_hash.startswith("$argon2id$")
    assert client.get("/api/auth/me").json()["is_demo"] is True
    assert "httponly" in response.headers["set-cookie"].lower()


def test_the_demo_needs_the_csrf_header(client, db_session):
    del client.headers["X-FreeDay-CSRF"]

    assert start_demo(client).status_code == 403
    assert count(db_session, User) == 0


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 5, 10, 0, 30, tzinfo=UTC),
        datetime(2026, 5, 10, 12, 0, tzinfo=UTC),
        datetime(2026, 5, 10, 23, 30, tzinfo=UTC),
        datetime(2028, 2, 29, 23, 59, tzinfo=UTC),
        datetime(2026, 12, 31, 0, 0, tzinfo=UTC),
        datetime(2027, 3, 1, 13, 0, tzinfo=UTC),
    ],
)
def test_every_status_appears_whenever_it_runs(client, now):
    set_now(now)
    start_demo(client)

    items = client.get("/api/containers").json()

    assert {item["status"] for item in items} == STATUSES
    assert 8 <= len(items) <= 12
    assert all(is_container_number(item["number"]) for item in items)


def test_the_sample_data_is_fictional_and_labelled(client, db_session):
    start_demo(client)

    rules = db_session.scalars(select(FreeTimeRule)).all()
    assert len(rules) >= 2
    assert all(len(rule.tiers) >= 2 for rule in rules)
    carriers = {s.carrier for s in db_session.scalars(select(Shipment))}
    assert 3 <= len(carriers) <= 4
    assert all(name.split()[0] in {"SAMPLE", "FICTIONAL", "DEMO"} for name in carriers)


def test_the_sample_data_stays_under_the_account_caps():
    containers = sum(len(shipment[-1]) for shipment in demo.SHIPMENTS)

    assert len(demo.SHIPMENTS) < caps.MAX_SHIPMENTS
    assert containers < caps.MAX_CONTAINERS
    assert len(demo.RULES) < caps.MAX_RULES


def test_two_demo_users_are_isolated(client):
    first, second = two_demo_clients()

    mine = first.get("/api/shipments").json()
    theirs = second.get("/api/shipments").json()

    assert mine and theirs
    assert {s["id"] for s in mine}.isdisjoint(s["id"] for s in theirs)
    assert first.get(f"/api/shipments/{theirs[0]['id']}").status_code == 404
    assert len(first.get("/api/containers").json()) == len(second.get("/api/containers").json())
    assert first.get("/api/auth/me").json()["id"] != second.get("/api/auth/me").json()["id"]


def two_demo_clients():
    clients = []
    for _ in range(2):
        other = TestClient(app, headers={"X-FreeDay-CSRF": "1"})
        assert start_demo(other).status_code == 201
        clients.append(other)
    return clients


def test_old_demo_users_are_deleted_when_a_new_one_starts(client, db_session):
    now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
    set_now(now)
    first = start_demo(client).json()["id"]
    second = start_demo(client).json()["id"]
    real = User(email="real@example.com", password_hash="x", is_demo=False)
    db_session.add(real)
    db_session.commit()
    created = {
        first: now - timedelta(days=8),
        second: now - timedelta(days=6),
        real.id: now - timedelta(days=400),
    }
    for user_id, when in created.items():
        db_session.execute(update(User).where(User.id == user_id).values(created_at=when))
    db_session.commit()
    second_shipments = db_session.scalar(select(func.count()).where(Shipment.owner_id == second))
    assert second_shipments > 0

    third = start_demo(client).json()["id"]

    remaining = set(db_session.scalars(select(User.id)))
    assert remaining == {second, real.id, third}
    # The old user's sample data went with it; the others' data is untouched.
    owned = lambda user_id: db_session.scalar(  # noqa: E731
        select(func.count()).where(Shipment.owner_id == user_id)
    )
    assert owned(first) == 0
    assert owned(second) == second_shipments
    owners = set(db_session.scalars(select(Shipment.owner_id).join(Container).distinct()))
    assert first not in owners


def test_a_demo_account_cannot_be_logged_in_with_a_password(client, db_session):
    start_demo(client)
    email = db_session.scalars(select(User.email)).one()
    client.cookies.clear()

    for password in ["demo", "password", email, "correct-horse-battery"]:
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code in (401, 422)
    assert client.get("/api/auth/me").status_code == 401


def test_demo_creation_is_limited_per_address(client):
    statuses = [start_demo(client).status_code for _ in range(11)]

    assert statuses == [201] * 10 + [429]


def test_demo_creation_has_a_daily_total(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "X-Test-Ip")
    monkeypatch.setattr(auth, "hash_password", lambda password: "unusable")
    monkeypatch.setattr(auth, "seed_demo", lambda *args: None)

    statuses = [
        start_demo(client, **{"X-Test-Ip": f"10.0.{n // 200}.{n % 200}"}).status_code
        for n in range(101)
    ]

    assert statuses == [201] * 100 + [429]


def test_the_daily_total_survives_a_restart(client, monkeypatch):
    # The free host restarts after every sleep, which emptied the old in-memory counter (D52).
    monkeypatch.setattr(get_settings(), "client_ip_header", "X-Test-Ip")
    monkeypatch.setattr(auth, "hash_password", lambda password: "unusable")
    monkeypatch.setattr(auth, "seed_demo", lambda *args: None)
    for n in range(100):
        assert start_demo(client, **{"X-Test-Ip": f"10.1.{n // 200}.{n % 200}"}).status_code == 201

    ratelimit.reset()
    response = start_demo(client, **{"X-Test-Ip": "10.2.0.1"})

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


NOW = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)


def add_users(db_session, number, created_at, is_demo=True):
    for n in range(number):
        db_session.add(
            User(
                email=f"made-{is_demo}-{created_at:%H%M%S}-{n}@demo.invalid",
                password_hash="unusable",
                is_demo=is_demo,
                created_at=created_at,
            )
        )
    db_session.commit()


def test_the_total_counts_demo_accounts_of_the_last_24_hours(client, db_session):
    set_now(NOW)
    add_users(db_session, 99, NOW - timedelta(hours=1))
    add_users(db_session, 1, NOW - timedelta(hours=24) + timedelta(seconds=10))

    response = start_demo(client)

    assert response.status_code == 429
    # Seconds until the oldest counted account is 24 hours old.
    assert response.headers["Retry-After"] == "10"
    assert db_session.scalar(select(func.count()).select_from(User)) == 100


def test_accounts_older_than_24_hours_and_real_accounts_do_not_count(client, db_session):
    set_now(NOW)
    add_users(db_session, 99, NOW - timedelta(hours=1))
    add_users(db_session, 1, NOW - timedelta(hours=24))
    add_users(db_session, 5, NOW - timedelta(minutes=5), is_demo=False)

    assert start_demo(client).status_code == 201


def test_the_password_is_hashed_before_any_database_work(client, engine, monkeypatch):
    # Waiting for an argon2 slot must not hold a connection or row locks (D52).
    events = []
    real_hash = auth.hash_password

    def hash_and_note(password):
        events.append("hash")
        return real_hash(password)

    def note_sql(*args):
        events.append("sql")

    monkeypatch.setattr(auth, "hash_password", hash_and_note)
    event.listen(engine, "before_cursor_execute", note_sql)
    try:
        assert start_demo(client).status_code == 201
    finally:
        event.remove(engine, "before_cursor_execute", note_sql)

    assert events[0] == "hash"
    assert "sql" in events
