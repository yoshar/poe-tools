"""saved answers of slow tools

Revision ID: a9c3e5d70b24
Revises: b8e2f4a1c960
Create Date: 2026-12-31 15:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a9c3e5d70b24'
down_revision: Union[str, Sequence[str], None] = 'b8e2f4a1c960'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'saved_results',
        sa.Column('name', sa.String(length=50), nullable=False),
        sa.Column('stamp', sa.String(length=64), nullable=False),
        sa.Column('body', sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint('name'),
    )


def downgrade() -> None:
    op.drop_table('saved_results')
