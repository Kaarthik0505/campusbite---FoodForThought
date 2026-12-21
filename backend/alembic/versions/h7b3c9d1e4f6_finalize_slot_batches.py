"""Persist finalized order membership and transactional batch events.

Revision ID: h7b3c9d1e4f6
Revises: g6c1d2e3f4a5b
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "h7b3c9d1e4f6"
down_revision: str | None = "g6c1d2e3f4a5b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_MEMBERSHIP_CONSTRAINT = "fk_orders_batch_slot_campus_restaurant_delivery_batches"
_BATCH_CONTEXT_CONSTRAINT = "uq_delivery_batches_membership_context"
_OUTBOX_BATCH_CONSTRAINT = "fk_slot_event_outbox_batch_id_delivery_batches"
MEMBERSHIP_TRIGGER_FUNCTION_DDL = """
CREATE OR REPLACE FUNCTION protect_finalized_order_batch_membership()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    target_batch_status text;
    target_batch_finalized_at timestamptz;
BEGIN
    IF TG_OP = 'INSERT' AND NEW.batch_id IS NOT NULL THEN
        RAISE EXCEPTION
            'order batch membership may only be assigned during finalization'
            USING ERRCODE = '23514';
    END IF;

    IF TG_OP = 'UPDATE' AND NEW.batch_id IS DISTINCT FROM OLD.batch_id THEN
        IF OLD.batch_id IS NOT NULL THEN
            RAISE EXCEPTION
                'finalized order batch membership is immutable'
                USING ERRCODE = '23514';
        END IF;

        IF NEW.batch_id IS NOT NULL THEN
            SELECT status::text, finalized_at
            INTO target_batch_status, target_batch_finalized_at
            FROM delivery_batches
            WHERE id = NEW.batch_id
            FOR UPDATE;

            IF target_batch_status IS DISTINCT FROM 'CREATED'
                OR target_batch_finalized_at IS NOT NULL THEN
                RAISE EXCEPTION
                    'order membership may only be assigned to a CREATED batch'
                    USING ERRCODE = '23514';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;
"""
MEMBERSHIP_BATCH_TRIGGER_FUNCTION_DDL = """
CREATE OR REPLACE FUNCTION protect_finalized_batch_state()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.finalized_at IS NOT NULL AND (
        NEW.finalized_at IS DISTINCT FROM OLD.finalized_at
        OR NEW.status::text = 'CREATED'
    ) THEN
        RAISE EXCEPTION
            'finalized batch state is immutable'
            USING ERRCODE = '23514';
    END IF;

    IF OLD.finalized_at IS NULL AND NEW.finalized_at IS NOT NULL
        AND NEW.status::text <> 'SUBMITTED' THEN
        RAISE EXCEPTION
            'a finalized batch must be submitted'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;
"""
MEMBERSHIP_TRIGGER_DDL = """
CREATE TRIGGER trg_orders_batch_membership_immutable
BEFORE INSERT OR UPDATE OF batch_id ON orders
FOR EACH ROW
EXECUTE FUNCTION protect_finalized_order_batch_membership();
"""
MEMBERSHIP_BATCH_TRIGGER_DDL = """
CREATE TRIGGER trg_delivery_batches_finalized_state_immutable
BEFORE UPDATE OF status, finalized_at ON delivery_batches
FOR EACH ROW
EXECUTE FUNCTION protect_finalized_batch_state();
"""


def upgrade() -> None:
    with op.batch_alter_table("delivery_batches") as batch:
        batch.alter_column(
            "total_delivery_charge",
            existing_type=sa.Numeric(precision=10, scale=2),
            nullable=True,
        )
        batch.create_unique_constraint(
            _BATCH_CONTEXT_CONSTRAINT,
            ["id", "slot_id", "campus_id", "restaurant_id"],
        )

    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("batch_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            _MEMBERSHIP_CONSTRAINT,
            "delivery_batches",
            ["batch_id", "slot_id", "campus_id", "restaurant_id"],
            ["id", "slot_id", "campus_id", "restaurant_id"],
        )

    op.create_index("ix_orders_batch_id", "orders", ["batch_id"], unique=False)
    op.add_column(
        "order_items",
        sa.Column("special_instructions", sa.String(length=500), nullable=True),
    )

    with op.batch_alter_table("slot_event_outbox") as batch:
        batch.add_column(sa.Column("batch_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            _OUTBOX_BATCH_CONSTRAINT,
            "delivery_batches",
            ["batch_id"],
            ["id"],
            ondelete="RESTRICT",
        )
    op.create_index(
        "ix_slot_event_outbox_batch_id",
        "slot_event_outbox",
        ["batch_id"],
        unique=False,
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute(MEMBERSHIP_TRIGGER_FUNCTION_DDL)
        op.execute(MEMBERSHIP_TRIGGER_DDL)
        op.execute(MEMBERSHIP_BATCH_TRIGGER_FUNCTION_DDL)
        op.execute(MEMBERSHIP_BATCH_TRIGGER_DDL)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(
        sa.text("SELECT 1 FROM orders WHERE batch_id IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot downgrade Batch 3C while finalized order membership exists; "
            "preserve batch history and coordinate a forward-only rollback."
        )
    if bind.execute(
        sa.text("SELECT 1 FROM delivery_batches WHERE total_delivery_charge IS NULL LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot downgrade Batch 3C while a batch has no legacy total_delivery_charge; "
            "restoring NOT NULL would fail."
        )
    if bind.execute(
        sa.text("SELECT 1 FROM order_items WHERE special_instructions IS NOT NULL LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot downgrade Batch 3C while order-item special instructions exist; "
            "this would discard order history."
        )
    if bind.execute(
        sa.text(
            "SELECT 1 FROM slot_event_outbox "
            "WHERE batch_id IS NOT NULL LIMIT 1"
        )
    ).first():
        raise RuntimeError(
            "Cannot downgrade Batch 3C while batch events are present in the outbox; "
            "this would discard their routing association."
        )

    if bind.dialect.name == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_delivery_batches_finalized_state_immutable "
            "ON delivery_batches"
        )
        op.execute("DROP FUNCTION IF EXISTS protect_finalized_batch_state()")
        op.execute("DROP TRIGGER IF EXISTS trg_orders_batch_membership_immutable ON orders")
        op.execute("DROP FUNCTION IF EXISTS protect_finalized_order_batch_membership()")

    op.drop_index("ix_slot_event_outbox_batch_id", table_name="slot_event_outbox")
    with op.batch_alter_table("slot_event_outbox") as batch:
        batch.drop_constraint(_OUTBOX_BATCH_CONSTRAINT, type_="foreignkey")
        batch.drop_column("batch_id")

    op.drop_index("ix_orders_batch_id", table_name="orders")
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint(_MEMBERSHIP_CONSTRAINT, type_="foreignkey")
        batch.drop_column("batch_id")

    op.drop_column("order_items", "special_instructions")

    with op.batch_alter_table("delivery_batches") as batch:
        batch.drop_constraint(_BATCH_CONTEXT_CONSTRAINT, type_="unique")
        batch.alter_column(
            "total_delivery_charge",
            existing_type=sa.Numeric(precision=10, scale=2),
            nullable=False,
        )
