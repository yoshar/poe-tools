"""scry maps and divination card data

Revision ID: f6d1a07b3c58
Revises: e5b3d9f06c71
Create Date: 2026-12-25 02:16:13.793246

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f6d1a07b3c58'
down_revision: Union[str, Sequence[str], None] = 'e5b3d9f06c71'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('div_cards',
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('stack_size', sa.Integer(), nullable=True),
    sa.Column('reward', sa.Text(), nullable=False),
    sa.Column('disabled', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('name')
    )
    op.create_table('drop_leagues',
    sa.Column('id', sa.String(length=100), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('historical', sa.Boolean(), nullable=False),
    sa.Column('observed_total', sa.Integer(), nullable=False),
    sa.Column('generated_at', sa.String(length=50), nullable=False),
    sa.Column('counts', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('source_syncs',
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('attempted_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('succeeded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('message', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('name')
    )
    op.create_table('scry_maps',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('patch_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('kind', sa.String(length=50), nullable=False),
    sa.Column('scryable', sa.Boolean(), nullable=False),
    sa.Column('removed', sa.Boolean(), nullable=False),
    sa.Column('cards', sa.JSON(), nullable=False),
    sa.Column('source', sa.JSON(), nullable=True),
    sa.ForeignKeyConstraint(['patch_id'], ['patches.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('patch_id', 'name')
    )


def downgrade() -> None:
    op.drop_table('scry_maps')
    op.drop_table('source_syncs')
    op.drop_table('drop_leagues')
    op.drop_table('div_cards')
