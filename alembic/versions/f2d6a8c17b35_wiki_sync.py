"""wiki sync: what the wiki said last time, and which source a fetch log entry is for

Revision ID: f2d6a8c17b35
Revises: e5b3d9f06c71
Create Date: 2026-12-25 02:40:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f2d6a8c17b35'
down_revision: Union[str, Sequence[str], None] = 'e5b3d9f06c71'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('patches', sa.Column('wiki_data', sa.JSON(), nullable=True))
    op.add_column('fetch_log', sa.Column('source', sa.String(length=20), server_default='poe.ninja', nullable=False))


def downgrade() -> None:
    op.drop_column('fetch_log', 'source')
    op.drop_column('patches', 'wiki_data')
