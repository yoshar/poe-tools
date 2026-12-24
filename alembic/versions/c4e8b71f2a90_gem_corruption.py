"""gem level and quality on item_prices, gem corruption rules on patches

Revision ID: c4e8b71f2a90
Revises: a3d5f0c81e27
Create Date: 2026-12-24 22:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c4e8b71f2a90'
down_revision: Union[str, Sequence[str], None] = 'a3d5f0c81e27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('item_prices', sa.Column('gem_level', sa.Integer(), nullable=True))
    op.add_column('item_prices', sa.Column('gem_quality', sa.Integer(), nullable=True))
    op.add_column('patches', sa.Column('gem_rules', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('patches', 'gem_rules')
    op.drop_column('item_prices', 'gem_quality')
    op.drop_column('item_prices', 'gem_level')
