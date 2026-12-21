"""Add order-time item charges and append-only item refund accounting.

Revision ID: i8f4c2b9d1a0
Revises: h7b3c9d1e4f6
Create Date: 2026-12-19

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "i8f4c2b9d1a0"
down_revision: str | None = "h7b3c9d1e4f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_IMMUTABILITY_FUNCTION = """
CREATE OR REPLACE FUNCTION reject_refund_attempt_item_mutation() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'refund item history is append-only';
END;
$$;
"""


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        missing_payment = bind.execute(
            sa.text(
                "SELECT 1 FROM payment_attempts AS refund "
                "WHERE refund.attempt_type::text = 'REFUND' "
                "AND NOT EXISTS ("
                "SELECT 1 FROM payment_attempts AS payment "
                "WHERE payment.order_id = refund.order_id "
                "AND payment.attempt_type::text = 'PAYMENT' "
                "AND payment.status::text = 'SUCCEEDED'"
                ") LIMIT 1"
            )
        ).first()
        if missing_payment is not None:
            raise RuntimeError(
                "Cannot associate historical refunds: a refund has no successful "
                "payment for its order. Preserve history and resolve the association first."
            )
        op.execute("DROP TRIGGER IF EXISTS trg_payment_attempts_immutable ON payment_attempts")

    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint(
            op.f("ck_orders_total_amount_matches_components"),
            type_="check",
        )
        batch.add_column(
            sa.Column(
                "direct_item_tax_total",
                sa.Numeric(precision=10, scale=2),
                server_default=sa.text("0.00"),
                nullable=False,
            )
        )
        batch.add_column(
            sa.Column(
                "shared_item_charge_amount",
                sa.Numeric(precision=10, scale=2),
                server_default=sa.text("0.00"),
                nullable=False,
            )
        )
        batch.create_check_constraint(
            op.f("ck_orders_direct_item_tax_total_nonnegative"),
            "direct_item_tax_total >= 0",
        )
        batch.create_check_constraint(
            op.f("ck_orders_shared_item_charge_amount_nonnegative"),
            "shared_item_charge_amount >= 0",
        )
        batch.create_check_constraint(
            op.f("ck_orders_total_amount_matches_components"),
            "total_amount = round(items_subtotal + direct_item_tax_total + "
            "shared_item_charge_amount + delivery_fee + platform_fee, 2)",
        )

    with op.batch_alter_table("order_items") as batch:
        batch.add_column(
            sa.Column(
                "direct_tax_amount",
                sa.Numeric(precision=10, scale=2),
                server_default=sa.text("0.00"),
                nullable=False,
            )
        )
        batch.create_check_constraint(
            op.f("ck_order_items_direct_tax_amount_nonnegative"),
            "direct_tax_amount >= 0",
        )

    op.add_column(
        "payment_attempts",
        sa.Column("original_payment_attempt_id", postgresql.UUID(as_uuid=True)),
    )
    op.add_column(
        "payment_attempts",
        sa.Column("refund_kind", sa.String(length=20)),
    )
    if bind.dialect.name == "postgresql":
        bind.execute(
            sa.text(
                "UPDATE payment_attempts AS refund "
                "SET original_payment_attempt_id = ("
                "SELECT payment.id FROM payment_attempts AS payment "
                "WHERE payment.order_id = refund.order_id "
                "AND payment.attempt_type::text = 'PAYMENT' "
                "AND payment.status::text = 'SUCCEEDED' "
                "ORDER BY payment.created_at, payment.id LIMIT 1"
                "), refund_kind = 'FULL' "
                "WHERE refund.attempt_type::text = 'REFUND'"
            )
        )
        op.execute(
            """
            CREATE TRIGGER trg_payment_attempts_immutable
            BEFORE UPDATE OR DELETE ON payment_attempts
            FOR EACH ROW EXECUTE FUNCTION reject_payment_attempt_mutation()
            """
        )

    op.create_check_constraint(
        op.f("ck_payment_attempts_refund_fields_match_attempt_type"),
        "payment_attempts",
        "(attempt_type = 'PAYMENT' AND original_payment_attempt_id IS NULL "
        "AND refund_kind IS NULL) OR "
        "(attempt_type = 'REFUND' AND original_payment_attempt_id IS NOT NULL "
        "AND refund_kind IN ('FULL', 'ITEM_PARTIAL'))",
    )
    op.drop_index("uq_payment_attempts_successful_type", table_name="payment_attempts")
    op.create_index(
        "uq_payment_attempts_successful_payment",
        "payment_attempts",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("status = 'SUCCEEDED' AND attempt_type = 'PAYMENT'"),
    )

    op.create_table(
        "refund_attempt_items",
        sa.Column("refund_attempt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_item_id", sa.Integer(), nullable=False),
        sa.Column("item_refund_amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "shared_charge_refund_amount",
            sa.Numeric(precision=10, scale=2),
            nullable=False,
        ),
        sa.CheckConstraint(
            "item_refund_amount >= 0",
            name="ck_refund_attempt_items_item_refund_amount_nonnegative",
        ),
        sa.CheckConstraint(
            "shared_charge_refund_amount >= 0",
            name="ck_refund_attempt_items_shared_charge_refund_amount_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["refund_attempt_id"],
            ["payment_attempts.id"],
            name="fk_refund_attempt_items_refund_attempt_id_payment_attempts",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id"],
            ["order_items.id"],
            name="fk_refund_attempt_items_order_item_id_order_items",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "refund_attempt_id",
            "order_item_id",
            name="pk_refund_attempt_items",
        ),
    )
    if bind.dialect.name == "postgresql":
        op.execute(_IMMUTABILITY_FUNCTION)
        op.execute(
            """
            CREATE TRIGGER trg_refund_attempt_items_immutable
            BEFORE UPDATE OR DELETE ON refund_attempt_items
            FOR EACH ROW EXECUTE FUNCTION reject_refund_attempt_item_mutation()
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(
        sa.text("SELECT 1 FROM payment_attempts WHERE attempt_type = 'REFUND' LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot downgrade item refund accounting while refund history exists; "
            "preserve original-payment associations and refund scope."
        )
    if bind.execute(sa.text("SELECT 1 FROM refund_attempt_items LIMIT 1")).first():
        raise RuntimeError(
            "Cannot downgrade item refund accounting while item refund allocations exist."
        )
    if bind.execute(
        sa.text(
            "SELECT 1 FROM orders WHERE direct_item_tax_total <> 0 "
            "OR shared_item_charge_amount <> 0 LIMIT 1"
        )
    ).first() or bind.execute(
        sa.text("SELECT 1 FROM order_items WHERE direct_tax_amount <> 0 LIMIT 1")
    ).first():
        raise RuntimeError(
            "Cannot downgrade item refund accounting while order-time tax or charge "
            "snapshots exist."
        )

    if bind.dialect.name == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_refund_attempt_items_immutable ON refund_attempt_items"
        )
        op.execute("DROP FUNCTION IF EXISTS reject_refund_attempt_item_mutation()")
    op.drop_table("refund_attempt_items")
    op.drop_index(
        "uq_payment_attempts_successful_payment",
        table_name="payment_attempts",
    )
    op.create_index(
        "uq_payment_attempts_successful_type",
        "payment_attempts",
        ["order_id", "attempt_type"],
        unique=True,
        postgresql_where=sa.text("status = 'SUCCEEDED'"),
    )
    op.drop_constraint(
        "ck_payment_attempts_refund_fields_match_attempt_type",
        "payment_attempts",
        type_="check",
    )
    op.drop_column("payment_attempts", "refund_kind")
    op.drop_column("payment_attempts", "original_payment_attempt_id")

    with op.batch_alter_table("order_items") as batch:
        batch.drop_constraint(
            op.f("ck_order_items_direct_tax_amount_nonnegative"),
            type_="check",
        )
        batch.drop_column("direct_tax_amount")
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint(
            op.f("ck_orders_direct_item_tax_total_nonnegative"),
            type_="check",
        )
        batch.drop_constraint(
            op.f("ck_orders_shared_item_charge_amount_nonnegative"),
            type_="check",
        )
        batch.drop_constraint(
            op.f("ck_orders_total_amount_matches_components"),
            type_="check",
        )
        batch.drop_column("direct_item_tax_total")
        batch.drop_column("shared_item_charge_amount")
        batch.create_check_constraint(
            op.f("ck_orders_total_amount_matches_components"),
            "total_amount = round(items_subtotal + delivery_fee + platform_fee, 2)",
        )
