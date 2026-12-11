"""The demurrage rules from SPEC. Pure logic: no database, no web framework, no clock.

The caller passes "today", so every result can be reproduced in a test.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

AT_RISK_DAYS = 3

Status = Literal["needs_discharge_date", "needs_rule", "closed", "overdue", "at_risk", "safe"]
CountFrom = Literal["discharge_day", "next_day"]


@dataclass(frozen=True)
class Tier:
    """The daily rate for chargeable days from_day to to_day (inclusive; None = no end)."""

    from_day: int
    to_day: int | None
    daily_rate: Decimal


@dataclass(frozen=True)
class Rule:
    free_days: int
    count_from: CountFrom
    currency: str
    tiers: tuple[Tier, ...]


@dataclass(frozen=True)
class Result:
    """None means unknown or not applicable. It is never replaced by zero."""

    status: Status
    free_days: int | None = None
    free_days_source: Literal["user", "rule"] | None = None
    last_free_day: date | None = None
    days_left: int | None = None
    chargeable_days: int | None = None
    cost: Decimal | None = None
    currency: str | None = None


def validate_tiers(tiers: Sequence[Tier]) -> None:
    """Every chargeable day must have exactly one rate (D40)."""
    if not tiers:
        raise ValueError("A rule needs at least one rate tier")
    next_day = 1
    for number, tier in enumerate(tiers, start=1):
        if tier.from_day != next_day:
            raise ValueError(f"Tier {number} must start at day {next_day}")
        if not tier.daily_rate.is_finite() or tier.daily_rate < 0:
            raise ValueError(f"Tier {number}: the daily rate cannot be negative")
        if number == len(tiers):
            if tier.to_day is not None:
                raise ValueError("The last tier must have no end day")
        else:
            if tier.to_day is None:
                raise ValueError("Only the last tier can have no end day")
            if tier.to_day < tier.from_day:
                raise ValueError(f"Tier {number} ends before it starts")
            next_day = tier.to_day + 1


def _cost(tiers: Sequence[Tier], chargeable_days: int) -> Decimal:
    total = Decimal("0.00")
    for tier in tiers:
        last = chargeable_days if tier.to_day is None else min(tier.to_day, chargeable_days)
        total += tier.daily_rate * max(0, last - tier.from_day + 1)
    return total


def assess(
    discharge_date: date | None,
    gate_out_date: date | None,
    rule: Rule | None,
    free_days_override: int | None,
    today: date,
) -> Result:
    # The override replaces only the number of free days (D39).
    if free_days_override is not None:
        free_days, source = free_days_override, "user"
    elif rule is not None:
        free_days, source = rule.free_days, "rule"
    else:
        free_days, source = None, None
    currency = rule.currency if rule else None
    known = {"free_days": free_days, "free_days_source": source, "currency": currency}

    if discharge_date is None:
        return Result("needs_discharge_date", **known)
    if rule is None:
        return Result("needs_rule", **known)

    clock_start = discharge_date + timedelta(days=1 if rule.count_from == "next_day" else 0)
    last_free_day = clock_start + timedelta(days=free_days - 1)
    end_date = gate_out_date or today
    chargeable_days = max(0, (end_date - last_free_day).days)

    days_left = None
    if gate_out_date is not None:
        status = "closed"
    else:
        days_left = (last_free_day - today).days
        if days_left < 0:
            status = "overdue"
        elif days_left <= AT_RISK_DAYS:
            status = "at_risk"
        else:
            status = "safe"

    return Result(
        status,
        last_free_day=last_free_day,
        days_left=days_left,
        chargeable_days=chargeable_days,
        cost=_cost(rule.tiers, chargeable_days),
        **known,
    )


def today_in(timezone_name: str, now_utc: datetime) -> date:
    """The calendar date at a port at this moment."""
    if now_utc.tzinfo is None:
        raise ValueError("now_utc must carry a timezone")
    return now_utc.astimezone(ZoneInfo(timezone_name)).date()


class Scoped(Protocol):
    carrier: str | None
    port_code: str | None
    equipment_type: str | None


def pick_rule[R: Scoped](
    rules: Iterable[R], carrier: str, port_code: str | None, equipment_type: str | None
) -> R | None:
    """The most specific rule that applies, in the order SPEC gives."""
    by_scope = {(r.carrier, r.port_code, r.equipment_type): r for r in rules}
    for scope in (
        (carrier, port_code, equipment_type),
        (carrier, port_code, None),
        (carrier, None, None),
        (None, None, None),
    ):
        if scope in by_scope:
            return by_scope[scope]
    return None
