from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.enums import BatchStatus, OrderStatus, Role
from app.models.order import Order, OrderItem
from app.models.restaurant import Restaurant
from app.models.user import User

QUEUE_ACTIONABLE_STATUSES = (BatchStatus.CREATED, BatchStatus.SUBMITTED)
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
    query = select(DeliveryBatch).where(DeliveryBatch.restaurant_id == restaurant.id)
    count_query = select(func.count()).select_from(DeliveryBatch).where(
        DeliveryBatch.restaurant_id == restaurant.id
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
    counts = _order_counts(db, [batch.slot_id for batch in batches])
    return batches, counts, total


def _order_counts(db: Session, slot_ids: list[int]) -> dict[int, tuple[int, int]]:
    if not slot_ids:
        return {}
    order_rows = db.execute(
        select(Order.slot_id, func.count(Order.id))
        .where(Order.slot_id.in_(slot_ids), Order.status != OrderStatus.CANCELLED)
        .group_by(Order.slot_id)
    ).all()
    item_rows = db.execute(
        select(Order.slot_id, func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.slot_id.in_(slot_ids), Order.status != OrderStatus.CANCELLED)
        .group_by(Order.slot_id)
    ).all()
    item_counts = {slot_id: int(item_count) for slot_id, item_count in item_rows}
    return {
        slot_id: (order_count, item_counts.get(slot_id, 0))
        for slot_id, order_count in order_rows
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


def load_batch_orders(db: Session, batch: DeliveryBatch) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.slot_id == batch.slot_id, Order.status != OrderStatus.CANCELLED)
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


def _slot_orders(db: Session, batch: DeliveryBatch) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.slot_id == batch.slot_id)
            .with_for_update()
        )
    )


def accept_batch(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    try:
        batch = _locked_batch(db, user, batch_id)
        if batch.status not in QUEUE_ACTIONABLE_STATUSES:
            raise DomainError(
                "Batch cannot be accepted in its current state", status_code=409
            )
        batch.status = BatchStatus.ACCEPTED
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise


def reject_batch(db: Session, user: User, batch_id: int) -> DeliveryBatch:
    try:
        batch = _locked_batch(db, user, batch_id)
        if batch.status not in (
            BatchStatus.CREATED,
            BatchStatus.SUBMITTED,
            BatchStatus.ACCEPTED,
        ):
            raise DomainError(
                "Batch cannot be rejected in its current state", status_code=409
            )
        for order in _slot_orders(db, batch):
            if order.status != OrderStatus.CANCELLED:
                order.status = OrderStatus.CANCELLED
        batch.status = BatchStatus.CANCELLED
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
        for order in _slot_orders(db, batch):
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
        for order in _slot_orders(db, batch):
            if order.status == OrderStatus.PREPARING:
                order.status = OrderStatus.READY
        batch.status = BatchStatus.READY
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise
