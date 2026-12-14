from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.enums import BatchStatus, OrderStatus, PaymentStatus, SlotStatus
from app.models.order import Order
from app.models.slot import Slot
from app.services.delivery_charge import calculate_delivery_shares


def finalize_batch(
    db: Session,
    *,
    slot_id: int,
    total_delivery_charge: Decimal,
) -> DeliveryBatch:
    slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
    try:
        if slot is None:
            raise DomainError("Slot not found", status_code=404)
        if slot.status not in (SlotStatus.OPEN, SlotStatus.LOCKED):
            raise DomainError("Slot cannot be finalized in its current state", status_code=409)
        if db.scalar(select(DeliveryBatch.id).where(DeliveryBatch.slot_id == slot.id)) is not None:
            raise DomainError("Slot already has a finalized batch", status_code=409)

        campus = db.get(Campus, slot.campus_id)
        if campus is None or not campus.is_active:
            raise DomainError("Slot campus is not active")

        confirmed_orders = list(
            db.scalars(
                select(Order)
                .where(
                    Order.slot_id == slot.id,
                    Order.status == OrderStatus.CONFIRMED,
                    Order.payment_status == PaymentStatus.PAID,
                )
                .order_by(Order.created_at, Order.id)
                .with_for_update()
            )
        )
        if not confirmed_orders:
            raise DomainError("A batch requires at least one confirmed, paid order")
        if any(
            order.restaurant_id != slot.restaurant_id or order.campus_id != slot.campus_id
            for order in confirmed_orders
        ):
            raise DomainError("Batch orders must use the slot's campus and restaurant")

        try:
            shares = calculate_delivery_shares(
                total_delivery_charge,
                (order.id for order in confirmed_orders),
            )
        except ValueError as exc:
            raise DomainError(str(exc)) from exc
        batch_total = sum(shares.values(), Decimal("0.00"))
        finalized_at = datetime.now(timezone.utc)
        batch = DeliveryBatch(
            slot_id=slot.id,
            campus_id=slot.campus_id,
            restaurant_id=slot.restaurant_id,
            status=BatchStatus.CREATED,
            total_delivery_charge=batch_total,
            finalized_at=finalized_at,
        )
        for order in confirmed_orders:
            order.delivery_share = shares[order.id]
            order.total_amount = order.items_subtotal + shares[order.id]
        slot.status = SlotStatus.LOCKED
        db.add(batch)
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise
