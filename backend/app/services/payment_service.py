import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.models.enums import (
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    SlotStatus,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.slot import Slot
from app.services.slot_service import expire_open_slot_if_due

PaymentSimulator = Callable[[PaymentAttemptType], bool]


@dataclass(frozen=True)
class PaymentAction:
    order: Order
    attempt: PaymentAttempt | None


def simulate_payment_outcome(attempt_type: PaymentAttemptType) -> bool:
    del attempt_type
    return get_settings().payment_simulator_outcome == "success"


def _request_fingerprint(
    *,
    user_id: int,
    order_id: int,
    attempt_type: PaymentAttemptType,
    amount: Decimal,
) -> str:
    normalized_amount = amount.quantize(Decimal("0.01"))
    request = {
        "version": 1,
        "user_id": user_id,
        "order_id": order_id,
        "attempt_type": attempt_type.value,
        "amount": format(normalized_amount, ".2f"),
    }
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _preflight_idempotency_key(
    db: Session,
    *,
    idempotency_key: UUID,
    order_id: int,
    user_id: int,
    attempt_type: PaymentAttemptType,
) -> PaymentAttempt | None:
    existing = db.scalar(
        select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key)
    )
    if existing is not None:
        if (
            existing.order_id != order_id
            or existing.attempt_type != attempt_type
            or existing.request_fingerprint
            != _request_fingerprint(
                user_id=user_id,
                order_id=order_id,
                attempt_type=attempt_type,
                amount=existing.amount,
            )
        ):
            raise DomainError(
                "Idempotency key was already used for a different request",
                status_code=409,
            )
        return existing

    legacy_attempts = list(
        db.scalars(
            select(PaymentAttempt).where(
                PaymentAttempt.legacy_idempotency_key == idempotency_key
            )
        ).all()
    )
    if not legacy_attempts:
        return None
    legacy_match = next(
        (
            attempt
            for attempt in legacy_attempts
            if attempt.order_id == order_id and attempt.attempt_type == attempt_type
        ),
        None,
    )
    if legacy_match is None or legacy_match.request_fingerprint != _request_fingerprint(
        user_id=user_id,
        order_id=order_id,
        attempt_type=attempt_type,
        amount=legacy_match.amount,
    ):
        raise DomainError(
            "Idempotency key was already used for a different request",
            status_code=409,
        )
    return legacy_match


def _lock_owned_order_context(
    db: Session,
    *,
    order_id: int,
    user_id: int,
) -> tuple[Slot, Order]:
    slot_id = db.scalar(
        select(Order.slot_id).where(Order.id == order_id, Order.user_id == user_id)
    )
    if slot_id is None:
        raise DomainError("Order not found", status_code=404)
    slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
    )
    if slot is None or order is None:
        raise DomainError("Order not found", status_code=404)
    return slot, order


def _get_attempt_by_key(
    db: Session,
    *,
    idempotency_key: UUID,
    order_id: int,
    attempt_type: PaymentAttemptType,
) -> PaymentAttempt | None:
    existing = db.scalar(
        select(PaymentAttempt)
        .where(PaymentAttempt.idempotency_key == idempotency_key)
        .with_for_update()
    )
    if existing is not None:
        return existing
    return db.scalar(
        select(PaymentAttempt)
        .where(
            PaymentAttempt.legacy_idempotency_key == idempotency_key,
            PaymentAttempt.order_id == order_id,
            PaymentAttempt.attempt_type == attempt_type,
        )
        .with_for_update()
    )


def _utc(value: datetime | None) -> datetime:
    current_time = value or datetime.now(UTC)
    if current_time.tzinfo is None:
        return current_time.replace(tzinfo=UTC)
    return current_time.astimezone(UTC)


def _new_attempt(
    *,
    order: Order,
    attempt_type: PaymentAttemptType,
    amount: Decimal,
    idempotency_key: UUID,
    request_fingerprint: str,
    succeeded: bool,
    now: datetime,
) -> PaymentAttempt:
    return PaymentAttempt(
        order_id=order.id,
        attempt_type=attempt_type,
        amount=amount,
        status=(
            PaymentAttemptStatus.SUCCEEDED if succeeded else PaymentAttemptStatus.FAILED
        ),
        idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint,
        simulation_reference=f"sim_{uuid4().hex}",
        completed_at=now,
        created_at=now,
        updated_at=now,
    )


def _is_slot_active(slot: Slot, now: datetime) -> bool:
    expires_at = slot.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return slot.status == SlotStatus.OPEN and now < expires_at


