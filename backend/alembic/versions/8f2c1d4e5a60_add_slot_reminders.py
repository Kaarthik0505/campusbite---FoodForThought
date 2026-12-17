"""Add persisted slot reminders

Revision ID: 8f2c1d4e5a60
Revises: 6d37725dbbfa
Create Date: 2026-12-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "8f2c1d4e5a60"
down_revision: Union[str, None] = "6d37725dbbfa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "slot_reminders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["slot_id"], ["slots.id"], name=op.f("fk_slot_reminders_slot_id_slots")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_slot_reminders_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_slot_reminders")),
        sa.UniqueConstraint("slot_id", "user_id", name=op.f("uq_slot_reminders_slot_user")),
    )
    op.create_index(
        "ix_slot_reminders_slot_id",
        "slot_reminders",
        ["slot_id"],
        unique=False,
    )
    op.create_index(
        "ix_slot_reminders_user_id",
        "slot_reminders",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_slot_reminders_user_id", table_name="slot_reminders")
    op.drop_index("ix_slot_reminders_slot_id", table_name="slot_reminders")
    op.drop_table("slot_reminders")
