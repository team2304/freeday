"""Free-time rules: CRUD, scopes, tiers, rule choice and owner isolation."""

from dataclasses import dataclass

import pytest
from sqlalchemy import func, select

from app import caps
from app.demurrage import pick_rule
from app.models import FreeTimeRule, RateTier

TIERS = [
    {"from_day": 1, "to_day": 5, "daily_rate": "50.00"},
    {"from_day": 6, "to_day": None, "daily_rate": "80.50"},
]
RULE = {"free_days": 7, "count_from": "next_day", "currency": "USD", "tiers": TIERS}
SCOPED = {"carrier": "Blue Wave", "port_code": "INNSA", "equipment_type": "22G1"}


def create(client, **fields):
    response = client.post("/api/rules", json={**RULE, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def error_fields(response):
    assert response.status_code == 422, response.text
    return {error["loc"][-1] for error in response.json()["detail"]}


def count(db_session, model):
    return db_session.scalar(select(func.count()).select_from(model))


def test_create_list_update_delete(alice, db_session):
    created = create(alice, carrier=" blue  wave ", port_code="innsa", currency="usd")

    assert created == {
        "id": created["id"],
        "carrier": "BLUE WAVE",
        "port_code": "INNSA",
        "equipment_type": None,
        "free_days": 7,
        "count_from": "next_day",
        "currency": "USD",
        "tiers": TIERS,
    }
    assert alice.get("/api/rules").json() == [created]

    url = f"/api/rules/{created['id']}"
    new_tiers = [{"from_day": 1, "to_day": None, "daily_rate": "99.99"}]
    updated = alice.patch(url, json={"free_days": 0, "port_code": None, "tiers": new_tiers})
    assert updated.status_code == 200, updated.text
    assert updated.json() == {**created, "free_days": 0, "port_code": None, "tiers": new_tiers}
    assert alice.get("/api/rules").json() == [updated.json()]
    assert count(db_session, RateTier) == 1

    assert alice.delete(url).status_code == 204
    assert alice.get("/api/rules").json() == []
    assert count(db_session, RateTier) == 0


def test_a_rate_given_as_a_number_is_returned_as_a_decimal_string(alice):
    rule = create(alice, tiers=[{"from_day": 1, "daily_rate": 12.5}])

    assert rule["tiers"] == [{"from_day": 1, "to_day": None, "daily_rate": "12.50"}]


@pytest.mark.parametrize(
    "scope",
    [{}, {"carrier": "A"}, {"carrier": "A", "port_code": "INNSA"}, SCOPED],
)
def test_allowed_scopes(alice, scope):
    create(alice, **scope)


@pytest.mark.parametrize(
    "scope",
    [
        {"port_code": "INNSA"},
        {"equipment_type": "22G1"},
        {"carrier": "A", "equipment_type": "22G1"},
        {"port_code": "INNSA", "equipment_type": "22G1"},
    ],
)
def test_other_scopes_are_rejected(alice, db_session, scope):
    assert alice.post("/api/rules", json={**RULE, **scope}).status_code == 422
    assert count(db_session, FreeTimeRule) == 0


@pytest.mark.parametrize(
    "fields, field",
    [
        ({"free_days": -1}, "free_days"),
        ({"free_days": 366}, "free_days"),
        ({"free_days": None}, "free_days"),
        ({"count_from": "eta"}, "count_from"),
        ({"currency": "US"}, "currency"),
        ({"currency": "U$D"}, "currency"),
        ({"carrier": ""}, "carrier"),
        ({"owner_id": 1}, "owner_id"),
        ({"tiers": []}, "tiers"),
        ({"tiers": None}, "tiers"),
        ({"tiers": [TIERS[0]]}, "tiers"),  # no open-ended tier
        ({"tiers": [TIERS[0], {**TIERS[1], "from_day": 7}]}, "tiers"),  # gap
        ({"tiers": [TIERS[0], {**TIERS[1], "from_day": 5}]}, "tiers"),  # overlap
        ({"tiers": [{"from_day": 1, "daily_rate": "-1"}]}, "daily_rate"),
        ({"tiers": [{"from_day": 1, "daily_rate": "1.001"}]}, "daily_rate"),
        ({"tiers": [{"from_day": 1, "daily_rate": "10000000000"}]}, "daily_rate"),
        ({"tiers": [{"from_day": 1, "daily_rate": "NaN"}]}, "daily_rate"),
        ({"tiers": [{"from_day": 10**20, "daily_rate": "1"}]}, "from_day"),
        (
            {"tiers": [{"from_day": i, "to_day": i, "daily_rate": "1"} for i in range(1, 22)]},
            "tiers",
        ),
    ],
)
def test_invalid_rules(alice, db_session, fields, field):
    response = alice.post("/api/rules", json={**RULE, **fields})

    assert field in error_fields(response)
    assert count(db_session, FreeTimeRule) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"tiers": [TIERS[0]]},
        {"tiers": None},
        {"free_days": None},
        {"currency": None},
        {"carrier": None},  # the port would be left without a carrier
        {"free_days": 400, "tiers": TIERS},
    ],
)
def test_a_failed_update_changes_nothing(alice, change):
    rule = create(alice, carrier="A", port_code="INNSA")

    assert alice.patch(f"/api/rules/{rule['id']}", json=change).status_code == 422
    assert alice.get("/api/rules").json() == [rule]


