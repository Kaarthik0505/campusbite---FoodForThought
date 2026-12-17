"""Bind globally unique payment idempotency keys to canonical request fingerprints.

Revision ID: f5a1d9e7c432
Revises: e4b8c6d1a930
Create Date: 2026-12-17

"""
import hashlib
import json
from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa

from alembic import op

revision: str = "f5a1d9e7c432"
down_revision: str | None = "e4b8c6d1a930"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fingerprint(user_id: int, order_id: int, attempt_type: str, amount: Decimal) -> str:
    request = {
        "version": 1,
        "user_id": user_id,
        "order_id": order_id,
        "attempt_type": attempt_type,
        "amount": format(amount.quantize(Decimal("0.01")), ".2f"),
    }
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column(
        "payment_attempts",
        sa.Column("legacy_idempotency_key", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "payment_attempts",
        sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
    )
    op.alter_column(
        "payment_attempts",
        "idempotency_key",
        existing_type=sa.Uuid(as_uuid=True),
        nullable=True,
    )

    # Existing rows need a fingerprint backfill; temporarily remove and restore the immutable-row
    # trigger within this same transactional migration.
    op.execute("DROP TRIGGER trg_payment_attempts_immutable ON payment_attempts")
    rows = bind.execute(
        sa.text(
            "SELECT attempt.id, orders.user_id, attempt.order_id, "
            "attempt.attempt_type::text, attempt.amount, attempt.idempotency_key "
            "FROM payment_attempts AS attempt "
            "JOIN orders ON orders.id = attempt.order_id"
        )
    ).all()
    update_fingerprint = sa.text(
        "UPDATE payment_attempts SET legacy_idempotency_key = :legacy_key, "
        "idempotency_key = NULL, request_fingerprint = :fingerprint WHERE id = :attempt_id"
    )
    for attempt_id, user_id, order_id, attempt_type, amount, legacy_key in rows:
        bind.execute(
            update_fingerprint,
            {
                "attempt_id": attempt_id,
                "legacy_key": legacy_key,
                "fingerprint": _fingerprint(user_id, order_id, attempt_type, amount),
            },
        )
    op.execute(
        """
        CREATE TRIGGER trg_payment_attempts_immutable
        BEFORE UPDATE OR DELETE ON payment_attempts
        FOR EACH ROW EXECUTE FUNCTION reject_payment_attempt_mutation()
        """
    )
    op.alter_column(
        "payment_attempts",
        "request_fingerprint",
        existing_type=sa.String(length=64),
        nullable=False,
    )
    op.create_check_constraint(
        "ck_payment_attempts_exactly_one_idempotency_key",
        "payment_attempts",
        "(idempotency_key IS NOT NULL AND legacy_idempotency_key IS NULL) OR "
        "(idempotency_key IS NULL AND legacy_idempotency_key IS NOT NULL)",
    )

    op.create_unique_constraint(
        "uq_payment_attempts_idempotency_key",
        "payment_attempts",
        ["idempotency_key"],
    )
    op.drop_constraint(
        "uq_payment_attempts_order_type_idempotency",
        "payment_attempts",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_payment_attempts_legacy_scope_key",
        "payment_attempts",
        ["order_id", "attempt_type", "legacy_idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_payment_attempts_idempotency_key",
        "payment_attempts",
        type_="unique",
    )
    op.drop_constraint(
        "uq_payment_attempts_legacy_scope_key",
        "payment_attempts",
        type_="unique",
    )
    op.drop_constraint(
        "ck_payment_attempts_exactly_one_idempotency_key",
        "payment_attempts",
        type_="check",
    )
    op.execute("DROP TRIGGER trg_payment_attempts_immutable ON payment_attempts")
    op.execute(
        "UPDATE payment_attempts SET idempotency_key = legacy_idempotency_key "
        "WHERE idempotency_key IS NULL"
    )
    op.execute(
        """
        CREATE TRIGGER trg_payment_attempts_immutable
        BEFORE UPDATE OR DELETE ON payment_attempts
        FOR EACH ROW EXECUTE FUNCTION reject_payment_attempt_mutation()
        """
    )
    op.drop_column("payment_attempts", "legacy_idempotency_key")
    op.drop_column("payment_attempts", "request_fingerprint")
    op.alter_column(
        "payment_attempts",
        "idempotency_key",
        existing_type=sa.Uuid(as_uuid=True),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_payment_attempts_order_type_idempotency",
        "payment_attempts",
        ["order_id", "attempt_type", "idempotency_key"],
    )
