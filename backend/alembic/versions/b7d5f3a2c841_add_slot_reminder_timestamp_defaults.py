"""Add database defaults to slot reminder timestamps

Revision ID: b7d5f3a2c841
Revises: a6c4e2f1b930
Create Date: 2026-12-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b7d5f3a2c841"
down_revision: Union[str, None] = "a6c4e2f1b930"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "slot_reminders",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )
    op.alter_column(
        "slot_reminders",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )


def downgrade() -> None:
    op.alter_column(
        "slot_reminders",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        server_default=None,
    )
    op.alter_column(
        "slot_reminders",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        server_default=None,
    )
