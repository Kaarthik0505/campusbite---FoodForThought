"""Add durable slot event outbox

Revision ID: a6c4e2f1b930
Revises: 8f2c1d4e5a60
Create Date: 2026-12-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a6c4e2f1b930"
down_revision: Union[str, None] = "8f2c1d4e5a60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "slot_event_outbox",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dedupe_key", sa.String(length=160), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("campus_id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("target_user_id", sa.Integer(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_by", sa.String(length=36), nullable=True),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discarded_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["campus_id"],
            ["campuses.id"],
            name=op.f("fk_slot_event_outbox_campus_id_campuses"),
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
            name=op.f("fk_slot_event_outbox_restaurant_id_restaurants"),
        ),
        sa.ForeignKeyConstraint(
            ["slot_id"],
            ["slots.id"],
            name=op.f("fk_slot_event_outbox_slot_id_slots"),
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            name=op.f("fk_slot_event_outbox_target_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_slot_event_outbox")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_slot_event_outbox_dedupe_key")),
        sa.UniqueConstraint("event_id", name=op.f("uq_slot_event_outbox_event_id")),
    )
    op.create_index(
        "ix_slot_event_outbox_pending",
        "slot_event_outbox",
        ["next_attempt_at", "claim_expires_at"],
        unique=False,
        postgresql_where=sa.text("delivered_at IS NULL AND discarded_at IS NULL"),
        sqlite_where=sa.text("delivered_at IS NULL AND discarded_at IS NULL"),
    )
    op.create_index(
        "ix_slot_event_outbox_slot_id",
        "slot_event_outbox",
        ["slot_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_slot_event_outbox_slot_id", table_name="slot_event_outbox")
    op.drop_index("ix_slot_event_outbox_pending", table_name="slot_event_outbox")
    op.drop_table("slot_event_outbox")
