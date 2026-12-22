"""Add an idempotent student reward ledger.

Revision ID: n4c8f2a6d1e9
Revises: m3a9c1e7f2b4
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "n4c8f2a6d1e9"
down_revision: str | None = "m3a9c1e7f2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "student_reward_ledger",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("participant_count", sa.Integer(), nullable=False),
        sa.Column("coins", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("coins > 0", name="ck_student_reward_ledger_coins_positive"),
        sa.CheckConstraint(
            "participant_count > 0",
            name="ck_student_reward_ledger_participant_count_positive",
        ),
        sa.ForeignKeyConstraint(
            ["slot_id"],
            ["slots.id"],
            name="fk_student_reward_ledger_slot_id_slots",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_student_reward_ledger_user_id_users",
        ),
        sa.UniqueConstraint("slot_id", "user_id", name="uq_student_reward_ledger_slot_user"),
    )
    op.create_index(
        "ix_student_reward_ledger_slot_id",
        "student_reward_ledger",
        ["slot_id"],
    )
    op.create_index(
        "ix_student_reward_ledger_user_id",
        "student_reward_ledger",
        ["user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_student_reward_ledger_user_id", table_name="student_reward_ledger")
    op.drop_index("ix_student_reward_ledger_slot_id", table_name="student_reward_ledger")
    op.drop_table("student_reward_ledger")
