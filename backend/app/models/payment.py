from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import PaymentAttemptStatus, PaymentAttemptType
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.order import Order


class PaymentAttempt(TimestampMixin, Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="amount_nonnegative"),
        CheckConstraint(
            "(status = 'PENDING' AND completed_at IS NULL) OR "
            "(status <> 'PENDING' AND completed_at IS NOT NULL)",
            name="completion_matches_status",
        ),
        CheckConstraint(
            "(idempotency_key IS NOT NULL AND legacy_idempotency_key IS NULL) OR "
            "(idempotency_key IS NULL AND legacy_idempotency_key IS NOT NULL)",
            name="exactly_one_idempotency_key",
        ),
        UniqueConstraint("idempotency_key", name="uq_payment_attempts_idempotency_key"),
        UniqueConstraint(
            "order_id",
            "attempt_type",
            "legacy_idempotency_key",
            name="uq_payment_attempts_legacy_scope_key",
        ),
        Index(
            "uq_payment_attempts_successful_type",
            "order_id",
            "attempt_type",
            unique=True,
            postgresql_where=text("status = 'SUCCEEDED'"),
            sqlite_where=text("status = 'SUCCEEDED'"),
        ),
        Index("ix_payment_attempts_order_created", "order_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False
    )
    attempt_type: Mapped[PaymentAttemptType] = mapped_column(
        SqlEnum(
            PaymentAttemptType,
            name="payment_attempt_type",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[PaymentAttemptStatus] = mapped_column(
        SqlEnum(
            PaymentAttemptStatus,
            name="payment_attempt_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )
    idempotency_key: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    legacy_idempotency_key: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    simulation_reference: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order: Mapped[Order] = relationship(back_populates="payment_attempts")