@pytest.mark.parametrize("scope", [{}, {"carrier": "A"}, SCOPED])
def test_a_duplicate_scope_is_409(alice, bob, scope):
    create(alice, **scope)
    create(bob, **scope)  # another user's rules are separate

    assert alice.post("/api/rules", json={**RULE, **scope}).status_code == 409


def test_updating_onto_an_existing_scope_is_409_and_keeps_the_tiers(alice):
    create(alice)
    other = create(alice, carrier="A")
    new_tiers = [{"from_day": 1, "to_day": None, "daily_rate": "1.00"}]

    response = alice.patch(f"/api/rules/{other['id']}", json={"carrier": None, "tiers": new_tiers})

    assert response.status_code == 409
    assert alice.get("/api/rules").json()[1] == other


@pytest.mark.parametrize(
    "method, url",
    [("GET", "/api/rules"), ("POST", "/api/rules"), ("PATCH", "/api/rules/1")]
    + [("DELETE", "/api/rules/1")],
)
def test_every_route_needs_a_login(client, method, url):
    assert client.request(method, url, json={}).status_code == 401


def test_i_see_only_my_rules(alice, bob):
    create(alice)

    assert bob.get("/api/rules").json() == []


def test_one_rule_over_the_cap_is_409(alice, bob, db_session, monkeypatch):
    monkeypatch.setattr(caps, "MAX_RULES", 2)
    create(alice)
    create(alice, carrier="A")

    response = alice.post("/api/rules", json={**RULE, "carrier": "B"})

    assert response.status_code == 409
    assert response.json() == {"detail": "Limit reached: an account can have at most 2 rules."}
    assert count(db_session, FreeTimeRule) == 2
    create(bob)
    # Editing an existing rule is not adding one.
    first = alice.get("/api/rules").json()[0]
    assert alice.patch(f"/api/rules/{first['id']}", json={"free_days": 3}).status_code == 200


@pytest.mark.parametrize("method, body", [("PATCH", {"free_days": 1}), ("DELETE", None)])
def test_someone_elses_rule_looks_like_a_missing_one(alice, bob, method, body):
    rule = create(alice)

    responses = [
        bob.request(method, f"/api/rules/{rule_id}", json=body)
        for rule_id in (rule["id"], 999_999, 10**30)
    ]

    assert [response.status_code for response in responses] == [404, 404, 404]
    assert len({response.text for response in responses}) == 1
    assert alice.get("/api/rules").json() == [rule]


# --- Rule choice ---


@dataclass(frozen=True)
class Scope:
    carrier: str | None = None
    port_code: str | None = None
    equipment_type: str | None = None


DEFAULT = Scope()
CARRIER = Scope("A")
CARRIER_PORT = Scope("A", "INNSA")
FULL = Scope("A", "INNSA", "22G1")
ALL = [DEFAULT, CARRIER, CARRIER_PORT, FULL]


@pytest.mark.parametrize(
    "rules, carrier, port, equipment, expected",
    [
        (ALL, "A", "INNSA", "22G1", FULL),
        (ALL, "A", "INNSA", "45G1", CARRIER_PORT),
        (ALL, "A", "INNSA", None, CARRIER_PORT),
        (ALL, "A", "SGSIN", "22G1", CARRIER),
        (ALL, "A", None, "22G1", CARRIER),
        (ALL, "A", None, None, CARRIER),
        (ALL, "B", "INNSA", "22G1", DEFAULT),
        (ALL[::-1], "A", "INNSA", "22G1", FULL),  # order of the list does not matter
        ([CARRIER_PORT, FULL], "A", "SGSIN", "22G1", None),
        ([CARRIER], "B", None, None, None),
        ([], "A", "INNSA", "22G1", None),
    ],
)
def test_the_most_specific_rule_wins(rules, carrier, port, equipment, expected):
    assert pick_rule(rules, carrier, port, equipment) == expected
