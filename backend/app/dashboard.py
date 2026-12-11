"""The dashboard list: containers with demurrage computed on read (never stored)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.auth import CurrentUser, DbSession
from app.common import Output
from app.demurrage import Result, Rule, Status, Tier, assess, pick_rule, today_in
from app.models import Container, FreeTimeRule, Port, Shipment

router = APIRouter(tags=["dashboard"])

# Most urgent first.
URGENCY: list[Status] = [
    "overdue",
    "at_risk",
    "needs_discharge_date",
    "needs_rule",
    "safe",
    "closed",
]


def get_now() -> datetime:
    """A dependency, so tests can fix the clock."""
    return datetime.now(UTC)


class ContainerRow(Output):
    id: int
    number: str
    iso_type: str | None
    discharge_date: date | None
    gate_out_date: date | None
    free_days_override: int | None
    shipment_id: int
    bl_number: str
    carrier: str
    vessel: str | None
    pod_code: str | None
    status: Status
    free_days: int | None
    free_days_source: Literal["user", "rule"] | None
    last_free_day: date | None
    days_left: int | None
    chargeable_days: int | None
    cost: Decimal | None
    currency: str | None
    today: date
    timezone_assumed: bool


def to_rule(row: FreeTimeRule) -> Rule:
    tiers = tuple(Tier(t.from_day, t.to_day, t.daily_rate) for t in row.tiers)
    return Rule(row.free_days, row.count_from, row.currency, tiers)


def sort_key(sort: str, row: ContainerRow):
    # None sorts last: the first element of each tuple is "is it unknown".
    if sort == "last_free_day":
        return (row.last_free_day is None, row.last_free_day or date.min, row.id)
    if sort == "cost":
        # Amounts are only compared within one currency; currencies are never converted.
        cost = row.cost if row.cost is not None else Decimal(0)
        return (row.cost is None, row.currency or "", -cost, row.id)
    return (
        URGENCY.index(row.status),
        row.days_left is None,
        row.days_left if row.days_left is not None else 0,
        row.id,
    )


@router.get("/containers", response_model=list[ContainerRow])
def list_containers(
    user: CurrentUser,
    db: DbSession,
    now: Annotated[datetime, Depends(get_now)],
    status: Status | None = None,
    sort: Literal["urgency", "last_free_day", "cost"] = Query("urgency"),
):
    # Three queries however many containers there are: containers, rules (+tiers), ports.
    containers = db.execute(
        select(Container, Shipment)
        .join(Container.shipment)
        .where(Shipment.owner_id == user.id)
        .order_by(Container.id)
    ).all()
    rules = db.scalars(
        select(FreeTimeRule)
        .where(FreeTimeRule.owner_id == user.id)
        .options(selectinload(FreeTimeRule.tiers))
    ).all()
    converted = {row.id: to_rule(row) for row in rules}
    codes = {shipment.pod_code for _, shipment in containers if shipment.pod_code}
    zones = dict(db.execute(select(Port.code, Port.timezone).where(Port.code.in_(codes))).all())

    rows = []
    for container, shipment in containers:
        zone = zones.get(shipment.pod_code)
        today = today_in(zone or "UTC", now)
        picked = pick_rule(rules, shipment.carrier, shipment.pod_code, container.iso_type)
        result: Result = assess(
            container.discharge_date,
            container.gate_out_date,
            converted[picked.id] if picked else None,
            container.free_days_override,
            today,
        )
        rows.append(
            ContainerRow(
                id=container.id,
                number=container.number,
                iso_type=container.iso_type,
                discharge_date=container.discharge_date,
                gate_out_date=container.gate_out_date,
                free_days_override=container.free_days_override,
                shipment_id=shipment.id,
                bl_number=shipment.bl_number,
                carrier=shipment.carrier,
                vessel=shipment.vessel,
                pod_code=shipment.pod_code,
                today=today,
                timezone_assumed=zone is None,
                **vars(result),
            )
        )
    if status:
        rows = [row for row in rows if row.status == status]
    return sorted(rows, key=lambda row: sort_key(sort, row))
