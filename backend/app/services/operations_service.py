from datetime import UTC, datetime
from secrets import token_hex, token_urlsafe

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import (
    DeliveryAssignment,
    DeliveryPartner,
    DeliveryTracking,
    FleetVehicle,
)
from app.models.enums import (
    AssignmentStatus,
    BatchStatus,
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    FleetRouteMilestone,
    OrderStatus,
    PaymentStatus,
)
from app.models.order import Order
from app.models.pickup import PickupRecord
from app.schemas.operations import (
    OperationsBatchDetailRead,
    OperationsBatchRead,
    OperationsOverviewRead,
)
from app.services.pickup_service import verify_pickup as svc_verify_pickup


def operations_overview(db: Session) -> OperationsOverviewRead:
    campus_count = db.scalar(select(func.count()).select_from(Campus)) or 0
    batch_rows = db.execute(
        select(DeliveryBatch.status, func.count()).group_by(DeliveryBatch.status)
    ).all()
    batch_status_counts = {batch_status.value: count for batch_status, count in batch_rows}

    assignment_rows = db.execute(
        select(DeliveryAssignment.status, func.count()).group_by(
            DeliveryAssignment.status
        )
    ).all()
    assignment_status_counts = {
        assignment_status.value: count
        for assignment_status, count in assignment_rows
    }

    order_rows = db.execute(
        select(Order.status, func.count()).group_by(Order.status)
    ).all()
    order_status_counts = {order_status.value: count for order_status, count in order_rows}

    return OperationsOverviewRead(
        campus_count=campus_count,
        batch_count=sum(batch_status_counts.values()),
        batch_status_counts=batch_status_counts,
        assignment_count=sum(assignment_status_counts.values()),
        assignment_status_counts=assignment_status_counts,
        order_count=sum(order_status_counts.values()),
        order_status_counts=order_status_counts,
    )


