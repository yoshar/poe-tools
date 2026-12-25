"""read poedb again on the next start: stack sizes were wrong for cards whose reward starts with a number

Revision ID: a4c7e92b6d15
Revises: f6d1a07b3c58
Create Date: 2026-12-25 03:35:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a4c7e92b6d15'
down_revision: Union[str, Sequence[str], None] = 'f6d1a07b3c58'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM source_syncs WHERE name = 'poedb'")


def downgrade() -> None:
    pass
