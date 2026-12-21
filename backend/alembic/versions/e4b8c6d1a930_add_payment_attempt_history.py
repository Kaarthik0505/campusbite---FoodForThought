"""Add immutable simulated payment and refund attempt history.

Revision ID: e4b8c6d1a930
Revises: d3c7b9a2e615
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e4b8c6d1a930"
down_revision: str | None = "d3c7b9a2e615"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    attempt_type = postgresql.ENUM(
        "PAYMENT",
        "REFUND",
        name="payment_attempt_type",
    )
    attempt_status = postgresql.ENUM(
        "PENDING",
        "SUCCEEDED",
        "FAILED",
        name="payment_attempt_status",
    )
    bind = op.get_bind()
    attempt_type.create(bind, checkfirst=True)
    attempt_status.create(bind, checkfirst=True)

    op.create_table(
        "payment_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column(
            "attempt_type",
            postgresql.ENUM(
                "PAYMENT",
                "REFUND",
                name="payment_attempt_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "PENDING",
                "SUCCEEDED",
                "FAILED",
                name="payment_attempt_status",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("simulation_reference", sa.String(length=64), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount >= 0", name="ck_payment_attempts_amount_nonnegative"),
        sa.CheckConstraint(
            "(status = 'PENDING' AND completed_at IS NULL) OR "
            "(status <> 'PENDING' AND completed_at IS NOT NULL)",
            name="ck_payment_attempts_completion_matches_status",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name="fk_payment_attempts_order_id_orders",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payment_attempts"),
        sa.UniqueConstraint(
            "order_id",
            "attempt_type",
            "idempotency_key",
            name="uq_payment_attempts_order_type_idempotency",
        ),
        sa.UniqueConstraint(
            "simulation_reference",
            name="uq_payment_attempts_simulation_reference",
        ),
    )
    op.create_index(
        "uq_payment_attempts_successful_type",
        "payment_attempts",
        ["order_id", "attempt_type"],
        unique=True,
        postgresql_where=sa.text("status = 'SUCCEEDED'"),
    )
    op.create_index(
        "ix_payment_attempts_order_created",
        "payment_attempts",
        ["order_id", "created_at"],
        unique=False,
    )
    op.execute(
        """
        CREATE FUNCTION reject_payment_attempt_mutation() RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'payment attempt history is append-only';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_payment_attempts_immutable
        BEFORE UPDATE OR DELETE ON payment_attempts
        FOR EACH ROW EXECUTE FUNCTION reject_payment_attempt_mutation()
        """
    )


def downgrade() -> None:
    remaining_attempts = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM payment_attempts")
    ).scalar_one()
    if remaining_attempts:
        raise RuntimeError(
            "Cannot downgrade e4b8c6d1a930: payment_attempts contains payment/refund history. "
            "Preserve or migrate this history before attempting a schema rollback."
        )
    op.execute("DROP TRIGGER trg_payment_attempts_immutable ON payment_attempts")
    op.execute("DROP FUNCTION reject_payment_attempt_mutation()")
    op.drop_index("ix_payment_attempts_order_created", table_name="payment_attempts")
    op.drop_index("uq_payment_attempts_successful_type", table_name="payment_attempts")
    op.drop_table("payment_attempts")
    postgresql.ENUM(name="payment_attempt_status").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="payment_attempt_type").drop(op.get_bind(), checkfirst=True)
