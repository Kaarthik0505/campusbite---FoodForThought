import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.models.enums import (
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    RefundKind,
    Role,
    SlotStatus,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt, RefundAttemptItem
from app.models.slot import Slot
from app.models.user import User
from app.services.slot_service import expire_open_slot_if_due

PaymentSimulator = Callable[[PaymentAttemptType], bool]


@dataclass(frozen=True)
class PaymentAction:
    order: Order
    attempt: PaymentAttempt | None


@dataclass(frozen=True)
class OrderPaymentSummary:
    original_payment_amount: Decimal | None
    successful_refund_total: Decimal
    net_paid_amount: Decimal


@dataclass(frozen=True)
class RejectedItemsRefundRequest:
    order_id: int
    original_payment_attempt_id: UUID
    restaurant_user_id: int
    rejected_item_ids: tuple[int, ...]
    all_rejected_item_ids: tuple[int, ...]
    idempotency_key: UUID


@dataclass(frozen=True)
class RefundItemAllocation:
    order_item_id: int
    item_refund_amount: Decimal
    shared_charge_refund_amount: Decimal


@dataclass(frozen=True)
class ItemRefundAction:
    order: Order
    attempt: PaymentAttempt
    refund_kind: RefundKind
    allocations: tuple[RefundItemAllocation, ...]
    remaining_refundable_amount: Decimal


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


def _item_refund_fingerprint(
    *,
    restaurant_user_id: int,
    order_id: int,
    original_payment_attempt_id: UUID,
    rejected_item_ids: tuple[int, ...],
    amount: Decimal,
) -> str:
    request = {
        "version": 2,
        "user_id": restaurant_user_id,
        "order_id": order_id,
        "attempt_type": PaymentAttemptType.REFUND.value,
        "original_payment_attempt_id": str(original_payment_attempt_id),
        "operation_item_ids": sorted(rejected_item_ids),
        "amount": format(amount.quantize(Decimal("0.01")), ".2f"),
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
    original_payment_attempt_id: UUID | None = None,
    refund_kind: RefundKind | None = None,
) -> PaymentAttempt:
    return PaymentAttempt(
        order_id=order.id,
        original_payment_attempt_id=original_payment_attempt_id,
        attempt_type=attempt_type,
        amount=amount,
        status=(
            PaymentAttemptStatus.SUCCEEDED if succeeded else PaymentAttemptStatus.FAILED
        ),
        idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint,
        refund_kind=refund_kind.value if refund_kind is not None else None,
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
        if constraint_name == "uq_payment_attempts_successful_payment":
            raise DomainError(
                "Order already has a successful payment",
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
                amount=existing_refund.amount,
            )
            if (
                existing_refund.refund_kind != RefundKind.FULL.value
                or existing_refund.request_fingerprint != request_fingerprint
            ):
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
                        PaymentAttempt.refund_kind == RefundKind.FULL.value,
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
                PaymentAttempt.refund_kind == RefundKind.FULL.value,
            )
            .with_for_update()
        )
        if successful_refund is not None:
            raise DomainError("Order already has a successful refund", status_code=409)

        already_refunded = db.scalar(
            select(func.coalesce(func.sum(PaymentAttempt.amount), 0)).where(
                PaymentAttempt.order_id == order.id,
                PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
        )
        amount = successful_payment.amount - Decimal(already_refunded or 0)
        if amount <= 0:
            raise DomainError("No refundable balance remains", status_code=409)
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
                original_payment_attempt_id=successful_payment.id,
                refund_kind=RefundKind.FULL,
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
            original_payment_attempt_id=successful_payment.id,
            refund_kind=RefundKind.FULL,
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


def _lock_refund_order_context(db: Session, *, order_id: int) -> tuple[Slot, Order]:
    slot_id = db.scalar(select(Order.slot_id).where(Order.id == order_id))
    if slot_id is None:
        raise DomainError("Order not found", status_code=404)
    slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id)
        .with_for_update()
    )
    if slot is None or order is None:
        raise DomainError("Order not found", status_code=404)
    db.scalars(
        select(OrderItem)
        .where(OrderItem.order_id == order_id)
        .order_by(OrderItem.id)
        .with_for_update()
    ).all()
    return slot, order


def _successful_refund_total(db: Session, *, order_id: int) -> Decimal:
    amount = db.scalar(
        select(func.coalesce(func.sum(PaymentAttempt.amount), 0)).where(
            PaymentAttempt.order_id == order_id,
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
            PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
        )
    )
    return Decimal(amount or 0).quantize(Decimal("0.01"))


