import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.delivery import DeliveryAssignment, DeliveryPartner, DeliveryTracking, FleetVehicle
from app.models.enums import (
    AssignmentStatus,
    BatchStatus,
    DeliveryTrackingStatus,
    OrderStatus,
)
from app.models.order import Order
from app.models.pickup import PickupRecord


def get_student_pickup_credential(
    db: Session,
    *,
    order_id: int,
    user_id: int,
) -> PickupRecord:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user_id))
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.status != OrderStatus.ARRIVED or order.batch_id is None:
        raise DomainError(
            "Pickup credential is not available before arrival",
            status_code=409,
        )

    batch = db.get(DeliveryBatch, order.batch_id)
    if batch is None or batch.status != BatchStatus.ARRIVED:
        raise DomainError(
            "Pickup credential is not available before arrival",
            status_code=409,
        )

    record = db.scalar(select(PickupRecord).where(PickupRecord.order_id == order_id))
    if record is None or record.is_collected:
        raise DomainError("Pickup credential is no longer available", status_code=409)
    return record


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

    order_batch_id = db.scalar(select(Order.batch_id).where(Order.id == order_id))
    if order_batch_id is None:
        if db.scalar(select(Order.id).where(Order.id == order_id)) is None:
            raise DomainError("Order not found", status_code=404)
        raise DomainError("Order is not a member of a finalized batch", status_code=409)

    batch = db.scalar(
        select(DeliveryBatch)
        .where(DeliveryBatch.id == order_batch_id)
        .with_for_update()
    )
    if batch is None or batch.status != BatchStatus.ARRIVED:
        raise DomainError("Delivery batch has not arrived at the pickup point", status_code=409)

    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.status != OrderStatus.ARRIVED:
        raise DomainError("Order has not arrived at the pickup point", status_code=409)
    if order.batch_id != batch.id:
        raise DomainError("Order is not a member of a finalized batch", status_code=409)
    record = db.scalar(
        select(PickupRecord)
        .where(PickupRecord.order_id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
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

    member_statuses = db.scalars(
        select(Order.status).where(Order.batch_id == batch.id)
    )
    if all(status == OrderStatus.COLLECTED for status in member_statuses):
        assignment = db.scalar(
            select(DeliveryAssignment)
            .where(DeliveryAssignment.batch_id == batch.id)
            .with_for_update()
        )
        if assignment is None or assignment.status != AssignmentStatus.ARRIVED:
            raise DomainError(
                "Delivery assignment is not ready to complete",
                status_code=409,
            )
        batch.status = BatchStatus.COMPLETED
        assignment.status = AssignmentStatus.COMPLETED
        tracking = db.scalar(
            select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
        )
        if tracking is not None:
            tracking.status = DeliveryTrackingStatus.ARRIVED
            if tracking.vehicle_id is not None:
                vehicle = db.get(FleetVehicle, tracking.vehicle_id)
                if vehicle is not None:
                    vehicle.is_available = True
            if tracking.partner_id is not None:
                partner = db.get(DeliveryPartner, tracking.partner_id)
                if partner is not None:
                    partner.is_available = True

    db.commit()
    db.refresh(record)
    return record
