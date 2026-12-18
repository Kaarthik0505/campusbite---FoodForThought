"""Protect current and legacy payment idempotency key namespaces.

Revision ID: g6c1d2e3f4a5b
Revises: f5a1d9e7c432
Create Date: 2026-12-18

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "g6c1d2e3f4a5b"
down_revision: str | None = "f5a1d9e7c432"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    overlap = bind.execute(
        sa.text(
            "SELECT 1 FROM payment_attempts "
            "WHERE idempotency_key IS NOT NULL "
            "AND EXISTS ("
            "SELECT 1 FROM payment_attempts AS legacy "
            "WHERE legacy.legacy_idempotency_key = payment_attempts.idempotency_key"
            ") LIMIT 1"
        )
    ).first()
    if overlap is not None:
        raise RuntimeError(
            "Cannot add cross-column payment idempotency protection: "
            "a current key overlaps a legacy key. Resolve the collision "
            "without deleting or merging payment/refund history."
        )

    op.execute("DROP TRIGGER IF EXISTS trg_payment_attempt_cross_column_key ON payment_attempts")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_cross_column_payment_idempotency() RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            PERFORM pg_advisory_xact_lock(
                hashtext('campusbite.payment_attempt_idempotency_key')::bigint
            );
            IF NEW.idempotency_key IS NOT NULL AND EXISTS (
                SELECT 1
                FROM payment_attempts
                WHERE legacy_idempotency_key = NEW.idempotency_key
            ) THEN
                RAISE EXCEPTION
                    'idempotency key is reserved by payment attempt history'
                    USING ERRCODE = '23505';
            END IF;
            IF NEW.legacy_idempotency_key IS NOT NULL AND EXISTS (
                SELECT 1
                FROM payment_attempts
                WHERE idempotency_key = NEW.legacy_idempotency_key
            ) THEN
                RAISE EXCEPTION
                    'idempotency key is reserved by a new payment attempt'
                    USING ERRCODE = '23505';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_payment_attempt_cross_column_key
        BEFORE INSERT OR UPDATE OF idempotency_key, legacy_idempotency_key
        ON payment_attempts
        FOR EACH ROW EXECUTE FUNCTION reject_cross_column_payment_idempotency()
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_payment_attempt_cross_column_key ON payment_attempts"
    )
    op.execute("DROP FUNCTION IF EXISTS reject_cross_column_payment_idempotency()")
