"""extraction_jobs.invalid_outputs

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Invalid output is retried once per job, however other errors fall between (D55).
    op.add_column(
        "extraction_jobs",
        sa.Column("invalid_outputs", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("extraction_jobs", "invalid_outputs")
