"""how many observations and days back a price on item_prices

Revision ID: d7a2c95e4b13
Revises: c4e8b71f2a90
Create Date: 2026-12-25 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd7a2c95e4b13'
down_revision: Union[str, Sequence[str], None] = 'c4e8b71f2a90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('item_prices', sa.Column('sample_count', sa.Integer(), nullable=True))
    op.add_column('item_prices', sa.Column('days_priced', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('item_prices', 'days_priced')
    op.drop_column('item_prices', 'sample_count')
