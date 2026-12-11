from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_demo: Mapped[bool] = mapped_column(server_default=false())
    can_extract: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Port(Base):
    """UN/LOCODE ports and their timezones. Seeded by a migration; not owned by anyone."""

    __tablename__ = "ports"

    code: Mapped[str] = mapped_column(String(5), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    timezone: Mapped[str] = mapped_column(String(40))


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (UniqueConstraint("owner_id", "carrier", "bl_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bl_number: Mapped[str] = mapped_column(String(35))
    carrier: Mapped[str] = mapped_column(String(80))
    vessel: Mapped[str | None] = mapped_column(String(80))
    voyage: Mapped[str | None] = mapped_column(String(20))
    pol_code: Mapped[str | None] = mapped_column(String(5))
    pod_code: Mapped[str | None] = mapped_column(String(5))
    eta: Mapped[date | None]
    incoterm: Mapped[str | None] = mapped_column(String(3))

    containers: Mapped[list["Container"]] = relationship(
        back_populates="shipment",
        cascade="all, delete-orphan",
        passive_deletes=True,  # the database cascade does the work
        order_by="Container.id",
    )


class Container(Base):
    __tablename__ = "containers"
    __table_args__ = (
        UniqueConstraint("shipment_id", "number"),
        CheckConstraint("free_days_override BETWEEN 0 AND 365", name="free_days_override_range"),
        CheckConstraint(
            "gate_out_date IS NULL OR "
            "(discharge_date IS NOT NULL AND gate_out_date >= discharge_date)",
            name="gate_out_after_discharge",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = mapped_column(
        ForeignKey("shipments.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[str] = mapped_column(String(11))
    iso_type: Mapped[str | None] = mapped_column(String(4))
    discharge_date: Mapped[date | None]
    gate_out_date: Mapped[date | None]
    free_days_override: Mapped[int | None]

    shipment: Mapped[Shipment] = relationship(back_populates="containers")


class FreeTimeRule(Base):
    """Free days and rates a user entered. Empty scope columns mean "any"."""

    __tablename__ = "free_time_rules"
    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "carrier",
            "port_code",
            "equipment_type",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("free_days BETWEEN 0 AND 365", name="free_days_range"),
        CheckConstraint("count_from IN ('discharge_day', 'next_day')", name="count_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The unique constraint starts with owner_id, so it also serves as the owner index.
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    carrier: Mapped[str | None] = mapped_column(String(80))
    port_code: Mapped[str | None] = mapped_column(String(5))
    equipment_type: Mapped[str | None] = mapped_column(String(4))
    free_days: Mapped[int]
    count_from: Mapped[str] = mapped_column(String(13))
    currency: Mapped[str] = mapped_column(String(3))

    tiers: Mapped[list["RateTier"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="RateTier.from_day"
    )


class RateTier(Base):
    __tablename__ = "rate_tiers"
    __table_args__ = (CheckConstraint("daily_rate >= 0", name="daily_rate_not_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(
        ForeignKey("free_time_rules.id", ondelete="CASCADE"), index=True
    )
    from_day: Mapped[int]
    to_day: Mapped[int | None]
    daily_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
