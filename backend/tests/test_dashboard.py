"""GET /api/containers: demurrage computed on read, filtered and sorted."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import event

from app.dashboard import get_now
from app.iso6346 import is_container_number
from app.main import app

NOW = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)  # 10 May everywhere that matters here
TIERS = [
    {"from_day": 1, "to_day": 2, "daily_rate": "50.00"},
    {"from_day": 3, "to_day": None, "daily_rate": "100.00"},
]
RULE = {"free_days": 5, "count_from": "discharge_day", "currency": "USD", "tiers": TIERS}


@pytest.fixture(autouse=True)
def fixed_now():
    app.dependency_overrides[get_now] = lambda: NOW
    yield


def numbers(count):
    found = []
    for serial in range(1, 10_000):
        number = f"ZZZU{serial:06d}"
        for digit in range(10):
            if is_container_number(number + str(digit)):
                found.append(number + str(digit))
                break
        if len(found) == count:
            return found
    raise AssertionError


def add_rule(client, **fields):
    response = client.post("/api/rules", json={**RULE, **fields})
    assert response.status_code == 201, response.text


def add_shipment(client, bl="B1", **fields):
    response = client.post(
        "/api/shipments", json={"carrier": "Blue Wave", "bl_number": bl, **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_container(client, shipment_id, number, **fields):
    response = client.post(
        f"/api/shipments/{shipment_id}/containers", json={"number": number, **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def listing(client, query=""):
    response = client.get(f"/api/containers{query}")
    assert response.status_code == 200, response.text
    return response.json()


def by_number(items):
    return {item["number"]: item for item in items}


def test_each_status(alice):
    add_rule(alice)
    shipment = add_shipment(alice, pod_code="USLAX", vessel="MV One")
    n = numbers(6)
    add_container(alice, shipment, n[0])  # no discharge date
    add_container(alice, shipment, n[1], discharge_date="2026-05-10")  # 4 days left -> safe
    add_container(alice, shipment, n[2], discharge_date="2026-05-07")  # 1 day left -> at risk
    add_container(alice, shipment, n[3], discharge_date="2026-05-01")  # last free day 5 May
    add_container(
        alice, shipment, n[4], discharge_date="2026-05-01", gate_out_date="2026-05-03"
    )  # closed
    other = add_shipment(alice, bl="B2", carrier="Other Line")
    add_container(alice, other, n[5], discharge_date="2026-05-01")  # same default rule

    items = by_number(listing(alice))

    assert items[n[0]]["status"] == "needs_discharge_date"
    assert items[n[0]]["free_days"] == 5 and items[n[0]]["cost"] is None
    assert items[n[1]]["status"] == "safe" and items[n[1]]["days_left"] == 4
    assert items[n[2]]["status"] == "at_risk" and items[n[2]]["days_left"] == 1
    overdue = items[n[3]]
    assert overdue["status"] == "overdue"
    assert overdue["last_free_day"] == "2026-05-05"
    assert overdue["days_left"] == -5
    assert overdue["chargeable_days"] == 5
    assert overdue["cost"] == "400.00"  # 2 x 50 + 3 x 100
    assert overdue["currency"] == "USD"
    assert overdue["free_days_source"] == "rule"
    assert overdue["today"] == "2026-05-10"
    assert overdue["timezone_assumed"] is False
    assert overdue["bl_number"] == "B1" and overdue["carrier"] == "BLUE WAVE"
    assert overdue["vessel"] == "MV One" and overdue["pod_code"] == "USLAX"
    assert overdue["shipment_id"] == shipment
    assert items[n[4]]["status"] == "closed" and items[n[4]]["days_left"] is None
    assert items[n[4]]["chargeable_days"] == 0
    assert items[n[5]]["status"] == "overdue"


def test_needs_rule_when_nothing_matches(alice):
    add_rule(alice, carrier="Someone Else")
    shipment = add_shipment(alice)
    number = numbers(1)[0]
    add_container(alice, shipment, number, discharge_date="2026-05-01", free_days_override=3)

    item = listing(alice)[0]

    assert item["status"] == "needs_rule"
    assert item["free_days"] == 3 and item["free_days_source"] == "user"
    assert item["cost"] is None and item["last_free_day"] is None and item["currency"] is None


def test_rule_precedence_and_override(alice):
    add_rule(alice, free_days=1)
    add_rule(alice, carrier="Blue Wave", free_days=2)
    add_rule(alice, carrier="Blue Wave", port_code="INNSA", free_days=3)
    add_rule(alice, carrier="Blue Wave", port_code="INNSA", equipment_type="22G1", free_days=4)
    first, second, third = numbers(3)
    s1 = add_shipment(alice, bl="S1", pod_code="INNSA")
    add_container(alice, s1, first, iso_type="22G1", discharge_date="2026-05-01")
    add_container(alice, s1, second, iso_type="45G1", discharge_date="2026-05-01")
    add_container(
        alice, s1, third, iso_type="22G1", discharge_date="2026-05-01", free_days_override=9
    )
    s2 = add_shipment(alice, bl="S2", pod_code="SGSIN")
    fourth, fifth = numbers(5)[3:]
    add_container(alice, s2, fourth, discharge_date="2026-05-01")
    s3 = add_shipment(alice, bl="S3", carrier="Unknown Line")
    add_container(alice, s3, fifth, discharge_date="2026-05-01")

    items = by_number(listing(alice))

    assert items[first]["free_days"] == 4
    assert items[second]["free_days"] == 3
    assert items[third]["free_days"] == 9 and items[third]["free_days_source"] == "user"
    assert items[third]["currency"] == "USD"  # the rule still supplies the rest
    assert items[fourth]["free_days"] == 2
    assert items[fifth]["free_days"] == 1


def test_the_port_timezone_decides_today(alice):
    add_rule(alice)
    late = datetime(2026, 5, 10, 19, 0, tzinfo=UTC)  # already 11 May in India, 10 May in LA
    app.dependency_overrides[get_now] = lambda: late
    first, second, third = numbers(3)
    india = add_shipment(alice, bl="IN", pod_code="INNSA")
    add_container(alice, india, first, discharge_date="2026-05-07")
    la = add_shipment(alice, bl="LA", pod_code="USLAX")
    add_container(alice, la, second, discharge_date="2026-05-07")
    unknown = add_shipment(alice, bl="XX", pod_code="ZZZZZ")
    add_container(alice, unknown, third, discharge_date="2026-05-07")

    items = by_number(listing(alice))

    assert (items[first]["today"], items[first]["days_left"]) == ("2026-05-11", 0)
    assert items[first]["timezone_assumed"] is False
    assert (items[second]["today"], items[second]["days_left"]) == ("2026-05-10", 1)
    assert (items[third]["today"], items[third]["timezone_assumed"]) == ("2026-05-10", True)


def test_a_missing_port_assumes_utc(alice):
    add_rule(alice)
    add_container(alice, add_shipment(alice), numbers(1)[0], discharge_date="2026-05-06")

    item = listing(alice)[0]

    assert item["timezone_assumed"] is True and item["today"] == "2026-05-10"


def test_filter_and_bad_values(alice):
    add_rule(alice)
    shipment = add_shipment(alice)
    first, second = numbers(2)
    add_container(alice, shipment, first, discharge_date="2026-05-10")
    add_container(alice, shipment, second)

    assert [i["number"] for i in listing(alice, "?status=safe")] == [first]
    assert [i["number"] for i in listing(alice, "?status=needs_discharge_date")] == [second]
    assert listing(alice, "?status=overdue") == []
    assert alice.get("/api/containers?status=nonsense").status_code == 422
    assert alice.get("/api/containers?sort=nonsense").status_code == 422


def test_sorting(alice):
    add_rule(alice)
    add_rule(alice, carrier="Euro Line", currency="EUR")
    n = numbers(7)
    s = add_shipment(alice, bl="S")
    e = add_shipment(alice, bl="E", carrier="Euro Line")
    add_container(alice, s, n[0], discharge_date="2026-05-10")  # safe, 4 days left
    add_container(alice, s, n[1], discharge_date="2026-05-07")  # at risk, 1 day left
    add_container(alice, s, n[2], discharge_date="2026-05-01")  # overdue by 5 days, 400 USD
    add_container(alice, s, n[3], discharge_date="2026-04-01")  # overdue by 35 days, 3400 USD
    add_container(alice, s, n[4])  # needs a discharge date
    add_container(alice, s, n[5], discharge_date="2026-05-01", gate_out_date="2026-05-02")
    add_container(alice, e, n[6], discharge_date="2026-05-01")  # overdue by 5 days, 400 EUR

    def order(query):
        return [item["number"] for item in listing(alice, query)]

    # Status rank, then fewest days left, then id.
    urgent = [n[3], n[2], n[6], n[1], n[4], n[0], n[5]]
    assert order("") == urgent
    assert order("?sort=urgency") == urgent
    # Earliest last free day first; the unknown one last; ties by id.
    assert order("?sort=last_free_day") == [n[3], n[2], n[5], n[6], n[1], n[0], n[4]]
    # Grouped by currency (EUR, USD), the largest amount first, the unknown one last.
    assert order("?sort=cost") == [n[6], n[3], n[2], n[0], n[1], n[5], n[4]]


def test_ties_break_by_id(alice):
    add_rule(alice)
    shipment = add_shipment(alice)
    first, second = numbers(2)
    add_container(alice, shipment, second, discharge_date="2026-05-09")
    add_container(alice, shipment, first, discharge_date="2026-05-09")

    assert [i["number"] for i in listing(alice)] == [second, first]


def test_my_rules_never_apply_to_another_users_containers(alice, bob):
    add_rule(alice)
    shipment = add_shipment(bob)
    add_container(bob, shipment, numbers(1)[0], discharge_date="2026-05-01")

    assert listing(bob)[0]["status"] == "needs_rule"
    assert listing(alice) == []


def test_requires_a_login(client):
    assert client.get("/api/containers").status_code == 401


def count_statements(engine, call):
    statements = []

    def record(conn, cursor, statement, *rest):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        call()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return len(statements)


def test_the_number_of_queries_does_not_depend_on_the_data(alice, engine):
    add_rule(alice)
    add_rule(alice, carrier="Blue Wave", port_code="INNSA")
    one = numbers(21)
    s = add_shipment(alice, bl="FIRST", pod_code="INNSA")
    add_container(alice, s, one[0], discharge_date="2026-05-01")
    few = count_statements(engine, lambda: listing(alice))

    for index, carrier in enumerate(["Blue Wave", "Euro Line", "Blue Wave", "Other"]):
        shipment = add_shipment(
            alice,
            bl=f"B{index}",
            carrier=carrier,
            pod_code=["INNSA", "USLAX", "SGSIN", None][index],
        )
        for number in one[1 + index * 5 : 6 + index * 5]:
            add_container(alice, shipment, number, discharge_date="2026-04-20")
    assert len(listing(alice)) == 21
    many = count_statements(engine, lambda: listing(alice))

    assert few == many
    assert many <= 6
