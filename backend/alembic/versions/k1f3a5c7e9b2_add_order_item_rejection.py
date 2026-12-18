"""Add item-level rejection persistence to order items.

Member 2 owns restaurant item-rejection persistence. This migration adds the
immutable rejection audit fields to ``order_items``; it does not modify payment
or refund accounting, which remains Member 1-owned.

Revision ID: k1f3a5c7e9b2
Revises: i8f4c2b9d1a0
Create Date: 2026-12-18
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "k1f3a5c7e9b2"
down_revision: str | None = "i8f4c2b9d1a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("order_items") as batch:
        batch.add_column(
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch.add_column(
            sa.Column("rejection_reason", sa.String(length=500), nullable=True)
        )
        batch.create_check_constraint(
            op.f("ck_order_items_rejection_fields_match"),
            "(rejected_at IS NULL) = (rejection_reason IS NULL)",
        )


def downgrade() -> None:
    if op.get_bind().execute(
        sa.text("SELECT 1 FROM order_items WHERE rejected_at IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot downgrade item rejection persistence while rejected items exist; "
            "preserve the rejection reason and order history."
        )
    with op.batch_alter_table("order_items") as batch:
        batch.drop_constraint(
            op.f("ck_order_items_rejection_fields_match"),
            type_="check",
        )
        batch.drop_column("rejection_reason")
        batch.drop_column("rejected_at")
