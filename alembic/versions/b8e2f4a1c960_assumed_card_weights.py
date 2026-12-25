"""assumed divination card weights on patches, editable in /admin

Revision ID: b8e2f4a1c960
Revises: f6d1a07b3c58
Create Date: 2026-12-25 06:10:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b8e2f4a1c960'
down_revision: Union[str, Sequence[str], None] = 'f6d1a07b3c58'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('patches', sa.Column('assumed_weights', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('patches', 'assumed_weights')
