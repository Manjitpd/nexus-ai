"""add employee password hash

Revision ID: c4d8e1a2b6f0
Revises: a34c0b6069a9
Create Date: 2026-12-04 13:45:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4d8e1a2b6f0"
down_revision: Union[str, Sequence[str], None] = "a34c0b6069a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("password_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("employees", "password_hash")
