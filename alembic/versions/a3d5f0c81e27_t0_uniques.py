"""t0_uniques table, filled for every existing patch with the PoE Wiki's T0 list

Revision ID: a3d5f0c81e27
Revises: 7c1e2a9d0b33
Create Date: 2026-11-29 03:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a3d5f0c81e27'
down_revision: Union[str, Sequence[str], None] = '7c1e2a9d0b33'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from app.seed import T0_UNIQUES

    table = op.create_table(
        't0_uniques',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('patch_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('base_type', sa.String(length=100), nullable=False),
        sa.Column('item_class', sa.String(length=100), nullable=False),
        sa.Column('note', sa.String(length=500), nullable=False),
        sa.ForeignKeyConstraint(['patch_id'], ['patches.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('patch_id', 'name'),
    )
    patch_ids = [r[0] for r in op.get_bind().execute(sa.text("SELECT id FROM patches"))]
    op.bulk_insert(
        table,
        [
            {"patch_id": pid, "name": n, "base_type": b, "item_class": c, "note": note}
            for pid in patch_ids
            for n, b, c, note in T0_UNIQUES
        ],
    )


def downgrade() -> None:
    op.drop_table('t0_uniques')
