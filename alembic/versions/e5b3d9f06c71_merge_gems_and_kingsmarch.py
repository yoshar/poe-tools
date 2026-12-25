"""join the gem and Kingsmarch migrations, which were made side by side; changes nothing itself

Revision ID: e5b3d9f06c71
Revises: d7a2c95e4b13, c81b7e4d2a90
Create Date: 2026-12-25 01:30:00

"""
from typing import Sequence, Union

revision: str = 'e5b3d9f06c71'
down_revision: Union[str, Sequence[str], None] = ('d7a2c95e4b13', 'c81b7e4d2a90')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
