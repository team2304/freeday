"""Ports, shipments and containers. Every query is filtered by the owner."""

from datetime import date, datetime

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import caps
from app.auth import CurrentUser, DbSession
from app.common import Input, Now, Output, check_id, invalid, not_found, save
from app.demurrage import today_in
from app.fields import (
    BlNumber,
    Carrier,
    ContainerNumber,
    Day,
    EquipmentType,
    FreeDays,
    Incoterm,
    PortCode,
    text,
)
from app.models import Container, Document, Port, Shipment, User

router = APIRouter(tags=["shipments"])


class ShipmentCreate(Input):
    carrier: Carrier
    bl_number: BlNumber
    vessel: text(80) | None = None
    voyage: text(20) | None = None
    pol_code: PortCode | None = None
    pod_code: PortCode | None = None
    eta: Day | None = None
    incoterm: Incoterm | None = None


class ShipmentUpdate(ShipmentCreate):
    # Omitted means unchanged. Defaults are not validated, but an explicit null is rejected.
    carrier: Carrier = None
    bl_number: BlNumber = None


class ContainerCreate(Input):
    number: ContainerNumber
    iso_type: EquipmentType | None = None
    discharge_date: Day | None = None
    gate_out_date: Day | None = None
    free_days_override: FreeDays | None = None


class ContainerUpdate(ContainerCreate):
    number: ContainerNumber = None


class PortOut(Output):
    code: str
    name: str
    timezone: str


class ContainerOut(Output):
    id: int
    shipment_id: int
    number: str
    iso_type: str | None
    discharge_date: date | None
    gate_out_date: date | None
    free_days_override: int | None


class ShipmentSummary(Output):
    id: int
    carrier: str
    bl_number: str
    vessel: str | None
    voyage: str | None
    pol_code: str | None
    pod_code: str | None
    eta: date | None
    incoterm: str | None


class ShipmentOut(ShipmentSummary):
    containers: list[ContainerOut]
    document_id: int | None = None  # the reviewed B/L it came from (D59); None if typed in


def get_shipment(db: Session, user: User, shipment_id: int) -> Shipment:
    """The one way to load a shipment: someone else's looks exactly like a missing one."""
    check_id(shipment_id)
    shipment = db.scalar(
        select(Shipment)
        .where(Shipment.id == shipment_id, Shipment.owner_id == user.id)
        .options(selectinload(Shipment.containers))
    )
    if shipment is None:
        raise not_found()
    return shipment


def get_container(db: Session, user: User, container_id: int) -> Container:
    check_id(container_id)
    container = db.scalar(
        select(Container)
        .join(Container.shipment)
        .where(Container.id == container_id, Shipment.owner_id == user.id)
    )
    if container is None:
        raise not_found()
    return container


# The first place on Earth where a new day starts (UTC+14). A gate-out later than today there
# has not happened anywhere yet (D49). Discharge dates may be in the future: a planned arrival.
EARLIEST_ZONE = "Pacific/Kiritimati"


def check_dates(discharge_date: date | None, gate_out_date: date | None, now: datetime) -> None:
    if gate_out_date is None:
        return
    if gate_out_date > today_in(EARLIEST_ZONE, now):
        problem = "Gate-out cannot be in the future."
    elif discharge_date is None:
        problem = "A gate-out date needs a discharge date"
    elif gate_out_date < discharge_date:
        problem = "Gate-out cannot be before discharge"
    else:
        return
    raise invalid("gate_out_date", problem)


DUPLICATE_SHIPMENT = "You already have a shipment with this carrier and B/L number."
DUPLICATE_CONTAINER = "This shipment already has a container with this number."


@router.get("/ports", response_model=list[PortOut])
def list_ports(user: CurrentUser, db: DbSession):
    return db.scalars(select(Port).order_by(Port.name)).all()


@router.get("/shipments", response_model=list[ShipmentSummary])
def list_shipments(user: CurrentUser, db: DbSession):
    query = select(Shipment).where(Shipment.owner_id == user.id).order_by(Shipment.id.desc())
    return db.scalars(query).all()


@router.post("/shipments", status_code=201, response_model=ShipmentOut)
def create_shipment(body: ShipmentCreate, user: CurrentUser, db: DbSession):
    caps.check_shipments(db, user)
    shipment = Shipment(owner_id=user.id, **body.model_dump())
    db.add(shipment)
    save(db, DUPLICATE_SHIPMENT)
    return shipment


@router.get("/shipments/{shipment_id}", response_model=ShipmentOut)
def read_shipment(shipment_id: int, user: CurrentUser, db: DbSession):
    out = ShipmentOut.model_validate(get_shipment(db, user, shipment_id))
    out.document_id = db.scalar(
        select(func.min(Document.id)).where(
            Document.shipment_id == shipment_id, Document.owner_id == user.id
        )
    )
    return out


@router.patch("/shipments/{shipment_id}", response_model=ShipmentOut)
def update_shipment(shipment_id: int, body: ShipmentUpdate, user: CurrentUser, db: DbSession):
    shipment = get_shipment(db, user, shipment_id)
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(shipment, name, value)
    save(db, DUPLICATE_SHIPMENT)
    return shipment


@router.delete("/shipments/{shipment_id}", status_code=204)
def delete_shipment(shipment_id: int, user: CurrentUser, db: DbSession) -> None:
    db.delete(get_shipment(db, user, shipment_id))
    db.commit()


@router.post("/shipments/{shipment_id}/containers", status_code=201, response_model=ContainerOut)
def create_container(
    shipment_id: int, body: ContainerCreate, user: CurrentUser, db: DbSession, now: Now
):
    shipment = get_shipment(db, user, shipment_id)
    check_dates(body.discharge_date, body.gate_out_date, now)
    caps.check_containers(db, user)
    container = Container(shipment_id=shipment.id, **body.model_dump())
    db.add(container)
    save(db, DUPLICATE_CONTAINER)
    return container


@router.patch("/containers/{container_id}", response_model=ContainerOut)
def update_container(
    container_id: int, body: ContainerUpdate, user: CurrentUser, db: DbSession, now: Now
):
    container = get_container(db, user, container_id)
    changes = body.model_dump(exclude_unset=True)
    # Check the result of the change, not just what was sent, before touching the object.
    check_dates(
        changes.get("discharge_date", container.discharge_date),
        changes.get("gate_out_date", container.gate_out_date),
        now,
    )
    for name, value in changes.items():
        setattr(container, name, value)
    save(db, DUPLICATE_CONTAINER)
    return container


@router.delete("/containers/{container_id}", status_code=204)
def delete_container(container_id: int, user: CurrentUser, db: DbSession) -> None:
    db.delete(get_container(db, user, container_id))
    db.commit()
