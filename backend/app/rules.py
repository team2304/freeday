"""Free-time rules and their rate tiers. Every query is filtered by the owner."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import caps
from app.auth import CurrentUser, DbSession
from app.common import Input, Output, check_id, invalid, not_found, save
from app.demurrage import CountFrom, Tier, validate_tiers
from app.fields import Carrier, Currency, EquipmentType, FreeDays, PortCode
from app.models import FreeTimeRule, RateTier, User

router = APIRouter(prefix="/rules", tags=["rules"])

DUPLICATE_RULE = "You already have a rule for this carrier, port and equipment type."

TierDay = Annotated[int, Field(ge=1, le=100_000, strict=True)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class TierIn(Input):
    from_day: TierDay
    to_day: TierDay | None = None
    daily_rate: Money


Tiers = Annotated[list[TierIn], Field(max_length=20)]


class RuleCreate(Input):
    carrier: Carrier | None = None
    port_code: PortCode | None = None
    equipment_type: EquipmentType | None = None
    free_days: FreeDays
    count_from: CountFrom
    currency: Currency
    tiers: Tiers


class RuleUpdate(RuleCreate):
    # Omitted means unchanged. Only the three scope fields may be cleared with null.
    free_days: FreeDays = None
    count_from: CountFrom = None
    currency: Currency = None
    tiers: Tiers = None


class TierOut(Output):
    from_day: int
    to_day: int | None
    daily_rate: Decimal


class RuleOut(Output):
    id: int
    carrier: str | None
    port_code: str | None
    equipment_type: str | None
    free_days: int
    count_from: CountFrom
    currency: str
    tiers: list[TierOut]


def check_scope(carrier: str | None, port_code: str | None, equipment_type: str | None) -> None:
    """Allowed: default, carrier, carrier+port, carrier+port+equipment (D42)."""
    if port_code and not carrier:
        raise invalid("port_code", "A port rule also needs a carrier")
    if equipment_type and not (carrier and port_code):
        raise invalid("equipment_type", "An equipment rule also needs a carrier and a port")


def build_tiers(tiers: list[TierIn]) -> list[RateTier]:
    try:
        validate_tiers([Tier(t.from_day, t.to_day, t.daily_rate) for t in tiers])
    except ValueError as error:
        raise invalid("tiers", str(error)) from None
    return [RateTier(**tier.model_dump()) for tier in tiers]


def get_rule(db: Session, user: User, rule_id: int) -> FreeTimeRule:
    check_id(rule_id)
    rule = db.scalar(
        select(FreeTimeRule)
        .where(FreeTimeRule.id == rule_id, FreeTimeRule.owner_id == user.id)
        .options(selectinload(FreeTimeRule.tiers))
    )
    if rule is None:
        raise not_found()
    return rule


@router.get("", response_model=list[RuleOut])
def list_rules(user: CurrentUser, db: DbSession):
    query = (
        select(FreeTimeRule)
        .where(FreeTimeRule.owner_id == user.id)
        .options(selectinload(FreeTimeRule.tiers))
        .order_by(FreeTimeRule.id)
    )
    return db.scalars(query).all()


@router.post("", status_code=201, response_model=RuleOut)
def create_rule(body: RuleCreate, user: CurrentUser, db: DbSession):
    check_scope(body.carrier, body.port_code, body.equipment_type)
    caps.check_rules(db, user)
    rule = FreeTimeRule(owner_id=user.id, **body.model_dump(exclude={"tiers"}))
    rule.tiers = build_tiers(body.tiers)
    db.add(rule)
    save(db, DUPLICATE_RULE)
    db.refresh(rule)  # show the rates as stored, with two decimals
    return rule


@router.patch("/{rule_id}", response_model=RuleOut)
def update_rule(rule_id: int, body: RuleUpdate, user: CurrentUser, db: DbSession):
    rule = get_rule(db, user, rule_id)
    changes = body.model_dump(exclude_unset=True, exclude={"tiers"})
    # Check the whole result before touching the object, so a failure changes nothing.
    check_scope(
        changes.get("carrier", rule.carrier),
        changes.get("port_code", rule.port_code),
        changes.get("equipment_type", rule.equipment_type),
    )
    tiers = build_tiers(body.tiers) if "tiers" in body.model_fields_set else None
    for name, value in changes.items():
        setattr(rule, name, value)
    if tiers is not None:
        rule.tiers = tiers  # the old ones are deleted in the same transaction
    save(db, DUPLICATE_RULE)
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, user: CurrentUser, db: DbSession) -> None:
    db.delete(get_rule(db, user, rule_id))
    db.commit()