def _item_refund_action_from_attempt(
    db: Session,
    *,
    attempt: PaymentAttempt,
) -> ItemRefundAction:
    order = db.get(Order, attempt.order_id)
    if order is None or attempt.original_payment_attempt_id is None:
        raise DomainError("Refund history is incomplete", status_code=409)
    original_payment = db.get(PaymentAttempt, attempt.original_payment_attempt_id)
    if original_payment is None:
        raise DomainError("Original successful payment is missing", status_code=409)
    allocations = tuple(
        RefundItemAllocation(
            order_item_id=row.order_item_id,
            item_refund_amount=row.item_refund_amount,
            shared_charge_refund_amount=row.shared_charge_refund_amount,
        )
        for row in db.scalars(
            select(RefundAttemptItem)
            .where(RefundAttemptItem.refund_attempt_id == attempt.id)
            .order_by(RefundAttemptItem.order_item_id)
        ).all()
    )
    return ItemRefundAction(
        order=order,
        attempt=attempt,
        refund_kind=RefundKind(attempt.refund_kind),
        allocations=allocations,
        remaining_refundable_amount=(
            original_payment.amount - _successful_refund_total(db, order_id=order.id)
        ).quantize(Decimal("0.01")),
    )


def _preflight_item_refund(
    db: Session,
    *,
    request: RejectedItemsRefundRequest,
) -> ItemRefundAction | None:
    attempt = db.scalar(
        select(PaymentAttempt).where(
            PaymentAttempt.idempotency_key == request.idempotency_key
        )
    )
    if attempt is None:
        attempt = db.scalar(
            select(PaymentAttempt).where(
                PaymentAttempt.legacy_idempotency_key == request.idempotency_key
            )
        )
    if attempt is None:
        return None
    if (
        attempt.legacy_idempotency_key is not None
        or attempt.order_id != request.order_id
        or attempt.attempt_type != PaymentAttemptType.REFUND
        or attempt.original_payment_attempt_id != request.original_payment_attempt_id
        or attempt.request_fingerprint
        != _item_refund_fingerprint(
            restaurant_user_id=request.restaurant_user_id,
            order_id=request.order_id,
            original_payment_attempt_id=request.original_payment_attempt_id,
            rejected_item_ids=request.rejected_item_ids,
            amount=attempt.amount,
        )
    ):
        raise DomainError(
            "Idempotency key was already used for a different request",
            status_code=409,
        )
    return _item_refund_action_from_attempt(db, attempt=attempt)


def _paise(amount: Decimal) -> int:
    return int(amount.quantize(Decimal("0.01")) * 100)


def _allocate_shared_charge(
    *,
    order_items: tuple[OrderItem, ...],
    order_subtotal: Decimal,
    shared_charge: Decimal,
) -> dict[int, int]:
    total_paise = _paise(shared_charge)
    if total_paise == 0:
        return {item.id: 0 for item in order_items}
    subtotal_paise = _paise(order_subtotal)
    if subtotal_paise <= 0:
        raise DomainError(
            "Shared item charges cannot be allocated without a positive item subtotal",
            status_code=409,
        )
    floors: dict[int, int] = {}
    remainders: list[tuple[int, int]] = []
    for item in order_items:
        numerator = _paise(item.line_total) * total_paise
        floors[item.id] = numerator // subtotal_paise
        remainders.append((numerator % subtotal_paise, item.id))
    undistributed = total_paise - sum(floors.values())
    for _, item_id in sorted(remainders, key=lambda row: (-row[0], row[1]))[:undistributed]:
        floors[item_id] += 1
    return floors


