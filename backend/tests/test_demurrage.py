"""The demurrage rules of SPEC, as tables. Pure logic: no database, no clock."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.demurrage import Rule, Tier, assess, today_in, validate_tiers


def tier(from_day, to_day, rate):
    return Tier(from_day, to_day, Decimal(rate))


def rule(free_days=5, count_from="discharge_day", tiers=None, currency="USD"):
    return Rule(free_days, count_from, currency, tuple(tiers or [tier(1, None, "100.00")]))


TIERED = [tier(1, 3, "50.00"), tier(4, 7, "80.50"), tier(8, None, "120.25")]

DISCHARGE = date(2026, 3, 10)  # with 5 free days from discharge day, the last free day is 14 March
LAST_FREE = date(2026, 3, 14)


def test_today_on_the_last_free_day_is_at_risk_and_free():
    result = assess(DISCHARGE, None, rule(), None, LAST_FREE)

    assert result.status == "at_risk"
    assert result.free_days == 5
    assert result.free_days_source == "rule"
    assert result.last_free_day == LAST_FREE
    assert result.days_left == 0
    assert result.chargeable_days == 0
    assert result.cost == Decimal("0.00")
    assert result.currency == "USD"


def test_gate_out_on_the_last_free_day_costs_nothing():
    result = assess(DISCHARGE, LAST_FREE, rule(), None, date(2026, 6, 1))

    assert result.status == "closed"
    assert result.days_left is None
    assert result.chargeable_days == 0
    assert result.cost == Decimal("0.00")


def test_one_day_after_the_last_free_day():
    result = assess(DISCHARGE, None, rule(), None, LAST_FREE + timedelta(days=1))

    assert result.status == "overdue"
    assert result.days_left == -1
    assert result.chargeable_days == 1
    assert result.cost == Decimal("100.00")


def test_gate_out_one_day_late_stays_closed_with_that_cost():
    gate_out = LAST_FREE + timedelta(days=1)

    result = assess(DISCHARGE, gate_out, rule(), None, date(2026, 12, 1))

    assert (result.status, result.chargeable_days, result.cost) == ("closed", 1, Decimal("100"))


@pytest.mark.parametrize(
    "count_from, last_free_day",
    [("discharge_day", date(2026, 3, 14)), ("next_day", date(2026, 3, 15))],
)
def test_both_count_from_values(count_from, last_free_day):
    result = assess(DISCHARGE, None, rule(count_from=count_from), None, DISCHARGE)

    assert result.last_free_day == last_free_day


@pytest.mark.parametrize(
    "free_days, count_from, last_free_day, chargeable",
    [
        (0, "discharge_day", date(2026, 3, 9), 1),  # the discharge day itself is charged
        (1, "discharge_day", date(2026, 3, 10), 0),
        (0, "next_day", date(2026, 3, 10), 0),
        (1, "next_day", date(2026, 3, 11), 0),
    ],
)
def test_zero_and_one_free_day(free_days, count_from, last_free_day, chargeable):
    result = assess(DISCHARGE, None, rule(free_days, count_from), None, DISCHARGE)

    assert result.free_days == free_days
    assert result.last_free_day == last_free_day
    assert result.chargeable_days == chargeable


@pytest.mark.parametrize("override", [0, 2, 20])
def test_the_override_replaces_only_the_free_days(override):
    result = assess(
        DISCHARGE, None, rule(count_from="next_day", currency="INR"), override, DISCHARGE
    )

    assert result.free_days == override
    assert result.free_days_source == "user"
    assert result.last_free_day == DISCHARGE + timedelta(days=override)
    assert result.currency == "INR"


def test_an_override_without_a_rule_still_needs_a_rule():
    result = assess(DISCHARGE, None, None, 7, DISCHARGE)

    assert result.status == "needs_rule"
    assert (result.free_days, result.free_days_source) == (7, "user")
    assert result.last_free_day is None
    assert result.days_left is None
    assert result.chargeable_days is None
    assert result.cost is None
    assert result.currency is None


@pytest.mark.parametrize(
    "chargeable, cost",
    [
        (1, "50.00"),
        (3, "150.00"),  # end of tier 1
        (4, "230.50"),  # first day of tier 2
        (7, "472.00"),  # end of tier 2
        (8, "592.25"),  # first day of the open tier
        (373, "44483.50"),  # a long overstay: 472 + 366 * 120.25
    ],
)
def test_each_tier_boundary(chargeable, cost):
    today = LAST_FREE + timedelta(days=chargeable)

    result = assess(DISCHARGE, None, rule(tiers=TIERED), None, today)

    assert result.chargeable_days == chargeable
    assert isinstance(result.cost, Decimal)
    assert result.cost == Decimal(cost)


def test_cents_do_not_drift():
    result = assess(
        DISCHARGE,
        None,
        rule(tiers=[tier(1, None, "0.10")]),
        None,
        LAST_FREE + timedelta(days=3),
    )

    assert str(result.cost) == "0.30"


def test_missing_discharge_date():
    result = assess(None, None, rule(), None, DISCHARGE)

    assert result.status == "needs_discharge_date"
    assert (result.free_days, result.free_days_source) == (5, "rule")
    assert result.last_free_day is None
    assert result.days_left is None
    assert result.chargeable_days is None
    assert result.cost is None


def test_missing_rule():
    result = assess(DISCHARGE, None, None, None, DISCHARGE)

    assert result.status == "needs_rule"
    assert result.free_days is None
    assert result.free_days_source is None
    assert result.cost is None


@pytest.mark.parametrize(
    "discharge, gate_out, with_rule, status",
    [
        (None, None, False, "needs_discharge_date"),
        (None, DISCHARGE, True, "needs_discharge_date"),
        (DISCHARGE, DISCHARGE, False, "needs_rule"),
        (DISCHARGE, date(2026, 5, 1), True, "closed"),  # late, but it has left
    ],
)
def test_status_precedence(discharge, gate_out, with_rule, status):
    result = assess(discharge, gate_out, rule() if with_rule else None, None, date(2026, 6, 1))

    assert result.status == status


@pytest.mark.parametrize(
    "days_left, status", [(4, "safe"), (3, "at_risk"), (0, "at_risk"), (-1, "overdue")]
)
def test_days_left_thresholds(days_left, status):
    result = assess(DISCHARGE, None, rule(), None, LAST_FREE - timedelta(days=days_left))

    assert (result.days_left, result.status) == (days_left, status)


@pytest.mark.parametrize(
    "discharge, free_days, last_free_day",
    [
        (date(2026, 1, 30), 3, date(2026, 2, 1)),
        (date(2026, 12, 30), 4, date(2027, 1, 2)),
        (date(2028, 2, 28), 2, date(2028, 2, 29)),
        (date(2028, 2, 28), 3, date(2028, 3, 1)),
        (date(2027, 2, 28), 2, date(2027, 3, 1)),
    ],
)
def test_month_year_and_leap_day_boundaries(discharge, free_days, last_free_day):
    result = assess(discharge, None, rule(free_days), None, discharge)

    assert result.last_free_day == last_free_day


@pytest.mark.parametrize(
    "zone, now, expected",
    [
        # India is UTC+05:30, so its day starts at 18:30 UTC.
        ("Asia/Kolkata", datetime(2026, 3, 10, 18, 29, tzinfo=UTC), date(2026, 3, 10)),
        ("Asia/Kolkata", datetime(2026, 3, 10, 18, 31, tzinfo=UTC), date(2026, 3, 11)),
        # Los Angeles is UTC-08:00 in January.
        ("America/Los_Angeles", datetime(2026, 1, 10, 7, 59, tzinfo=UTC), date(2026, 1, 9)),
        ("America/Los_Angeles", datetime(2026, 1, 10, 8, 1, tzinfo=UTC), date(2026, 1, 10)),
        ("UTC", datetime(2026, 1, 10, 23, 59, tzinfo=UTC), date(2026, 1, 10)),
    ],
)
def test_today_depends_on_the_port_timezone(zone, now, expected):
    assert today_in(zone, now) == expected


def test_today_refuses_a_time_without_a_zone():
    with pytest.raises(ValueError):
        today_in("UTC", datetime(2026, 1, 10, 12, 0))


@pytest.mark.parametrize(
    "tiers",
    [
        [tier(1, None, "10")],
        [tier(1, 1, "0"), tier(2, None, "10")],
        TIERED,
    ],
)
def test_valid_tiers(tiers):
    validate_tiers(tiers)


@pytest.mark.parametrize(
    "tiers, message",
    [
        ([], "at least one"),
        ([tier(2, None, "10")], "start at day 1"),
        ([tier(1, 3, "10"), tier(5, None, "10")], "start at day 4"),  # gap
        ([tier(1, 3, "10"), tier(3, None, "10")], "start at day 4"),  # overlap
        ([tier(1, 3, "10")], "last tier"),
        ([tier(1, None, "10"), tier(2, None, "10")], "Only the last"),
        ([tier(1, 3, "10"), tier(4, 3, "10"), tier(4, None, "10")], "before it starts"),
        ([tier(1, None, "-0.01")], "negative"),
        ([tier(1, None, "NaN")], "negative"),
    ],
)
def test_invalid_tiers(tiers, message):
    with pytest.raises(ValueError, match=message):
        validate_tiers(tiers)
