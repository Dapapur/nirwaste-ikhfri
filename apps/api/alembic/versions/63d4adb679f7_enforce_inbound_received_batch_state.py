"""enforce inbound received batch state

Revision ID: 63d4adb679f7
Revises: c254f1e15f66
Create Date: 2026-12-12 13:43:07.446807

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "63d4adb679f7"
down_revision: str | Sequence[str] | None = "c254f1e15f66"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_check_constraint(
        "ck_inbound_received_batch_state",
        "inbound",
        "(status = 'received') = (received_batch_id IS NOT NULL)",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("ck_inbound_received_batch_state", "inbound", type_="check")
