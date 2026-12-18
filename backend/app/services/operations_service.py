from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.delivery import DeliveryAssignment
from app.models.enums import AssignmentStatus, BatchStatus


def list_operations_batches(
    db: Session,
    *,
    status: BatchStatus | None = None,
) -> list[DeliveryBatch]:
    statement = (
        select(DeliveryBatch)
        .options(selectinload(DeliveryBatch.assignment))
        .order_by(DeliveryBatch.id)
    )
    if status is not None:
        statement = statement.where(DeliveryBatch.status == status)
    return list(db.scalars(statement))


def get_operations_batch(db: Session, *, batch_id: int) -> DeliveryBatch:
    batch = db.scalar(
        select(DeliveryBatch)
        .options(selectinload(DeliveryBatch.assignment))
        .where(DeliveryBatch.id == batch_id)
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    return batch


def get_operations_overview(db: Session) -> dict[str, int]:
    batches = list(db.scalars(select(DeliveryBatch)))
    return {
        "total_batches": len(batches),
        "ready_for_assignment": sum(
            batch.status == BatchStatus.READY for batch in batches
        ),
        "active_deliveries": sum(
            batch.status in (BatchStatus.ASSIGNED, BatchStatus.DISPATCHED)
            for batch in batches
        ),
        "arrived_batches": sum(
            batch.status == BatchStatus.ARRIVED for batch in batches
        ),
        "completed_batches": sum(
            batch.status == BatchStatus.COMPLETED for batch in batches
        ),
    }


def assign_delivery_partner(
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

    existing = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if existing is not None:
        raise DomainError("Batch already has a delivery assignment", status_code=409)
    if batch.status != BatchStatus.READY:
        raise DomainError(
            "Delivery partner can only be assigned to a READY batch",
            status_code=409,
        )

    now = datetime.now(timezone.utc)
    assignment = DeliveryAssignment(
        batch_id=batch.id,
        partner_name=partner_name,
        partner_phone=partner_phone,
        status=AssignmentStatus.ASSIGNED,
        assigned_at=now,
    )
    batch.status = BatchStatus.ASSIGNED
    db.add(assignment)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(assignment)
    return assignment


def dispatch_batch(db: Session, *, batch_id: int) -> DeliveryAssignment:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.ASSIGNED:
        raise DomainError("Batch must be ASSIGNED before dispatch", status_code=409)

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if assignment is None or assignment.status != AssignmentStatus.ASSIGNED:
        raise DomainError("Valid delivery assignment not found", status_code=409)

    now = datetime.now(timezone.utc)
    assignment.status = AssignmentStatus.PICKED_UP
    assignment.dispatched_at = now
    batch.status = BatchStatus.DISPATCHED
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(assignment)
    return assignment


def mark_delivery_in_transit(db: Session, *, batch_id: int) -> tuple[DeliveryAssignment, bool]:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.DISPATCHED:
        raise DomainError("Batch must be DISPATCHED before going in transit", status_code=409)

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if assignment is None:
        raise DomainError("Valid delivery assignment not found", status_code=409)
    if assignment.status == AssignmentStatus.IN_TRANSIT:
        return assignment, False
    if assignment.status != AssignmentStatus.PICKED_UP:
        raise DomainError("Delivery must be picked up before going in transit", status_code=409)

    assignment.status = AssignmentStatus.IN_TRANSIT
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(assignment)
    return assignment, True


def mark_batch_arrived(db: Session, *, batch_id: int) -> DeliveryAssignment:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.DISPATCHED:
        raise DomainError("Batch must be DISPATCHED before arrival", status_code=409)

    assignment = db.scalar(
        select(DeliveryAssignment)
        .where(DeliveryAssignment.batch_id == batch_id)
        .with_for_update()
    )
    if assignment is None or assignment.status not in (
        AssignmentStatus.PICKED_UP,
        AssignmentStatus.IN_TRANSIT,
    ):
        raise DomainError("Delivery is not in a valid dispatch state", status_code=409)

    now = datetime.now(timezone.utc)
    assignment.status = AssignmentStatus.ARRIVED
    assignment.arrived_at = now
    batch.status = BatchStatus.ARRIVED
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(assignment)
    return assignment
