"""free-time rules and rate tiers

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "free_time_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("carrier", sa.String(80)),
        sa.Column("port_code", sa.String(5)),
        sa.Column("equipment_type", sa.String(4)),
        sa.Column("free_days", sa.Integer(), nullable=False),
        sa.Column("count_from", sa.String(13), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_free_time_rules"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_free_time_rules_owner_id_users", ondelete="CASCADE"
        ),
        # NULLS NOT DISTINCT: two default rules (all NULL) count as duplicates.
        sa.UniqueConstraint(
            "owner_id",
            "carrier",
            "port_code",
            "equipment_type",
            name="uq_free_time_rules_owner_id_carrier_port_code_equipment_type",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "free_days BETWEEN 0 AND 365", name="ck_free_time_rules_free_days_range"
        ),
        sa.CheckConstraint(
            "count_from IN ('discharge_day', 'next_day')", name="ck_free_time_rules_count_from"
        ),
    )
    op.create_table(
        "rate_tiers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.Integer(), nullable=False),
        sa.Column("from_day", sa.Integer(), nullable=False),
        sa.Column("to_day", sa.Integer()),
        sa.Column("daily_rate", sa.Numeric(12, 2), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_rate_tiers"),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["free_time_rules.id"],
            name="fk_rate_tiers_rule_id_free_time_rules",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("daily_rate >= 0", name="ck_rate_tiers_daily_rate_not_negative"),
    )
    op.create_index("ix_rate_tiers_rule_id", "rate_tiers", ["rule_id"])


def downgrade() -> None:
    op.drop_table("rate_tiers")
    op.drop_table("free_time_rules")