def _resolve_idempotency_race(
    db: Session,
    *,
    idempotency_key: UUID,
    request_fingerprint: str,
    order_id: int,
    user_id: int,
    cause: IntegrityError,
) -> PaymentAction:
    db.rollback()
    existing = db.scalar(
        select(PaymentAttempt).where(PaymentAttempt.idempotency_key == idempotency_key)
    )
    if existing is None:
        legacy_exists = db.scalar(
            select(PaymentAttempt.id).where(
                PaymentAttempt.legacy_idempotency_key == idempotency_key
            ).limit(1)
        )
        if legacy_exists is not None:
            raise DomainError(
                "Idempotency key was already used for a different request",
                status_code=409,
            ) from cause
        constraint_name = getattr(
            getattr(cause.orig, "diag", None),
            "constraint_name",
            None,
        )
        if constraint_name == "uq_payment_attempts_successful_type":
            raise DomainError(
                "Order already has a successful payment or refund",
                status_code=409,
            ) from cause
        raise cause
    if existing.request_fingerprint != request_fingerprint:
        raise DomainError(
            "Idempotency key was already used for a different request",
            status_code=409,
        ) from cause
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == user_id)
    )
    if order is None:
        raise DomainError("Order not found", status_code=404) from cause
    return PaymentAction(order=order, attempt=existing)


def _commit_attempt(
    db: Session,
    *,
    attempt: PaymentAttempt,
    idempotency_key: UUID,
    request_fingerprint: str,
    user_id: int,
) -> PaymentAction:
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError as exc:
        return _resolve_idempotency_race(
            db,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            order_id=attempt.order_id,
            user_id=user_id,
            cause=exc,
        )
    return PaymentAction(order=attempt.order, attempt=attempt)


def initiate_payment(
    db: Session,
    *,
    order_id: int,
    user_id: int,
    idempotency_key: UUID,
    simulator: PaymentSimulator | None = None,
    now: datetime | None = None,
) -> PaymentAction:
    current_time = _utc(now)
    try:
        _preflight_idempotency_key(
            db,
            idempotency_key=idempotency_key,
            order_id=order_id,
            user_id=user_id,
            attempt_type=PaymentAttemptType.PAYMENT,
        )
        slot, order = _lock_owned_order_context(db, order_id=order_id, user_id=user_id)
        amount = order.total_amount
        request_fingerprint = _request_fingerprint(
            user_id=user_id,
            order_id=order.id,
            attempt_type=PaymentAttemptType.PAYMENT,
            amount=amount,
        )
        existing = _get_attempt_by_key(
            db,
            idempotency_key=idempotency_key,
            order_id=order.id,
            attempt_type=PaymentAttemptType.PAYMENT,
        )
        if existing is not None:
            if existing.request_fingerprint != request_fingerprint:
                raise DomainError(
                    "Idempotency key was already used for a different request",
                    status_code=409,
                )
            if expire_open_slot_if_due(db, slot, now=current_time):
                db.commit()
            return PaymentAction(order=order, attempt=existing)

        if expire_open_slot_if_due(db, slot, now=current_time):
            db.commit()
            raise DomainError("Slot has expired", status_code=409)
        if not _is_slot_active(slot, current_time) or slot.delivery_batch is not None:
            raise DomainError("Payment is only available while the slot is active", status_code=409)
        if order.status == OrderStatus.CANCELLED or order.payment_status != PaymentStatus.PENDING:
            raise DomainError("Order is not eligible for payment", status_code=409)
        if order.status != OrderStatus.PENDING_PAYMENT:
            raise DomainError("Order is not awaiting payment", status_code=409)

        successful_payment = db.scalar(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.order_id == order.id,
                PaymentAttempt.attempt_type == PaymentAttemptType.PAYMENT,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
            .with_for_update()
        )
        if successful_payment is not None:
            raise DomainError("Order already has a successful payment", status_code=409)

        outcome = (simulator or simulate_payment_outcome)(PaymentAttemptType.PAYMENT)
        completed_at = datetime.now(UTC)
        if expire_open_slot_if_due(db, slot, now=completed_at):
            attempt = _new_attempt(
                order=order,
                attempt_type=PaymentAttemptType.PAYMENT,
                amount=amount,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                succeeded=False,
                now=completed_at,
            )
            return _commit_attempt(
                db,
                attempt=attempt,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                user_id=user_id,
            )

        attempt = _new_attempt(
            order=order,
            attempt_type=PaymentAttemptType.PAYMENT,
            amount=amount,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            succeeded=outcome,
            now=completed_at,
        )
        if outcome:
            order.payment_status = PaymentStatus.PAID
            order.status = OrderStatus.CONFIRMED
        return _commit_attempt(
            db,
            attempt=attempt,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            user_id=user_id,
        )
    except Exception:
        db.rollback()
        raise


