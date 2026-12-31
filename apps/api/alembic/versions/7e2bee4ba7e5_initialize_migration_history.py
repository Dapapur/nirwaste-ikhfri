"""initialize migration history

Revision ID: 7e2bee4ba7e5
Revises:
Create Date: 2026-12-11 17:58:27.050271

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "7e2bee4ba7e5"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
