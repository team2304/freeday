"""Ports, shipments and containers: CRUD, validation and owner isolation."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select, update

from app import caps
from app.common import get_now
from app.main import app
from app.models import Container, Port, Shipment

NUMBER = "CSQU3054383"
OTHER_NUMBER = "MSCU6639870"
SHIPMENT = {"carrier": "Blue Wave Lines", "bl_number": "BWL123"}


def new_shipment(client, **fields):
    response = client.post("/api/shipments", json={**SHIPMENT, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def new_container(client, shipment_id, **fields):
    response = client.post(
        f"/api/shipments/{shipment_id}/containers", json={"number": NUMBER, **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()


def error_fields(response):
    assert response.status_code == 422, response.text
    return {error["loc"][-1] for error in response.json()["detail"]}


def count(db_session, model):
    return db_session.scalar(select(func.count()).select_from(model))


# --- Ports ---


def test_ports_are_seeded_with_real_timezones(alice, db_session):
    ports = alice.get("/api/ports").json()

    codes = {port["code"] for port in ports}
    assert {
        "INNSA",
        "INMAA",
        "INMUN",
        "SGSIN",
        "CNSHA",
        "AEJEA",
        "NLRTM",
        "USLAX",
        "USNYC",
    } <= codes
    assert len(ports) >= 20
    for port in db_session.scalars(select(Port)):
        ZoneInfo(port.timezone)  # raises if the name is unknown
        assert len(port.code) == 5


# --- Success paths ---


def test_create_list_read_update_delete_a_shipment(alice, db_session):
    created = new_shipment(
        alice,
        vessel="  MV   Example ",
        voyage="12e",
        pol_code="cnsha",
        pod_code="innsa",
        eta="2026-05-01",
        incoterm="fob",
    )

    assert created == {
        "id": created["id"],
        "carrier": "BLUE WAVE LINES",
        "bl_number": "BWL123",
        "vessel": "MV Example",
        "voyage": "12e",
        "pol_code": "CNSHA",
        "pod_code": "INNSA",
        "eta": "2026-05-01",
        "incoterm": "FOB",
        "containers": [],
        "document_id": None,
    }
    url = f"/api/shipments/{created['id']}"
    assert [item["id"] for item in alice.get("/api/shipments").json()] == [created["id"]]
    assert alice.get(url).json() == created

    updated = alice.patch(url, json={"vessel": None, "bl_number": " bwl999 "})
    assert updated.status_code == 200
    assert updated.json()["vessel"] is None
    assert updated.json()["bl_number"] == "BWL999"
    assert updated.json()["voyage"] == "12e"  # untouched

    assert alice.delete(url).status_code == 204
    assert alice.get(url).status_code == 404


def test_create_update_delete_a_container(alice):
    shipment = new_shipment(alice)

    created = new_container(
        alice,
        shipment["id"],
        number=" csqu3054383 ",
        iso_type="22g1",
        discharge_date="2026-05-01",
        free_days_override=0,
    )

    assert created == {
        "id": created["id"],
        "shipment_id": shipment["id"],
        "number": NUMBER,
        "iso_type": "22G1",
        "discharge_date": "2026-05-01",
        "gate_out_date": None,
        "free_days_override": 0,
    }
    assert alice.get(f"/api/shipments/{shipment['id']}").json()["containers"] == [created]

    url = f"/api/containers/{created['id']}"
    updated = alice.patch(url, json={"gate_out_date": "2026-05-01", "free_days_override": None})
    assert updated.status_code == 200
    assert updated.json()["gate_out_date"] == "2026-05-01"
    assert updated.json()["free_days_override"] is None

    assert alice.delete(url).status_code == 204
    assert alice.get(f"/api/shipments/{shipment['id']}").json()["containers"] == []


def test_deleting_a_shipment_deletes_its_containers(alice, db_session):
    shipment = new_shipment(alice)
    new_container(alice, shipment["id"])

    alice.delete(f"/api/shipments/{shipment['id']}")

    assert count(db_session, Container) == 0


# --- Validation ---


@pytest.mark.parametrize(
    "fields, field",
    [
        ({"carrier": "   "}, "carrier"),
        ({"carrier": "x" * 81}, "carrier"),
        ({"carrier": "ß" * 41}, "carrier"),  # 82 characters once upper-cased
        ({"carrier": "bad\u0000name"}, "carrier"),
        ({"carrier": None}, "carrier"),
        ({"bl_number": ""}, "bl_number"),
        ({"bl_number": "x" * 36}, "bl_number"),
        ({"vessel": "x" * 81}, "vessel"),
        ({"voyage": "x" * 21}, "voyage"),
        ({"pol_code": "CNSH"}, "pol_code"),
        ({"pod_code": "IN-SA"}, "pod_code"),
        ({"eta": "tomorrow"}, "eta"),
        ({"eta": "9999-12-31"}, "eta"),
        ({"incoterm": "FREE"}, "incoterm"),
        ({"owner_id": 1}, "owner_id"),
    ],
)
def test_invalid_shipments(alice, db_session, fields, field):
    response = alice.post("/api/shipments", json={**SHIPMENT, **fields})

    assert field in error_fields(response)
    assert count(db_session, Shipment) == 0


@pytest.mark.parametrize("missing", ["carrier", "bl_number"])
def test_shipment_required_fields(alice, missing):
    body = {key: value for key, value in SHIPMENT.items() if key != missing}

    assert missing in error_fields(alice.post("/api/shipments", json=body))


def test_an_unknown_port_code_is_accepted(alice):
    assert new_shipment(alice, pod_code="zzzzz")["pod_code"] == "ZZZZZ"


@pytest.mark.parametrize(
    "fields",
    [{"carrier": None}, {"bl_number": None}, {"carrier": " "}, {"id": 5}, {"containers": []}],
)
def test_invalid_shipment_updates(alice, fields):
    shipment = new_shipment(alice)

    assert alice.patch(f"/api/shipments/{shipment['id']}", json=fields).status_code == 422
    assert alice.get(f"/api/shipments/{shipment['id']}").json() == shipment


@pytest.mark.parametrize(
    "fields, field",
    [
        ({"number": "CSQU3054384"}, "number"),
        ({"number": None}, "number"),
        ({"iso_type": "22G"}, "iso_type"),
        ({"iso_type": "22G!"}, "iso_type"),
        ({"discharge_date": "2026-02-30"}, "discharge_date"),
        ({"discharge_date": "1999-12-31"}, "discharge_date"),
        ({"gate_out_date": "2026-05-01"}, "gate_out_date"),  # no discharge date
        ({"discharge_date": "2026-05-02", "gate_out_date": "2026-05-01"}, "gate_out_date"),
        ({"free_days_override": -1}, "free_days_override"),
        ({"free_days_override": 366}, "free_days_override"),
        ({"free_days_override": 2.5}, "free_days_override"),
        ({"free_days_override": True}, "free_days_override"),
        ({"shipment_id": 1}, "shipment_id"),
    ],
)
def test_invalid_containers(alice, db_session, fields, field):
    shipment = new_shipment(alice)

    response = alice.post(
        f"/api/shipments/{shipment['id']}/containers", json={"number": NUMBER, **fields}
    )

    assert field in error_fields(response)
    assert count(db_session, Container) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"discharge_date": None},  # gate-out stays, so it would have no discharge date
        {"discharge_date": "2026-05-11"},  # now after the stored gate-out
        {"gate_out_date": "2026-04-30"},  # before the stored discharge
        {"number": None},
        {"number": "CSQU3054384"},
    ],
)
def test_updates_are_checked_against_the_stored_values(alice, change):
    shipment = new_shipment(alice)
    container = new_container(
        alice, shipment["id"], discharge_date="2026-05-01", gate_out_date="2026-05-10"
    )

    response = alice.patch(f"/api/containers/{container['id']}", json=change)

    assert response.status_code == 422
    assert alice.get(f"/api/shipments/{shipment['id']}").json()["containers"] == [container]


@pytest.mark.parametrize("typed", ["csqu 305438-3", "CSQU 305438 3", "CSQU-305438-3"])
def test_a_container_number_typed_as_printed_is_stored_compact(alice, typed):
    shipment = new_shipment(alice)

    created = new_container(alice, shipment["id"], number=typed)
    assert created["number"] == NUMBER

    other = new_container(alice, shipment["id"], number=OTHER_NUMBER)
    patched = alice.patch(f"/api/containers/{other['id']}", json={"number": "mscu 663987-0"})
    assert patched.status_code == 200
    assert patched.json()["number"] == OTHER_NUMBER


@pytest.mark.parametrize("typed", ["CSQU 305438 4", "CSQU 305438 3 1", "CSQU.3054383"])
def test_a_spaced_number_still_gets_every_check(alice, typed):
    shipment = new_shipment(alice)

    response = alice.post(f"/api/shipments/{shipment['id']}/containers", json={"number": typed})

    assert "number" in error_fields(response)


def test_the_same_number_typed_two_ways_is_a_duplicate(alice):
    shipment = new_shipment(alice)
    new_container(alice, shipment["id"], number="CSQU 305438-3")

    url = f"/api/shipments/{shipment['id']}/containers"
    assert alice.post(url, json={"number": NUMBER}).status_code == 409


# --- Gate-out cannot be in the future (D49) ---

# 12:00 UTC on 10 May is already 02:00 on 11 May in Kiritimati (UTC+14), the first place a
# day starts: 11 May is the latest gate-out anyone can have had.
NOON_UTC = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)


@pytest.fixture
def fixed_now():
    app.dependency_overrides[get_now] = lambda: NOON_UTC
    yield NOON_UTC
    app.dependency_overrides.pop(get_now, None)


def test_a_gate_out_today_in_kiritimati_is_accepted(alice, fixed_now):
    shipment = new_shipment(alice)

    created = new_container(
        alice, shipment["id"], discharge_date="2026-05-01", gate_out_date="2026-05-11"
    )

    assert created["gate_out_date"] == "2026-05-11"


def test_a_gate_out_after_today_in_kiritimati_is_rejected(alice, db_session, fixed_now):
    shipment = new_shipment(alice)

    response = alice.post(
        f"/api/shipments/{shipment['id']}/containers",
        json={"number": NUMBER, "discharge_date": "2026-05-01", "gate_out_date": "2026-05-12"},
    )

    assert error_fields(response) == {"gate_out_date"}
    assert response.json()["detail"][0]["msg"] == "Gate-out cannot be in the future."
    assert count(db_session, Container) == 0


def test_a_future_discharge_date_is_still_fine(alice, fixed_now):
    shipment = new_shipment(alice)

    created = new_container(alice, shipment["id"], discharge_date="2026-06-30")

    assert created["discharge_date"] == "2026-06-30"


def test_a_patch_cannot_set_a_future_gate_out(alice, fixed_now):
    shipment = new_shipment(alice)
    container = new_container(alice, shipment["id"], discharge_date="2026-05-01")
    url = f"/api/containers/{container['id']}"

    too_late = alice.patch(url, json={"gate_out_date": "2026-05-12"})
    assert error_fields(too_late) == {"gate_out_date"}
    assert too_late.json()["detail"][0]["msg"] == "Gate-out cannot be in the future."
    assert alice.get(f"/api/shipments/{shipment['id']}").json()["containers"] == [container]

    assert alice.patch(url, json={"gate_out_date": "2026-05-11"}).status_code == 200


def test_a_patch_is_checked_after_merging_with_the_stored_gate_out(alice, db_session, fixed_now):
    shipment = new_shipment(alice)
    container = new_container(alice, shipment["id"], discharge_date="2026-05-01")
    # A stored future gate-out (written before this rule existed) is caught by the next change.
    db_session.execute(
        update(Container)
        .where(Container.id == container["id"])
        .values(gate_out_date=date(2026, 5, 20))
    )
    db_session.commit()

    response = alice.patch(f"/api/containers/{container['id']}", json={"free_days_override": 3})

    assert error_fields(response) == {"gate_out_date"}


# --- Per-account caps (D51) ---


def test_the_caps_match_the_decision():
    assert (caps.MAX_SHIPMENTS, caps.MAX_CONTAINERS, caps.MAX_RULES) == (200, 1000, 50)


def test_one_shipment_over_the_cap_is_409(alice, bob, db_session, monkeypatch):
    monkeypatch.setattr(caps, "MAX_SHIPMENTS", 2)
    new_shipment(alice, bl_number="ONE")
    new_shipment(alice, bl_number="TWO")

    response = alice.post("/api/shipments", json={**SHIPMENT, "bl_number": "THREE"})

    assert response.status_code == 409
    assert response.json() == {"detail": "Limit reached: an account can have at most 2 shipments."}
    assert count(db_session, Shipment) == 2
    new_shipment(bob)  # another account has its own allowance


def test_the_container_cap_counts_across_all_shipments(alice, bob, db_session, monkeypatch):
    monkeypatch.setattr(caps, "MAX_CONTAINERS", 3)
    first = new_shipment(alice, bl_number="ONE")
    second = new_shipment(alice, bl_number="TWO")
    new_container(alice, first["id"], number=NUMBER)
    new_container(alice, first["id"], number=OTHER_NUMBER)
    new_container(alice, second["id"], number=NUMBER)

    response = alice.post(
        f"/api/shipments/{second['id']}/containers", json={"number": OTHER_NUMBER}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Limit reached: an account can have at most 3 containers."}
    assert count(db_session, Container) == 3
    new_container(bob, new_shipment(bob)["id"])


def test_removing_one_makes_room_again(alice, monkeypatch):
    monkeypatch.setattr(caps, "MAX_SHIPMENTS", 1)
    first = new_shipment(alice, bl_number="ONE")
    assert alice.post("/api/shipments", json=SHIPMENT).status_code == 409

    alice.delete(f"/api/shipments/{first['id']}")

    new_shipment(alice)


def test_duplicates_are_409(alice):
    first = new_shipment(alice)
    second = new_shipment(alice, bl_number="BWL456")

    same = {"carrier": "  blue   wave lines ", "bl_number": "bwl123"}
    assert alice.post("/api/shipments", json=same).status_code == 409
    assert alice.patch(f"/api/shipments/{second['id']}", json=same).status_code == 409

    new_container(alice, first["id"])
    other = new_container(alice, first["id"], number=OTHER_NUMBER)
    url = f"/api/shipments/{first['id']}/containers"
    assert alice.post(url, json={"number": NUMBER}).status_code == 409
    patched = alice.patch(f"/api/containers/{other['id']}", json={"number": NUMBER})
    assert patched.status_code == 409


def test_the_same_numbers_are_fine_elsewhere(alice, bob):
    new_container(alice, new_shipment(alice)["id"])
    new_container(alice, new_shipment(alice, bl_number="SECOND")["id"])
    new_container(bob, new_shipment(bob)["id"])


# --- Access ---

ROUTES = [
    ("GET", "/api/ports"),
    ("GET", "/api/shipments"),
    ("POST", "/api/shipments"),
    ("GET", "/api/shipments/1"),
    ("PATCH", "/api/shipments/1"),
    ("DELETE", "/api/shipments/1"),
    ("POST", "/api/shipments/1/containers"),
    ("PATCH", "/api/containers/1"),
    ("DELETE", "/api/containers/1"),
]


@pytest.mark.parametrize("method, url", ROUTES)
def test_every_route_needs_a_login(client, method, url):
    assert client.request(method, url, json={}).status_code == 401


def test_lists_show_only_my_own(alice, bob):
    new_shipment(alice)

    assert bob.get("/api/shipments").json() == []


@pytest.mark.parametrize(
    "method, url, body",
    [
        ("GET", "/api/shipments/{shipment}", None),
        ("PATCH", "/api/shipments/{shipment}", {"vessel": "Mine now"}),
        ("DELETE", "/api/shipments/{shipment}", None),
        ("POST", "/api/shipments/{shipment}/containers", {"number": OTHER_NUMBER}),
        ("PATCH", "/api/containers/{container}", {"free_days_override": 9}),
        ("DELETE", "/api/containers/{container}", None),
    ],
)
def test_someone_elses_id_looks_like_a_missing_one(alice, bob, method, url, body):
    shipment = new_shipment(alice)
    container = new_container(alice, shipment["id"])
    before = alice.get(f"/api/shipments/{shipment['id']}").json()

    theirs = bob.request(
        method, url.format(shipment=shipment["id"], container=container["id"]), json=body
    )
    missing = bob.request(method, url.format(shipment=999_999, container=999_999), json=body)
    huge = bob.request(method, url.format(shipment=10**30, container=10**30), json=body)

    assert theirs.status_code == missing.status_code == huge.status_code == 404
    assert theirs.json() == missing.json() == huge.json()
    assert alice.get(f"/api/shipments/{shipment['id']}").json() == before