def refund_rejected_items(
    db: Session,
    *,
    request: RejectedItemsRefundRequest,
    simulator: PaymentSimulator | None = None,
    now: datetime | None = None,
) -> ItemRefundAction:
    if (
        request.order_id <= 0
        or request.restaurant_user_id <= 0
        or not request.rejected_item_ids
        or not request.all_rejected_item_ids
        or any(item_id <= 0 for item_id in request.rejected_item_ids)
        or any(item_id <= 0 for item_id in request.all_rejected_item_ids)
        or len(set(request.rejected_item_ids)) != len(request.rejected_item_ids)
        or len(set(request.all_rejected_item_ids)) != len(request.all_rejected_item_ids)
        or not set(request.rejected_item_ids).issubset(request.all_rejected_item_ids)
    ):
        raise DomainError("Invalid item refund request", status_code=422)

    try:
        with db.no_autoflush:
            existing = _preflight_item_refund(db, request=request)
        if existing is not None:
            return existing

        with db.no_autoflush:
            _, order = _lock_refund_order_context(db, order_id=request.order_id)
        db.flush()
        existing = _preflight_item_refund(db, request=request)
        if existing is not None:
            return existing

        restaurant_user = db.scalar(
            select(User).where(
                User.id == request.restaurant_user_id,
                User.role == Role.RESTAURANT,
            )
        )
        if restaurant_user is None or restaurant_user.restaurant_id != order.restaurant_id:
            raise DomainError("Restaurant user cannot refund this order", status_code=403)
        if order.batch_id is None:
            raise DomainError("Order has not been assigned to a finalized batch", status_code=409)
        if order.payment_status != PaymentStatus.PAID or order.status == OrderStatus.CANCELLED:
            raise DomainError("Order is not eligible for an item refund", status_code=409)

        original_payment = db.scalar(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.id == request.original_payment_attempt_id,
                PaymentAttempt.order_id == order.id,
                PaymentAttempt.attempt_type == PaymentAttemptType.PAYMENT,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
            .with_for_update()
        )
        if original_payment is None:
            raise DomainError("Original successful payment is missing", status_code=409)

        order_items = tuple(sorted(order.items, key=lambda item: item.id))
        order_item_ids = {item.id for item in order_items}
        rejected_item_ids = set(request.rejected_item_ids)
        all_rejected_item_ids = set(request.all_rejected_item_ids)
        if not rejected_item_ids.issubset(order_item_ids) or not all_rejected_item_ids.issubset(
            order_item_ids
        ):
            raise DomainError("Rejected items must belong to this order", status_code=409)
        if (
            sum((item.line_total for item in order_items), Decimal("0.00"))
            != order.items_subtotal
        ):
            raise DomainError(
                "Persisted order subtotal does not match item snapshots",
                status_code=409,
            )
        if (
            sum((item.direct_tax_amount for item in order_items), Decimal("0.00"))
            != order.direct_item_tax_total
        ):
            raise DomainError(
                "Persisted item taxes do not match the order snapshot",
                status_code=409,
            )

        if original_payment.amount != order.total_amount:
            raise DomainError(
                "Original payment does not match the persisted order total",
                status_code=409,
            )

        already_refunded_item_ids = set(
            db.scalars(
                select(RefundAttemptItem.order_item_id)
                .join(
                    PaymentAttempt,
                    PaymentAttempt.id == RefundAttemptItem.refund_attempt_id,
                )
                .where(
                    RefundAttemptItem.order_item_id.in_(all_rejected_item_ids),
                    PaymentAttempt.order_id == order.id,
                    PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
                    PaymentAttempt.refund_kind == RefundKind.ITEM_PARTIAL.value,
                    PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
                )
            ).all()
        )
        all_items_rejected = all_rejected_item_ids == order_item_ids
        refund_item_ids = all_rejected_item_ids if all_items_rejected else rejected_item_ids
        pending_item_ids = refund_item_ids - already_refunded_item_ids
        if not pending_item_ids:
            raise DomainError("Rejected items have already been refunded", status_code=409)

        prior_refunds = _successful_refund_total(db, order_id=order.id)
        remaining_balance = (original_payment.amount - prior_refunds).quantize(
            Decimal("0.01")
        )
        if remaining_balance <= 0:
            raise DomainError("No refundable balance remains", status_code=409)

        allocations_in_paise = _allocate_shared_charge(
            order_items=order_items,
            order_subtotal=order.items_subtotal,
            shared_charge=order.shared_item_charge_amount,
        )
        item_by_id = {item.id: item for item in order_items}
        allocations = tuple(
            RefundItemAllocation(
                order_item_id=item_id,
                item_refund_amount=(
                    item_by_id[item_id].line_total
                    + item_by_id[item_id].direct_tax_amount
                ).quantize(Decimal("0.01")),
                shared_charge_refund_amount=(
                    Decimal(allocations_in_paise[item_id]) / 100
                ).quantize(Decimal("0.01")),
            )
            for item_id in sorted(pending_item_ids)
        )
        refund_kind = RefundKind.FULL if all_items_rejected else RefundKind.ITEM_PARTIAL
        if all_items_rejected:
            amount = remaining_balance
        else:
            amount = sum(
                (
                    allocation.item_refund_amount
                    + allocation.shared_charge_refund_amount
                    for allocation in allocations
                ),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"))
            if amount <= 0:
                raise DomainError(
                    "Rejected items have no refundable balance",
                    status_code=409,
                )
        if prior_refunds + amount > original_payment.amount:
            raise DomainError(
                "Cumulative refunds cannot exceed the original payment",
                status_code=409,
            )

        request_fingerprint = _item_refund_fingerprint(
            restaurant_user_id=request.restaurant_user_id,
            order_id=order.id,
            original_payment_attempt_id=original_payment.id,
            rejected_item_ids=request.rejected_item_ids,
            amount=amount,
        )
        completed_at = _utc(now)
        outcome = (simulator or simulate_payment_outcome)(PaymentAttemptType.REFUND)
        attempt = _new_attempt(
            order=order,
            attempt_type=PaymentAttemptType.REFUND,
            amount=amount,
            idempotency_key=request.idempotency_key,
            request_fingerprint=request_fingerprint,
            succeeded=outcome,
            now=completed_at,
            original_payment_attempt_id=original_payment.id,
            refund_kind=refund_kind,
        )
        db.add(attempt)
        db.flush()
        db.add_all(
            [
                RefundAttemptItem(
                    refund_attempt_id=attempt.id,
                    order_item_id=allocation.order_item_id,
                    item_refund_amount=allocation.item_refund_amount,
                    shared_charge_refund_amount=allocation.shared_charge_refund_amount,
                )
                for allocation in allocations
            ]
        )
        if outcome and refund_kind == RefundKind.FULL:
            order.payment_status = PaymentStatus.REFUNDED
            order.status = OrderStatus.CANCELLED
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raced_attempt = db.scalar(
                select(PaymentAttempt).where(
                    PaymentAttempt.idempotency_key == request.idempotency_key
                )
            )
            if raced_attempt is None:
                raise
            replay = _preflight_item_refund(db, request=request)
            if replay is None:
                raise DomainError(
                    "Idempotency key was already used for a different request",
                    status_code=409,
                ) from exc
            return replay

        return ItemRefundAction(
            order=order,
            attempt=attempt,
            refund_kind=refund_kind,
            allocations=allocations,
            remaining_refundable_amount=(
                remaining_balance - amount if outcome else remaining_balance
            ).quantize(Decimal("0.01")),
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


def get_order_payment_summary(
    db: Session,
    *,
    order_id: int,
    user_id: int,
) -> OrderPaymentSummary:
    owned_order = db.scalar(
        select(Order.id).where(Order.id == order_id, Order.user_id == user_id)
    )
    if owned_order is None:
        raise DomainError("Order not found", status_code=404)

    original_payment = db.scalar(
        select(PaymentAttempt).where(
            PaymentAttempt.order_id == order_id,
            PaymentAttempt.attempt_type == PaymentAttemptType.PAYMENT,
            PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
        )
    )
    if original_payment is None:
        return OrderPaymentSummary(
            original_payment_amount=None,
            successful_refund_total=Decimal("0.00"),
            net_paid_amount=Decimal("0.00"),
        )

    successful_refund_total = db.scalar(
        select(func.coalesce(func.sum(PaymentAttempt.amount), Decimal("0.00"))).where(
            PaymentAttempt.order_id == order_id,
            PaymentAttempt.original_payment_attempt_id == original_payment.id,
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
            PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
        )
    )
    if successful_refund_total > original_payment.amount:
        raise RuntimeError(
            f"Successful refunds exceed the original payment for order {order_id}"
        )

    return OrderPaymentSummary(
        original_payment_amount=original_payment.amount,
        successful_refund_total=successful_refund_total,
        net_paid_amount=original_payment.amount - successful_refund_total,
    )


def item_refund_statuses(db: Session, order_ids: list[int]) -> dict[int, str]:
    if not order_ids:
        return {}
    rows = db.execute(
        select(RefundAttemptItem.order_item_id, PaymentAttempt.status)
        .join(
            PaymentAttempt,
            PaymentAttempt.id == RefundAttemptItem.refund_attempt_id,
        )
        .where(
            PaymentAttempt.order_id.in_(order_ids),
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
        )
        .order_by(PaymentAttempt.created_at, PaymentAttempt.id)
    ).all()
    statuses: dict[int, str] = {}
    for item_id, attempt_status in rows:
        if statuses.get(item_id) == "REFUNDED":
            continue
        if attempt_status == PaymentAttemptStatus.SUCCEEDED:
            statuses[item_id] = "REFUNDED"
        elif attempt_status == PaymentAttemptStatus.PENDING:
            statuses[item_id] = "PENDING"
        elif attempt_status == PaymentAttemptStatus.FAILED:
            statuses[item_id] = "FAILED"
    return statuses
