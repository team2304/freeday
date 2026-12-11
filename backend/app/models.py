from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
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


class Document(Base):
    """An uploaded PDF, stored in the database (D12). Lists never load `content` (deferred)."""

    __tablename__ = "documents"
    # The unique constraint starts with owner_id, so it also serves as the owner index.
    __table_args__ = (UniqueConstraint("owner_id", "sha256"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Set when a reviewed extraction becomes a shipment (D59); kept if the shipment goes.
    shipment_id: Mapped[int | None] = mapped_column(
        ForeignKey("shipments.id", ondelete="SET NULL"), index=True
    )
    filename: Mapped[str] = mapped_column(String(120))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int]
    pages: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    jobs: Mapped[list["ExtractionJob"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


JOB_STATUSES = ("queued", "processing", "needs_review", "confirmed", "failed")


class ExtractionJob(Base):
    """One extraction attempt series for a document. A manual retry is a new job (D56)."""

    __tablename__ = "extraction_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'needs_review', 'confirmed', 'failed')",
            name="status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), server_default="queued", index=True)
    attempts: Mapped[int] = mapped_column(server_default="0")
    # How many attempts returned invalid output: retried once per job (D55).
    invalid_outputs: Mapped[int] = mapped_column(server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(40))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    document: Mapped[Document] = relationship(back_populates="jobs")
    extraction: Mapped["Extraction | None"] = relationship(
        back_populates="job", passive_deletes=True
    )


class Extraction(Base):
    """What the provider returned for a job, after our own schema check, with its warnings.

    Untrusted until a person confirms it (D4); `confirmed_at` records when they did."""

    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Unique: a job delivered twice can never get two results (D55).
    job_id: Mapped[int] = mapped_column(
        ForeignKey("extraction_jobs.id", ondelete="CASCADE"), unique=True
    )
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(20))
    raw: Mapped[dict] = mapped_column(JSONB)
    warnings: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    job: Mapped[ExtractionJob] = relationship(back_populates="extraction")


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
