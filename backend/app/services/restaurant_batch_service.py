from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.enums import (
    BatchStatus,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt, RefundAttemptItem
from app.models.restaurant import Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.payment_service import (
    ItemRefundAction,
    RejectedItemsRefundRequest,
    refund_rejected_items,
)

QUEUE_ACTIONABLE_STATUSES = (BatchStatus.SUBMITTED,)
REJECTABLE_BATCH_STATUSES = (
    BatchStatus.SUBMITTED,
    BatchStatus.ACCEPTED,
    BatchStatus.PREPARING,
)


def get_restaurant_for_user(db: Session, user: User) -> Restaurant:
    if user.role != Role.RESTAURANT:
        raise DomainError("Restaurant access required", status_code=403)
    if user.restaurant_id is None:
        raise DomainError(
            "Restaurant account is not linked to a restaurant", status_code=403
        )
    restaurant = db.get(Restaurant, user.restaurant_id)
    if restaurant is None:
        raise DomainError(
            "Restaurant account is not linked to a restaurant", status_code=403
        )
    return restaurant


def restaurant_overview(db: Session, user: User) -> tuple[Restaurant, dict[str, int], int]:
    restaurant = get_restaurant_for_user(db, user)
    rows = db.execute(
        select(DeliveryBatch.status, func.count())
        .where(DeliveryBatch.restaurant_id == restaurant.id)
        .group_by(DeliveryBatch.status)
    ).all()
    status_counts = {status.value: count for status, count in rows}
    pending = sum(status_counts.get(status.value, 0) for status in QUEUE_ACTIONABLE_STATUSES)
    return restaurant, status_counts, pending


def list_batches(
    db: Session,
    user: User,
    *,
    status: BatchStatus | None,
    page: int,
    page_size: int,
) -> tuple[list[DeliveryBatch], dict[int, tuple[int, int]], int]:
    restaurant = get_restaurant_for_user(db, user)
    if status == BatchStatus.CREATED:
        return [], {}, 0
    query = select(DeliveryBatch).where(
        DeliveryBatch.restaurant_id == restaurant.id,
        DeliveryBatch.status != BatchStatus.CREATED,
    )
    count_query = (
        select(func.count())
        .select_from(DeliveryBatch)
        .where(
            DeliveryBatch.restaurant_id == restaurant.id,
            DeliveryBatch.status != BatchStatus.CREATED,
        )
    )
    if status is not None:
        query = query.where(DeliveryBatch.status == status)
        count_query = count_query.where(DeliveryBatch.status == status)

    total = db.scalar(count_query) or 0
    batches = list(
        db.scalars(
            query.order_by(DeliveryBatch.created_at.desc(), DeliveryBatch.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    counts = _order_counts(db, [batch.id for batch in batches])
    return batches, counts, total


def _order_counts(db: Session, batch_ids: list[int]) -> dict[int, tuple[int, int]]:
    if not batch_ids:
        return {}
    order_rows = db.execute(
        select(Order.batch_id, func.count(Order.id))
        .where(
            Order.batch_id.in_(batch_ids),
            Order.status != OrderStatus.CANCELLED,
            Order.payment_status == PaymentStatus.PAID,
        )
        .group_by(Order.batch_id)
    ).all()
    item_rows = db.execute(
        select(Order.batch_id, func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.batch_id.in_(batch_ids),
            Order.status != OrderStatus.CANCELLED,
            Order.payment_status == PaymentStatus.PAID,
            OrderItem.rejected_at.is_(None),
        )
        .group_by(Order.batch_id)
    ).all()
    item_counts = {batch_id: int(item_count) for batch_id, item_count in item_rows}
    return {
        batch_id: (order_count, item_counts.get(batch_id, 0))
        for batch_id, order_count in order_rows
    }


def get_batch_detail(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    restaurant = get_restaurant_for_user(db, user)
    batch = db.scalar(
        select(DeliveryBatch)
        .where(
            DeliveryBatch.id == batch_id,
            DeliveryBatch.restaurant_id == restaurant.id,
        )
        .options(
            selectinload(DeliveryBatch.slot),
        )
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    return batch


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
    ).all()
    statuses: dict[int, str] = {}
    for item_id, attempt_status in rows:
        current = statuses.get(item_id)
        if current == "REFUNDED":
            continue
        if attempt_status == PaymentAttemptStatus.SUCCEEDED:
            statuses[item_id] = "REFUNDED"
        elif attempt_status == PaymentAttemptStatus.FAILED:
            statuses[item_id] = "FAILED"
    return statuses


def succeeded_refunded_item_ids(db: Session, order_id: int) -> set[int]:
    return set(
        db.scalars(
            select(RefundAttemptItem.order_item_id)
            .join(
                PaymentAttempt,
                PaymentAttempt.id == RefundAttemptItem.refund_attempt_id,
            )
            .where(
                PaymentAttempt.order_id == order_id,
                PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
        ).all()
    )


def load_batch_orders(db: Session, batch: DeliveryBatch) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(
                Order.batch_id == batch.id,
                Order.status != OrderStatus.CANCELLED,
                Order.payment_status == PaymentStatus.PAID,
            )
            .options(selectinload(Order.items).selectinload(OrderItem.menu_item))
            .order_by(Order.created_at, Order.id)
        )
    )


def _locked_batch(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    restaurant = get_restaurant_for_user(db, user)
    batch = db.scalar(
        select(DeliveryBatch)
        .where(
            DeliveryBatch.id == batch_id,
            DeliveryBatch.restaurant_id == restaurant.id,
        )
        .with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    return batch


def _batch_orders(db: Session, batch: DeliveryBatch) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.batch_id == batch.id)
            .with_for_update()
        )
    )


def accept_batch(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    try:
        batch = _locked_batch(db, user, batch_id)
        if batch.status != BatchStatus.SUBMITTED:
            raise DomainError(
                "Only submitted batches can be acknowledged", status_code=409
            )
        batch.status = BatchStatus.ACCEPTED
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise


def mark_preparing(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    try:
        batch = _locked_batch(db, user, batch_id)
        if batch.status != BatchStatus.ACCEPTED:
            raise DomainError(
                "Batch can move to preparation only from the accepted state",
                status_code=409,
            )
        active_orders = [
            order
            for order in _batch_orders(db, batch)
            if order.status != OrderStatus.CANCELLED
            and order.payment_status == PaymentStatus.PAID
        ]
        if not active_orders:
            raise DomainError("No active paid orders remain in this batch", status_code=409)
        for order in active_orders:
            if order.status == OrderStatus.CONFIRMED:
                order.status = OrderStatus.PREPARING
        batch.status = BatchStatus.PREPARING
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise


def mark_ready(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    try:
        batch = _locked_batch(db, user, batch_id)
        if batch.status != BatchStatus.PREPARING:
            raise DomainError(
                "Batch can be marked ready only from the preparing state",
                status_code=409,
            )
        active_orders = [
            order
            for order in _batch_orders(db, batch)
            if order.status != OrderStatus.CANCELLED
            and order.payment_status == PaymentStatus.PAID
        ]
        if not active_orders:
            raise DomainError("No active paid orders remain in this batch", status_code=409)
        for order in active_orders:
            if order.status == OrderStatus.PREPARING:
                order.status = OrderStatus.READY
        batch.status = BatchStatus.READY
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise


def reject_items(
    db: Session,
    user: User,
    batch_id: int,
    order_id: int,
    *,
    item_ids: list[int],
    reason: str,
    idempotency_key: UUID,
    now: datetime | None = None,
) -> ItemRefundAction:
    restaurant = get_restaurant_for_user(db, user)
    if len(set(item_ids)) != len(item_ids):
        raise DomainError("Duplicate item IDs in the rejection request", status_code=422)
    try:
        order = db.scalar(select(Order).where(Order.id == order_id))
        if order is None or order.batch_id != batch_id:
            raise DomainError("Order not found", status_code=404)
        batch = db.get(DeliveryBatch, batch_id)
        if batch is None or batch.restaurant_id != restaurant.id:
            raise DomainError("Batch not found", status_code=404)
        if batch.status not in REJECTABLE_BATCH_STATUSES:
            raise DomainError(
                "Items can be rejected only before the batch is ready",
                status_code=409,
            )

        slot = db.scalar(
            select(Slot).where(Slot.id == order.slot_id).with_for_update()
        )
        order = db.scalar(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .with_for_update()
        )
        items = db.scalars(
            select(OrderItem)
            .where(OrderItem.order_id == order_id)
            .order_by(OrderItem.id)
            .with_for_update()
        ).all()
        if slot is None or order is None:
            raise DomainError("Order not found", status_code=404)

        key_replay = (
            db.scalar(
                select(PaymentAttempt.id).where(
                    PaymentAttempt.idempotency_key == idempotency_key
                )
            )
            is not None
        )
        if not key_replay and (
            order.payment_status != PaymentStatus.PAID
            or order.status == OrderStatus.CANCELLED
        ):
            raise DomainError("Order is not eligible for item rejection", status_code=409)

        item_by_id = {item.id: item for item in items}
        for item_id in item_ids:
            if item_id not in item_by_id:
                raise DomainError("Rejected items must belong to this order", status_code=409)

        if not key_replay:
            already_refunded = succeeded_refunded_item_ids(db, order.id)
            for item_id in item_ids:
                if item_by_id[item_id].rejected_at is not None and item_id in already_refunded:
                    raise DomainError(
                        "Rejected items have already been refunded", status_code=409
                    )
        else:
            for item_id in item_ids:
                rejected_item = item_by_id[item_id]
                if (
                    rejected_item.rejected_at is not None
                    and rejected_item.rejection_reason != reason
                ):
                    raise DomainError(
                        "Idempotency key was already used for a different rejection",
                        status_code=409,
                    )

        staged_at = now or datetime.now(UTC)
        for item_id in item_ids:
            item = item_by_id[item_id]
            if item.rejected_at is None:
                item.rejected_at = staged_at
                item.rejection_reason = reason

        all_rejected_item_ids = tuple(
            sorted(item.id for item in items if item.rejected_at is not None)
        )

        original_payment = db.scalar(
            select(PaymentAttempt).where(
                PaymentAttempt.order_id == order.id,
                PaymentAttempt.attempt_type == PaymentAttemptType.PAYMENT,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
        )
        if original_payment is None:
            raise DomainError("Original successful payment is missing", status_code=409)

        request = RejectedItemsRefundRequest(
            order_id=order.id,
            original_payment_attempt_id=original_payment.id,
            restaurant_user_id=user.id,
            rejected_item_ids=tuple(item_ids),
            all_rejected_item_ids=all_rejected_item_ids,
            idempotency_key=idempotency_key,
        )
        return refund_rejected_items(db, request=request, now=now)
    except Exception:
        db.rollback()
        raise
