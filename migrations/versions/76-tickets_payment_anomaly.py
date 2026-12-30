from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.types.sqlalchemy import TZDateTime

revision: str = "de6871bcd502"
down_revision: str | None = "8d31d25f0133"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tickets_payment_anomaly",
        sa.Column("checkout_id", sa.Uuid(), primary_key=True),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("detected_at", TZDateTime(), nullable=False),
        sa.Column("resolved_at", TZDateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("tickets_payment_anomaly")
