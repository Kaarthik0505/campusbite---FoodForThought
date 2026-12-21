from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.exceptions import DomainError
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.enums import AssignmentStatus, BatchStatus, Role
from app.models.order import Order
from app.models.user import User
from app.schemas.delivery import DeliveryAssignmentRead
from app.schemas.operations import (
    AssignmentStatusUpdate,
    DeliveryAssignmentCreate,
    OperationsBatchDetailRead,
    OperationsBatchRead,
    OperationsOverviewRead,
    OperationsPickupVerifyRequest,
)
from app.schemas.pickup import PickupRecordRead
from app.schemas.websocket import EventEnvelope, EventType
from app.services.operations_service import (
    _batch_detail_read,
    _batch_read,
    arrival_batch,
    complete_batch_after_pickup,
    create_or_update_assignment,
    dispatch_batch,
    get_operations_batch_detail,
    list_operations_batches,
    operations_overview,
    update_assignment_status,
    verify_pickup_for_operations,
)
from app.websocket.events import (
    publish_operations_event,
)
from app.websocket.manager import manager

router = APIRouter()
operations_user = require_role(Role.OPERATIONS)


async def _publish_private_event(
    event_type: EventType,
    *,
    entity_id: int,
    room: tuple[str, str],
    payload: dict[str, object],
) -> None:
    event = EventEnvelope(
        event_type=event_type,
        occurred_at=datetime.now(UTC),
        entity_id=str(entity_id),
        payload=payload,
    )
    await manager.broadcast_rooms((room,), event.model_dump(mode="json"))


@router.get("/health")
def operations_health(_: User = Depends(operations_user)) -> dict[str, str]:
    return {"status": "ok"}


@router.get("/overview", response_model=OperationsOverviewRead)
def overview(
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsOverviewRead:
    return operations_overview(db)


@router.get("/batches", response_model=list[OperationsBatchRead])
def list_batches(
    status_filter: BatchStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[OperationsBatchRead]:
    batches, _ = list_operations_batches(
        db, status=status_filter, page=page, page_size=page_size
    )
    return [_batch_read(batch) for batch in batches]


@router.get("/batches/{batch_id}", response_model=OperationsBatchDetailRead)
def batch_detail(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsBatchDetailRead:
    batch = get_operations_batch_detail(db, batch_id)
    return _batch_detail_read(batch)


@router.post(
    "/batches/{batch_id}/assignment",
    response_model=DeliveryAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_assignment(
    batch_id: int,
    body: DeliveryAssignmentCreate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryAssignmentRead:
    assignment = create_or_update_assignment(
        db,
        batch_id=batch_id,
        partner_name=body.partner_name,
        partner_phone=body.partner_phone,
    )
    batch = db.get(DeliveryBatch, batch_id)
    if batch is not None:
        await publish_operations_event(
            batch,
            EventType.DELIVERY_ASSIGNED,
            {
                "batch_id": batch.id,
                "status": assignment.status.value,
                "assigned_at": assignment.assigned_at,
            },
        )
        await publish_operations_event(
            batch,
            EventType.BATCH_UPDATED,
            {
                "batch_id": batch.id,
                "status": batch.status.value,
                "changed_at": batch.updated_at,
            },
        )
    return DeliveryAssignmentRead.model_validate(assignment)


@router.patch(
    "/batches/{batch_id}/assignment/status",
    response_model=DeliveryAssignmentRead,
)
async def update_assignment_status_endpoint(
    batch_id: int,
    body: AssignmentStatusUpdate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryAssignmentRead:
    if body.status != AssignmentStatus.IN_TRANSIT:
        raise DomainError(
            "Use the dispatch, arrival, and pickup actions for those lifecycle transitions",
            status_code=409,
        )
    assignment = update_assignment_status(
        db, batch_id=batch_id, status=body.status
    )
    batch = db.get(DeliveryBatch, batch_id)
    if batch is not None:
        await publish_operations_event(
            batch,
            EventType.BATCH_UPDATED,
            {
                "batch_id": batch.id,
                "status": batch.status.value,
                "assignment_status": assignment.status.value,
                "changed_at": assignment.updated_at,
            },
        )
    return DeliveryAssignmentRead.model_validate(assignment)


@router.post(
    "/batches/{batch_id}/dispatch",
    response_model=OperationsBatchDetailRead,
)
async def dispatch(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsBatchDetailRead:
    batch = dispatch_batch(db, batch_id=batch_id)
    await publish_operations_event(
        batch,
        EventType.DELIVERY_DISPATCHED,
        {
            "batch_id": batch.id,
            "status": batch.status.value,
            "assignment_status": batch.assignment.status.value,
            "dispatched_at": batch.assignment.dispatched_at,
        },
    )
    await publish_operations_event(
        batch,
        EventType.BATCH_UPDATED,
        {
            "batch_id": batch.id,
            "status": batch.status.value,
            "changed_at": batch.updated_at,
        },
    )
    return _batch_detail_read(batch)


@router.post(
    "/batches/{batch_id}/arrival",
    response_model=OperationsBatchDetailRead,
)
async def arrival(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsBatchDetailRead:
    batch = arrival_batch(db, batch_id=batch_id)
    await publish_operations_event(
        batch,
        EventType.DELIVERY_ARRIVED,
        {
            "batch_id": batch.id,
            "campus_id": batch.campus_id,
            "pickup_point_name": batch.campus.pickup_point_name,
            "status": batch.status.value,
            "arrived_at": batch.assignment.arrived_at,
        },
    )
    await publish_operations_event(
        batch,
        EventType.BATCH_UPDATED,
        {
            "batch_id": batch.id,
            "status": batch.status.value,
            "changed_at": batch.updated_at,
        },
    )
    orders = list(db.scalars(select(Order).where(Order.batch_id == batch.id)))
    for order in orders:
        await _publish_private_event(
            EventType.PICKUP_AVAILABLE,
            entity_id=order.id,
            room=("user", str(order.user_id)),
            payload={
                "order_id": order.id,
                "available_at": batch.assignment.arrived_at,
            },
        )
    return _batch_detail_read(batch)


@router.post(
    "/orders/{order_id}/pickup/verify",
    response_model=PickupRecordRead,
)
async def verify_pickup_endpoint(
    order_id: int,
    body: OperationsPickupVerifyRequest | None = None,
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> PickupRecordRead:
    if body is None:
        raise DomainError("Pickup credential is required", status_code=422)
    if (body.otp_code is None) == (body.qr_token is None):
        raise DomainError("Provide exactly one OTP or QR token", status_code=422)

    record = verify_pickup_for_operations(
        db,
        order_id=order_id,
        otp_code=body.otp_code,
        qr_token=body.qr_token,
        verified_by_id=user.id,
    )
    order = db.get(Order, order_id)
    batch_completed = False
    if order is not None:
        batch_completed = complete_batch_after_pickup(db, order)
        await _publish_private_event(
            EventType.PICKUP_COMPLETED,
            entity_id=order.id,
            room=("order", str(order.id)),
            payload={
                "order_id": order.id,
                "batch_id": order.batch_id,
                "status": order.status.value,
                "collected_at": record.collected_at,
            },
        )
        if batch_completed and order.batch_id is not None:
            batch = db.get(DeliveryBatch, order.batch_id)
            if batch is not None:
                await publish_operations_event(
                    batch,
                    EventType.BATCH_UPDATED,
                    {
                        "batch_id": batch.id,
                        "status": batch.status.value,
                        "changed_at": batch.updated_at,
                    },
                )
    return PickupRecordRead.model_validate(record)
