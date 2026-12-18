import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.enums import BatchStatus, OrderStatus
from app.models.order import Order
from app.models.pickup import PickupRecord


def verify_pickup(
    db: Session,
    *,
    order_id: int,
    otp_code: str | None = None,
    qr_token: str | None = None,
    verified_by_id: int | None = None,
) -> PickupRecord:
    if (otp_code is None) == (qr_token is None):
        raise DomainError("Provide exactly one OTP or QR token")
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.status != OrderStatus.ARRIVED:
        raise DomainError("Order has not arrived at the pickup point", status_code=409)
    if order.batch_id is None:
        raise DomainError("Order is not a member of a finalized batch", status_code=409)
    batch = db.scalar(
        select(DeliveryBatch)
        .where(DeliveryBatch.id == order.batch_id)
        .with_for_update()
    )
    if batch is None or batch.status != BatchStatus.ARRIVED:
        raise DomainError("Delivery batch has not arrived at the pickup point", status_code=409)
    record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order_id).with_for_update()
    )
    if record is None:
        raise DomainError("Pickup record not found", status_code=404)
    if record.is_collected:
        raise DomainError("Order has already been collected", status_code=409)

    expected = record.otp_code if otp_code is not None else record.qr_token
    supplied = otp_code if otp_code is not None else qr_token
    if not secrets.compare_digest(expected, supplied or ""):
        raise DomainError("Pickup credential does not match this order", status_code=403)

    record.is_collected = True
    record.collected_at = datetime.now(UTC)
    record.verified_by_id = verified_by_id
    order.status = OrderStatus.COLLECTED
    db.commit()
    db.refresh(record)
    return record
