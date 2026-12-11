"""ports, shipments and containers

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

PORTS = [
    ("INNSA", "Nhava Sheva (JNPT)", "Asia/Kolkata"),
    ("INMUN", "Mundra", "Asia/Kolkata"),
    ("INMAA", "Chennai", "Asia/Kolkata"),
    ("INCOK", "Kochi", "Asia/Kolkata"),
    ("INCCU", "Kolkata", "Asia/Kolkata"),
    ("LKCMB", "Colombo", "Asia/Colombo"),
    ("SGSIN", "Singapore", "Asia/Singapore"),
    ("MYPKG", "Port Klang", "Asia/Kuala_Lumpur"),
    ("CNSHA", "Shanghai", "Asia/Shanghai"),
    ("CNNGB", "Ningbo", "Asia/Shanghai"),
    ("CNSZX", "Shenzhen", "Asia/Shanghai"),
    ("HKHKG", "Hong Kong", "Asia/Hong_Kong"),
    ("KRPUS", "Busan", "Asia/Seoul"),
    ("AEJEA", "Jebel Ali", "Asia/Dubai"),
    ("NLRTM", "Rotterdam", "Europe/Amsterdam"),
    ("BEANR", "Antwerp", "Europe/Brussels"),
    ("DEHAM", "Hamburg", "Europe/Berlin"),
    ("GBFXT", "Felixstowe", "Europe/London"),
    ("USLAX", "Los Angeles", "America/Los_Angeles"),
    ("USLGB", "Long Beach", "America/Los_Angeles"),
    ("USNYC", "New York", "America/New_York"),
    ("USSAV", "Savannah", "America/New_York"),
]


def upgrade() -> None:
    ports = op.create_table(
        "ports",
        sa.Column("code", sa.String(5), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("timezone", sa.String(40), nullable=False),
        sa.PrimaryKeyConstraint("code", name="pk_ports"),
    )
    columns = ("code", "name", "timezone")
    op.bulk_insert(ports, [dict(zip(columns, port, strict=True)) for port in PORTS])
    op.create_table(
        "shipments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("bl_number", sa.String(35), nullable=False),
        sa.Column("carrier", sa.String(80), nullable=False),
        sa.Column("vessel", sa.String(80)),
        sa.Column("voyage", sa.String(20)),
        sa.Column("pol_code", sa.String(5)),
        sa.Column("pod_code", sa.String(5)),
        sa.Column("eta", sa.Date()),
        sa.Column("incoterm", sa.String(3)),
        sa.PrimaryKeyConstraint("id", name="pk_shipments"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_shipments_owner_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "owner_id", "carrier", "bl_number", name="uq_shipments_owner_id_carrier_bl_number"
        ),
    )
    op.create_index("ix_shipments_owner_id", "shipments", ["owner_id"])
    op.create_table(
        "containers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shipment_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.String(11), nullable=False),
        sa.Column("iso_type", sa.String(4)),
        sa.Column("discharge_date", sa.Date()),
        sa.Column("gate_out_date", sa.Date()),
        sa.Column("free_days_override", sa.Integer()),
        sa.PrimaryKeyConstraint("id", name="pk_containers"),
        sa.ForeignKeyConstraint(
            ["shipment_id"],
            ["shipments.id"],
            name="fk_containers_shipment_id_shipments",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("shipment_id", "number", name="uq_containers_shipment_id_number"),
        sa.CheckConstraint(
            "free_days_override BETWEEN 0 AND 365", name="ck_containers_free_days_override_range"
        ),
        sa.CheckConstraint(
            "gate_out_date IS NULL OR "
            "(discharge_date IS NOT NULL AND gate_out_date >= discharge_date)",
            name="ck_containers_gate_out_after_discharge",
        ),
    )
    op.create_index("ix_containers_shipment_id", "containers", ["shipment_id"])


def downgrade() -> None:
    op.drop_table("containers")
    op.drop_table("shipments")
    op.drop_table("ports")
