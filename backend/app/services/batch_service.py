from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.enums import (
    BatchStatus,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    RefundKind,
    SlotStatus,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.slot import Slot, SlotEventOutbox
from app.schemas.websocket import EventType
from app.services.reward_eligibility_service import (
    calculate_batch_reward_eligibility,
    credit_batch_rewards,
)


def _queue_slot_event(db: Session, slot: Slot, *, event_type: EventType, now: datetime) -> None:
    dedupe_key = f"{event_type.value}:{slot.id}"
    if db.scalar(select(SlotEventOutbox.id).where(SlotEventOutbox.dedupe_key == dedupe_key)):
        return
    status = SlotStatus.LOCKED if event_type == EventType.SLOT_LOCKED else SlotStatus.EXPIRED
    db.add(
        SlotEventOutbox(
            event_id=uuid4(),
            dedupe_key=dedupe_key,
            event_type=event_type.value,
            entity_id=str(slot.id),
            occurred_at=now,
            payload={"expires_at": slot.expires_at.isoformat(), "status": status.value},
            slot_id=slot.id,
            campus_id=slot.campus_id,
            restaurant_id=slot.restaurant_id,
            next_attempt_at=now,
        )
    )


def _queue_batch_created_event(
    db: Session,
    batch: DeliveryBatch,
    *,
    eligible_order_count: int,
    now: datetime,
) -> None:
    db.add(
        SlotEventOutbox(
            event_id=uuid4(),
            dedupe_key=f"{EventType.BATCH_CREATED.value}:{batch.id}",
            event_type=EventType.BATCH_CREATED.value,
            entity_id=str(batch.id),
            occurred_at=now,
            payload={
                "slot_id": batch.slot_id,
                "campus_id": batch.campus_id,
                "restaurant_id": batch.restaurant_id,
                "eligible_order_count": eligible_order_count,
            },
            slot_id=batch.slot_id,
            campus_id=batch.campus_id,
            restaurant_id=batch.restaurant_id,
            batch_id=batch.id,
            next_attempt_at=now,
        )
    )


def finalize_locked_slot(
    db: Session,
    slot: Slot,
    *,
    now: datetime,
) -> DeliveryBatch | None:
    """Close a due slot while its row lock is held; caller owns the transaction."""
    existing_batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.slot_id == slot.id).with_for_update()
    )
    if existing_batch is not None:
        if slot.status != SlotStatus.LOCKED:
            raise DomainError("Slot and finalized batch state are inconsistent", status_code=409)
        credit_batch_rewards(
            db,
            eligibility=calculate_batch_reward_eligibility(db, batch_id=existing_batch.id),
        )
        return existing_batch

    if slot.status == SlotStatus.EXPIRED:
        return None
    if slot.status != SlotStatus.OPEN:
        raise DomainError("Slot cannot be finalized in its current state", status_code=409)
    expires_at = slot.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    else:
        expires_at = expires_at.astimezone(UTC)
    if now < expires_at:
        raise DomainError("Slot has not expired", status_code=409)

    orders = list(
        db.scalars(
            select(Order).where(Order.slot_id == slot.id).order_by(Order.id).with_for_update()
        ).all()
    )
    order_ids = [order.id for order in orders]
    attempts: list[PaymentAttempt] = []
    if order_ids:
        attempts = list(
            db.scalars(
                select(PaymentAttempt)
                .where(
                    PaymentAttempt.order_id.in_(order_ids),
                    PaymentAttempt.attempt_type.in_(
                        (PaymentAttemptType.PAYMENT, PaymentAttemptType.REFUND)
                    ),
                )
                .order_by(PaymentAttempt.order_id, PaymentAttempt.id)
                .with_for_update()
            ).all()
        )

    payment_by_order: dict[int, PaymentAttempt] = {}
    refunded_order_ids: set[int] = set()
    for attempt in attempts:
        if attempt.status != PaymentAttemptStatus.SUCCEEDED:
            continue
        if attempt.attempt_type == PaymentAttemptType.PAYMENT:
            payment_by_order[attempt.order_id] = attempt
        elif (
            attempt.attempt_type == PaymentAttemptType.REFUND
            and attempt.refund_kind == RefundKind.FULL.value
        ):
            refunded_order_ids.add(attempt.order_id)

    eligible_orders: list[Order] = []
    for order in orders:
        payment = payment_by_order.get(order.id)
        if (
            order.status != OrderStatus.CONFIRMED
            or order.payment_status != PaymentStatus.PAID
            or payment is None
            or order.id in refunded_order_ids
        ):
            continue
        if payment.amount != order.total_amount:
            raise DomainError(
                f"Successful payment amount does not match order {order.id}",
                status_code=409,
            )
        eligible_orders.append(order)

    if not eligible_orders:
        slot.status = SlotStatus.EXPIRED
        _queue_slot_event(db, slot, event_type=EventType.SLOT_EXPIRED, now=now)
        return None

    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=BatchStatus.CREATED,
        total_delivery_charge=None,
    )
    db.add(batch)
    db.flush()
    for order in eligible_orders:
        order.batch_id = batch.id
    db.flush()

    batch.status = BatchStatus.SUBMITTED
    batch.finalized_at = now
    slot.status = SlotStatus.LOCKED
    _queue_slot_event(db, slot, event_type=EventType.SLOT_LOCKED, now=now)
    _queue_batch_created_event(
        db,
        batch,
        eligible_order_count=len(eligible_orders),
        now=now,
    )
    credit_batch_rewards(
        db,
        eligibility=calculate_batch_reward_eligibility(db, batch_id=batch.id),
    )
    return batch


def finalize_batch(
    db: Session,
    *,
    slot_id: int,
    now: datetime | None = None,
) -> DeliveryBatch | None:
    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=UTC)
    else:
        current_time = current_time.astimezone(UTC)
    try:
        slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
        if slot is None:
            raise DomainError("Slot not found", status_code=404)
        batch = finalize_locked_slot(db, slot, now=current_time)
        db.commit()
        if batch is not None:
            db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise
