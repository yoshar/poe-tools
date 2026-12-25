"""kingsmarch_rewards table, filled for every existing patch with the wiki's port pools

Revision ID: c81b7e4d2a90
Revises: a3d5f0c81e27
Create Date: 2026-11-29 06:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c81b7e4d2a90'
down_revision: Union[str, Sequence[str], None] = 'a3d5f0c81e27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from app.seed import KINGSMARCH_REWARDS

    table = op.create_table(
        'kingsmarch_rewards',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('patch_id', sa.Integer(), nullable=False),
        sa.Column('port', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('weight', sa.Float(), nullable=False),
        sa.Column('effect', sa.Text(), nullable=False),
        sa.Column('note', sa.String(length=500), nullable=False),
        sa.ForeignKeyConstraint(['patch_id'], ['patches.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('patch_id', 'port', 'name'),
    )
    patch_ids = [r[0] for r in op.get_bind().execute(sa.text("SELECT id FROM patches"))]
    op.bulk_insert(
        table,
        [
            {"patch_id": pid, "port": p, "name": n, "weight": w, "effect": e, "note": note}
            for pid in patch_ids
            for p, n, w, e, note in KINGSMARCH_REWARDS
        ],
    )


def downgrade() -> None:
    op.drop_table('kingsmarch_rewards')