def list_operations_batches(
    db: Session,
    *,
    status: BatchStatus | None,
    page: int,
    page_size: int,
) -> tuple[list[DeliveryBatch], int]:
    query = select(DeliveryBatch)
    count_query = select(func.count()).select_from(DeliveryBatch)
    if status is not None:
        query = query.where(DeliveryBatch.status == status)
        count_query = count_query.where(DeliveryBatch.status == status)

    total = db.scalar(count_query) or 0
    batches = list(
        db.scalars(
            query.options(selectinload(DeliveryBatch.assignment))
            .order_by(DeliveryBatch.created_at.desc(), DeliveryBatch.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return batches, total


def get_operations_batch_detail(db: Session, batch_id: int) -> DeliveryBatch:
    batch = db.scalar(
        select(DeliveryBatch)
        .where(DeliveryBatch.id == batch_id)
        .options(
            selectinload(DeliveryBatch.slot),
            selectinload(DeliveryBatch.assignment).selectinload(
                DeliveryAssignment.partner
            ),
            selectinload(DeliveryBatch.assignment).selectinload(
                DeliveryAssignment.vehicle
            ),
            selectinload(DeliveryBatch.campus),
            selectinload(DeliveryBatch.tracking).selectinload(
                DeliveryTracking.vehicle
            ),
            selectinload(DeliveryBatch.tracking).selectinload(
                DeliveryTracking.partner
            ),
        )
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


def create_or_update_assignment(
    db: Session,
    *,
    batch_id: int,
    partner_name: str,
    partner_phone: str,
) -> DeliveryAssignment:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.READY:
        raise DomainError(
            "A delivery partner can only be assigned to a ready batch",
            status_code=409,
        )

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    now = datetime.now(UTC)
    if assignment is None:
        assignment = DeliveryAssignment(
            batch_id=batch_id,
            partner_name=partner_name,
            partner_phone=partner_phone,
            status=AssignmentStatus.ASSIGNED,
            assigned_at=now,
        )
        db.add(assignment)
    else:
        assignment.partner_name = partner_name
        assignment.partner_phone = partner_phone
        assignment.status = AssignmentStatus.ASSIGNED
        assignment.assigned_at = now

    batch.status = BatchStatus.ASSIGNED
    db.add(batch)
    db.commit()
    db.refresh(assignment)
    db.refresh(batch)
    return assignment


def update_assignment_status(
    db: Session,
    *,
    batch_id: int,
    status: AssignmentStatus,
) -> DeliveryAssignment:
    if status != AssignmentStatus.IN_TRANSIT:
        raise DomainError(
            "Use the dispatch and arrival actions for assignment lifecycle transitions",
            status_code=409,
        )

    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if assignment is None:
        raise DomainError("Assignment not found", status_code=404)

    if assignment.status != AssignmentStatus.PICKED_UP:
        raise DomainError(
            f"Cannot move assignment from {assignment.status.value} to {status.value}",
            status_code=409,
        )
    if batch.status != BatchStatus.DISPATCHED:
        raise DomainError("Batch must be dispatched before in-transit", status_code=409)

    now = datetime.now(UTC)
    assignment.status = status
    assignment.dispatched_at = assignment.dispatched_at or now

    db.add(assignment)
    tracking = db.scalar(
        select(DeliveryTracking)
        .where(DeliveryTracking.batch_id == batch_id)
        .with_for_update()
    )
    if tracking is None or tracking.status != DeliveryTrackingStatus.AWAITING_PICKUP:
        raise DomainError(
            "The fleet route must reach the restaurant before in-transit",
            status_code=409,
        )
    tracking.status = DeliveryTrackingStatus.IN_TRANSIT
    tracking.route_progress = max(tracking.route_progress, 50)
    tracking.route_milestone = FleetRouteMilestone.RESTAURANT_TO_CAMPUS
    if tracking.pickup_latitude is not None and tracking.pickup_longitude is not None:
        tracking.current_latitude = tracking.pickup_latitude
        tracking.current_longitude = tracking.pickup_longitude
    tracking.last_location_update_at = now
    db.add(tracking)
    db.commit()
    db.refresh(assignment)
    return assignment


def dispatch_batch(db: Session, *, batch_id: int) -> DeliveryBatch:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.ASSIGNED:
        raise DomainError(
            "Batch can be dispatched only from the assigned state",
            status_code=409,
        )

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if assignment is None or assignment.status != AssignmentStatus.ASSIGNED:
        raise DomainError("Batch must be assigned before dispatch", status_code=409)
    tracking = db.scalar(
        select(DeliveryTracking)
        .where(DeliveryTracking.batch_id == batch_id)
        .with_for_update()
    )
    if tracking is None or tracking.status != DeliveryTrackingStatus.AWAITING_PICKUP:
        raise DomainError(
            "The assigned vehicle must reach the restaurant before dispatch",
            status_code=409,
        )

    now = datetime.now(UTC)
    assignment.status = AssignmentStatus.PICKED_UP
    assignment.dispatched_at = now
    batch.status = BatchStatus.DISPATCHED

    for order in _batch_orders(db, batch):
        if order.status == OrderStatus.READY:
            order.status = OrderStatus.DISPATCHED

    db.add(batch)
    db.add(assignment)
    tracking.status = DeliveryTrackingStatus.AWAITING_PICKUP
    tracking.route_milestone = FleetRouteMilestone.AT_RESTAURANT
    tracking.route_progress = max(tracking.route_progress, 50)
    if tracking.pickup_latitude is not None and tracking.pickup_longitude is not None:
        tracking.current_latitude = tracking.pickup_latitude
        tracking.current_longitude = tracking.pickup_longitude
    tracking.last_location_update_at = now
    db.add(tracking)
    db.commit()
    db.refresh(batch)
    db.refresh(assignment)
    return batch


def arrival_batch(db: Session, *, batch_id: int) -> DeliveryBatch:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.DISPATCHED:
        raise DomainError(
            "Batch can be marked arrived only from the dispatched state",
            status_code=409,
        )

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if assignment is None or assignment.status not in (
        AssignmentStatus.PICKED_UP,
        AssignmentStatus.IN_TRANSIT,
    ):
        raise DomainError("Batch must be in transit before arrival", status_code=409)

    tracking = db.scalar(
        select(DeliveryTracking)
        .where(DeliveryTracking.batch_id == batch.id)
        .with_for_update()
    )
    if tracking is None or tracking.status != DeliveryTrackingStatus.ARRIVED:
        raise DomainError(
            "The assigned vehicle must reach the campus before batch arrival",
            status_code=409,
        )

    now = datetime.now(UTC)
    assignment.status = AssignmentStatus.ARRIVED
    assignment.arrived_at = now
    batch.status = BatchStatus.ARRIVED

    for order in _batch_orders(db, batch):
        if order.status == OrderStatus.DISPATCHED:
            order.status = OrderStatus.ARRIVED
        _ensure_pickup_record(db, order)

    db.add(batch)
    db.add(assignment)
    tracking.route_progress = 100
    tracking.route_milestone = FleetRouteMilestone.AT_CAMPUS
    tracking.current_latitude = tracking.destination_latitude
    tracking.current_longitude = tracking.destination_longitude
    tracking.last_location_update_at = now
    db.add(tracking)
    if tracking.vehicle_id is not None:
        vehicle = db.scalar(
            select(FleetVehicle)
            .where(FleetVehicle.id == tracking.vehicle_id)
            .with_for_update()
        )
        if vehicle is not None:
            vehicle.is_available = True
            vehicle.latitude = tracking.destination_latitude
            vehicle.longitude = tracking.destination_longitude
    if tracking.partner_id is not None:
        partner = db.scalar(
            select(DeliveryPartner)
            .where(DeliveryPartner.id == tracking.partner_id)
            .with_for_update()
        )
        if partner is not None:
            partner.is_available = True
    db.commit()
    db.refresh(batch)
    db.refresh(assignment)
    return batch


def _ensure_pickup_record(db: Session, order: Order) -> PickupRecord:
    record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    )
    if record is not None:
        return record
    record = PickupRecord(
        order_id=order.id,
        otp_code=token_hex(4).upper(),
        qr_token=token_urlsafe(32),
        is_collected=False,
    )
    db.add(record)
    db.flush()
    return record


def verify_pickup_for_operations(
    db: Session,
    *,
    order_id: int,
    otp_code: str | None = None,
    qr_token: str | None = None,
    verified_by_id: int | None = None,
) -> PickupRecord:
    return svc_verify_pickup(
        db,
        order_id=order_id,
        otp_code=otp_code,
        qr_token=qr_token,
        verified_by_id=verified_by_id,
    )


def _batch_read(batch: DeliveryBatch) -> OperationsBatchRead:
    return OperationsBatchRead(
        id=batch.id,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        slot_id=batch.slot_id,
        campus_id=batch.campus_id,
        restaurant_id=batch.restaurant_id,
        status=batch.status,
        total_delivery_charge=batch.total_delivery_charge,
        finalized_at=batch.finalized_at,
    )


def _batch_detail_read(batch: DeliveryBatch) -> OperationsBatchDetailRead:
    assignment = batch.assignment
    tracking = batch.tracking
    vehicle = assignment.vehicle if assignment is not None else None
    partner = assignment.partner if assignment is not None else None
    if tracking is not None:
        if vehicle is None and tracking.vehicle_id is not None:
            vehicle = tracking.vehicle
        if partner is None and tracking.partner_id is not None:
            partner = tracking.partner
    return OperationsBatchDetailRead(
        id=batch.id,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        slot_id=batch.slot_id,
        campus_id=batch.campus_id,
        restaurant_id=batch.restaurant_id,
        status=batch.status,
        total_delivery_charge=batch.total_delivery_charge,
        finalized_at=batch.finalized_at,
        assignment_id=assignment.id if assignment else None,
        assignment_status=assignment.status if assignment else None,
        partner_name=(
            assignment.partner_name
            if assignment
            else partner.name if partner else None
        ),
        partner_phone=(
            assignment.partner_phone
            if assignment
            else partner.phone if partner else None
        ),
        vehicle_id=vehicle.id if vehicle else None,
        vehicle_name=vehicle.name if vehicle else None,
        vehicle_type=vehicle.vehicle_type if vehicle else None,
        vehicle_capacity=(
            f"{vehicle.min_item_capacity}-{vehicle.max_item_capacity}"
            if vehicle
            else None
        ),
        item_count=(
            assignment.item_count
            if assignment
            else tracking.item_count if tracking else None
        ),
        order_count=tracking.order_count if tracking else None,
        order_items=(
            [
                {
                    "order_id": order["order_id"],
                    "status": order.get("status", OrderStatus.CONFIRMED.value),
                    "payment_status": order.get("payment_status", PaymentStatus.PAID.value),
                    "item_count": order["item_count"],
                    "items": order["items"],
                }
                for order in (tracking.order_items or [])
            ]
            if tracking
            else None
        ),
        tracking_status=tracking.status if tracking else None,
        allocation_status=tracking.allocation_status if tracking else None,
        allocation_reason=tracking.allocation_reason if tracking else None,
        route_progress=tracking.route_progress if tracking else None,
        used_capacity=tracking.used_capacity if tracking else None,
        remaining_capacity=tracking.remaining_capacity if tracking else None,
        route_milestone=tracking.route_milestone.value if tracking else None,
        current_latitude=tracking.current_latitude if tracking else None,
        current_longitude=tracking.current_longitude if tracking else None,
        destination_latitude=tracking.destination_latitude if tracking else None,
        destination_longitude=tracking.destination_longitude if tracking else None,
        hub_latitude=tracking.hub_latitude if tracking else None,
        hub_longitude=tracking.hub_longitude if tracking else None,
        route_waypoints=tracking.route_waypoints if tracking else None,
        last_location_update_at=tracking.last_location_update_at if tracking else None,
        route_is_schematic=tracking.route_is_schematic if tracking else True,
        pickup_point_name=batch.campus.pickup_point_name if batch.campus else None,
    )
