"""Per-account caps (D51). Anyone can get a demo account without signing up, so every account
is kept small enough that one dashboard call stays fast on the 512 MB host."""

from fastapi import HTTPException
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Container, Document, FreeTimeRule, Shipment, User

MAX_SHIPMENTS = 200
MAX_CONTAINERS = 1000  # across all of the account's shipments
MAX_RULES = 50
MAX_DOCUMENTS = 20


def _check(db: Session, count: Select, limit: int, things: str) -> None:
    # Counted in the same request, before the insert. Two requests at the same moment can both
    # pass and leave the account one or two over: acceptable for a cap that only keeps accounts
    # small, and simpler than locking.
    if db.scalar(count) >= limit:
        raise HTTPException(409, f"Limit reached: an account can have at most {limit} {things}.")


def check_shipments(db: Session, user: User) -> None:
    count = select(func.count()).select_from(Shipment).where(Shipment.owner_id == user.id)
    _check(db, count, MAX_SHIPMENTS, "shipments")


def check_containers(db: Session, user: User, adding: int = 1) -> None:
    """`adding` is how many are about to be created (a confirmed B/L brings several)."""
    count = (
        select(func.count() + (adding - 1))
        .select_from(Container)
        .join(Container.shipment)
        .where(Shipment.owner_id == user.id)
    )
    _check(db, count, MAX_CONTAINERS, "containers")


def check_rules(db: Session, user: User) -> None:
    count = select(func.count()).select_from(FreeTimeRule).where(FreeTimeRule.owner_id == user.id)
    _check(db, count, MAX_RULES, "rules")


def check_documents(db: Session, user: User) -> None:
    count = select(func.count()).select_from(Document).where(Document.owner_id == user.id)
    _check(db, count, MAX_DOCUMENTS, "documents")
