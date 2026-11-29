"""item_prices.item_class (poe.ninja itemClass) for the T0 uniques list

Revision ID: 7c1e2a9d0b33
Revises: 4519f9d97b4f
Create Date: 2026-11-29 02:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '7c1e2a9d0b33'
down_revision: Union[str, Sequence[str], None] = '4519f9d97b4f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('item_prices', sa.Column('item_class', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('item_prices', 'item_class')
