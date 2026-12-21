from datetime import UTC, datetime
from secrets import token_hex, token_urlsafe

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryAssignment
from app.models.enums import AssignmentStatus, BatchStatus, OrderStatus
from app.models.order import Order
from app.models.pickup import PickupRecord
from app.schemas.operations import (
    OperationsBatchDetailRead,
    OperationsBatchRead,
    OperationsOverviewRead,
)
from app.services.pickup_service import verify_pickup as svc_verify_pickup


ASSIGNMENT_TRANSITIONS = {
    AssignmentStatus.UNASSIGNED: (AssignmentStatus.ASSIGNED,),
    AssignmentStatus.ASSIGNED: (AssignmentStatus.PICKED_UP,),
    AssignmentStatus.PICKED_UP: (AssignmentStatus.IN_TRANSIT,),
    AssignmentStatus.IN_TRANSIT: (AssignmentStatus.ARRIVED,),
    AssignmentStatus.ARRIVED: (AssignmentStatus.COMPLETED,),
}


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
            selectinload(DeliveryBatch.assignment),
            selectinload(DeliveryBatch.campus),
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

    allowed = ASSIGNMENT_TRANSITIONS.get(assignment.status, ())
    if status not in allowed:
        raise DomainError(
            f"Cannot move assignment from {assignment.status.value} to {status.value}",
            status_code=409,
        )
    if status == AssignmentStatus.PICKED_UP and batch.status != BatchStatus.ASSIGNED:
        raise DomainError("Batch must be assigned before pickup", status_code=409)
    if status == AssignmentStatus.IN_TRANSIT and batch.status != BatchStatus.DISPATCHED:
        raise DomainError("Batch must be dispatched before in-transit", status_code=409)
    if status == AssignmentStatus.ARRIVED and batch.status != BatchStatus.DISPATCHED:
        raise DomainError("Batch must be dispatched before arrival", status_code=409)

    now = datetime.now(UTC)
    assignment.status = status
    if status == AssignmentStatus.PICKED_UP:
        batch.status = BatchStatus.DISPATCHED
        assignment.dispatched_at = now
    elif status == AssignmentStatus.IN_TRANSIT:
        assignment.dispatched_at = assignment.dispatched_at or now
    elif status == AssignmentStatus.ARRIVED:
        batch.status = BatchStatus.ARRIVED
        assignment.arrived_at = now

    db.add(batch)
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    db.refresh(batch)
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

    now = datetime.now(UTC)
    assignment.status = AssignmentStatus.PICKED_UP
    assignment.dispatched_at = now
    batch.status = BatchStatus.DISPATCHED

    for order in _batch_orders(db, batch):
        if order.status == OrderStatus.READY:
            order.status = OrderStatus.DISPATCHED

    db.add(batch)
    db.add(assignment)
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


def complete_batch_after_pickup(db: Session, order: Order) -> bool:
    if order.batch_id is None:
        return False
    batch = db.scalar(
        select(DeliveryBatch)
        .where(DeliveryBatch.id == order.batch_id)
        .with_for_update()
    )
    if batch is None:
        return False

    members = _batch_orders(db, batch)
    if not members or not all(member.status == OrderStatus.COLLECTED for member in members):
        return False

    batch.status = BatchStatus.COMPLETED
    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch.id)
        .with_for_update()
    )
    if assignment is not None:
        assignment.status = AssignmentStatus.COMPLETED
        db.add(assignment)
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return True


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
        partner_name=assignment.partner_name if assignment else None,
        partner_phone=assignment.partner_phone if assignment else None,
        pickup_point_name=batch.campus.pickup_point_name if batch.campus else None,
    )