def cancel_order(
    db: Session,
    *,
    order_id: int,
    user_id: int,
    idempotency_key: UUID,
    simulator: PaymentSimulator | None = None,
    now: datetime | None = None,
) -> PaymentAction:
    current_time = _utc(now)
    try:
        _preflight_idempotency_key(
            db,
            idempotency_key=idempotency_key,
            order_id=order_id,
            user_id=user_id,
            attempt_type=PaymentAttemptType.REFUND,
        )
        slot, order = _lock_owned_order_context(db, order_id=order_id, user_id=user_id)
        successful_payment: PaymentAttempt | None = None
        if order.payment_status in {PaymentStatus.PAID, PaymentStatus.REFUNDED}:
            successful_payment = db.scalar(
                select(PaymentAttempt)
                .where(
                    PaymentAttempt.order_id == order.id,
                    PaymentAttempt.attempt_type == PaymentAttemptType.PAYMENT,
                    PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
                )
                .with_for_update()
            )
        existing_refund = _get_attempt_by_key(
            db,
            idempotency_key=idempotency_key,
            order_id=order.id,
            attempt_type=PaymentAttemptType.REFUND,
        )
        if existing_refund is not None:
            if successful_payment is None:
                raise DomainError("Successful payment history is missing", status_code=409)
            request_fingerprint = _request_fingerprint(
                user_id=user_id,
                order_id=order.id,
                attempt_type=PaymentAttemptType.REFUND,
                amount=successful_payment.amount,
            )
            if existing_refund.request_fingerprint != request_fingerprint:
                raise DomainError(
                    "Idempotency key was already used for a different request",
                    status_code=409,
                )
            if expire_open_slot_if_due(db, slot, now=current_time):
                db.commit()
            return PaymentAction(order=order, attempt=existing_refund)

        if order.status == OrderStatus.CANCELLED:
            if order.payment_status == PaymentStatus.REFUNDED:
                successful_refund = db.scalar(
                    select(PaymentAttempt)
                    .where(
                        PaymentAttempt.order_id == order.id,
                        PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
                        PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
                    )
                    .with_for_update()
                )
                if successful_refund is not None:
                    return PaymentAction(order=order, attempt=successful_refund)
            if expire_open_slot_if_due(db, slot, now=current_time):
                db.commit()
            return PaymentAction(order=order, attempt=None)

        if expire_open_slot_if_due(db, slot, now=current_time):
            db.commit()
            raise DomainError("Slot has expired", status_code=409)
        if not _is_slot_active(slot, current_time) or slot.delivery_batch is not None:
            raise DomainError(
                "Cancellation is only available while the slot is active",
                status_code=409,
            )

        if order.payment_status == PaymentStatus.PENDING:
            if order.status != OrderStatus.PENDING_PAYMENT:
                raise DomainError("Order cannot be cancelled in its current state", status_code=409)
            if expire_open_slot_if_due(db, slot, now=datetime.now(UTC)):
                db.commit()
                raise DomainError("Slot has expired", status_code=409)
            order.status = OrderStatus.CANCELLED
            db.commit()
            return PaymentAction(order=order, attempt=None)

        if order.payment_status != PaymentStatus.PAID or order.status != OrderStatus.CONFIRMED:
            raise DomainError("Order cannot be cancelled in its current state", status_code=409)
        if successful_payment is None:
            raise DomainError("Successful payment history is missing", status_code=409)

        successful_refund = db.scalar(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.order_id == order.id,
                PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
            .with_for_update()
        )
        if successful_refund is not None:
            raise DomainError("Order already has a successful refund", status_code=409)

        amount = successful_payment.amount
        request_fingerprint = _request_fingerprint(
            user_id=user_id,
            order_id=order.id,
            attempt_type=PaymentAttemptType.REFUND,
            amount=amount,
        )
        outcome = (simulator or simulate_payment_outcome)(PaymentAttemptType.REFUND)
        completed_at = datetime.now(UTC)
        if expire_open_slot_if_due(db, slot, now=completed_at):
            attempt = _new_attempt(
                order=order,
                attempt_type=PaymentAttemptType.REFUND,
                amount=amount,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                succeeded=False,
                now=completed_at,
            )
            return _commit_attempt(
                db,
                attempt=attempt,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                user_id=user_id,
            )

        attempt = _new_attempt(
            order=order,
            attempt_type=PaymentAttemptType.REFUND,
            amount=amount,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            succeeded=outcome,
            now=completed_at,
        )
        if outcome:
            order.payment_status = PaymentStatus.REFUNDED
            order.status = OrderStatus.CANCELLED
        return _commit_attempt(
            db,
            attempt=attempt,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            user_id=user_id,
        )
    except Exception:
        db.rollback()
        raise


def list_payment_attempts(
    db: Session,
    *,
    order_id: int,
    user_id: int,
) -> list[PaymentAttempt]:
    owned_order = db.scalar(
        select(Order.id).where(Order.id == order_id, Order.user_id == user_id)
    )
    if owned_order is None:
        raise DomainError("Order not found", status_code=404)
    return list(
        db.scalars(
            select(PaymentAttempt)
            .where(PaymentAttempt.order_id == order_id)
            .order_by(PaymentAttempt.created_at, PaymentAttempt.id)
        ).all()
    )
