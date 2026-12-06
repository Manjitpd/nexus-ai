"""add joining date and leave reservation fields

Revision ID: e7a1c3d9b2f4
Revises: c4d8e1a2b6f0
Create Date: 2026-12-05 15:20:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e7a1c3d9b2f4"
down_revision: Union[str, Sequence[str], None] = "c4d8e1a2b6f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("joining_date", sa.Date(), nullable=True))
    op.add_column(
        "leave_requests",
        sa.Column("medical_certificate", sa.Text(), nullable=True),
    )
    op.add_column(
        "leave_requests",
        sa.Column("balance_adjusted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.execute(
        """
        UPDATE employees SET joining_date = DATE '2022-03-14'
        WHERE employee_code = 'EMP001' AND joining_date IS NULL;
        UPDATE employees SET joining_date = DATE '2021-07-01'
        WHERE employee_code = 'EMP002' AND joining_date IS NULL;
        UPDATE employees SET joining_date = DATE '2023-01-09'
        WHERE employee_code = 'EMP003' AND joining_date IS NULL;
        UPDATE employees SET joining_date = DATE '2024-06-17'
        WHERE employee_code = 'EMP004' AND joining_date IS NULL;
        UPDATE employees SET joining_date = DATE '2020-11-02'
        WHERE employee_code = 'EMP005' AND joining_date IS NULL;
        UPDATE employees SET joining_date = DATE '2026-11-01'
        WHERE employee_code = 'EMP006' AND joining_date IS NULL;
        """
    )


def downgrade() -> None:
    op.drop_column("leave_requests", "balance_adjusted")
    op.drop_column("leave_requests", "medical_certificate")
    op.drop_column("employees", "joining_date")
