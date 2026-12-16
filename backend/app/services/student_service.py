from datetime import datetime, timezone
from secrets import token_hex, token_urlsafe

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.enums import OrderStatus, PaymentStatus, SlotStatus
from app.models.order import Order
from app.models.pickup import PickupRecord
from app.models.slot import Slot, SlotParticipant
from app.models.user import User


def leave_slot(db: Session, *, slot_id: int, user_id: int) -> Slot:
    slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
    if slot is None:
        raise DomainError("Slot not found", status_code=404)
    if slot.status != SlotStatus.OPEN:
        raise DomainError("Cannot leave a slot that is not open", status_code=409)

    participant = db.scalar(
        select(SlotParticipant).where(
            SlotParticipant.slot_id == slot.id,
            SlotParticipant.user_id == user_id,
            SlotParticipant.left_at.is_(None),
        )
    )
    if participant is None:
        raise DomainError("Student is not an active participant", status_code=404)

    participant.left_at = datetime.now(timezone.utc)
    db.add(participant)
    db.commit()
    db.refresh(slot)
    return slot


def cancel_order(db: Session, *, order_id: int, user_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.user_id != user_id:
        raise DomainError("Order does not belong to the caller", status_code=403)
    if order.status == OrderStatus.CANCELLED:
        raise DomainError("Order is already cancelled", status_code=409)
    if order.status not in (OrderStatus.PENDING_PAYMENT, OrderStatus.CONFIRMED):
        raise DomainError("Order cannot be cancelled in its current state", status_code=409)

    order.status = OrderStatus.CANCELLED
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def confirm_payment(db: Session, *, order_id: int, user_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.user_id != user_id:
        raise DomainError("Order does not belong to the caller", status_code=403)
    if order.payment_status != PaymentStatus.PENDING:
        raise DomainError("Payment is not pending", status_code=409)
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise DomainError("Order is not awaiting payment confirmation", status_code=409)

    order.payment_status = PaymentStatus.PAID
    order.status = OrderStatus.CONFIRMED
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def ensure_pickup_record(db: Session, *, order_id: int) -> PickupRecord:
    record = db.scalar(select(PickupRecord).where(PickupRecord.order_id == order_id))
    if record is not None:
        return record
    record = PickupRecord(
        order_id=order_id,
        otp_code=token_hex(4).upper(),
        qr_token=token_urlsafe(32),
        is_collected=False,
    )
    db.add(record)
    db.flush()
    return record


def get_pickup_credential(
    db: Session, *, order_id: int, user_id: int
) -> PickupRecord | None:
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.user_id != user_id:
        raise DomainError("Order does not belong to the caller", status_code=404)
    record = db.scalar(select(PickupRecord).where(PickupRecord.order_id == order_id))
    if record is None:
        return None
    return record