from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AliasPath, BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_role
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.enums import AssignmentStatus, BatchStatus, Role
from app.models.user import User
from app.schemas.batch import DeliveryBatchRead
from app.schemas.delivery import (
    DeliveryAssignmentProgressRequest,
    DeliveryAssignmentRead,
    DeliveryAssignmentUpdate,
)
from app.schemas.pickup import PickupCredentialRequest, PickupRecordRead
from app.schemas.websocket import EventEnvelope, EventType
from app.services.operations_service import (
    assign_delivery_partner,
    dispatch_batch,
    get_operations_batch,
    get_operations_overview,
    list_operations_batches,
    mark_delivery_in_transit,
    mark_batch_arrived,
)
from app.services.pickup_service import verify_pickup
from app.websocket.manager import manager

router = APIRouter()


class OperationsOverview(BaseModel):
    total_batches: int
    ready_for_assignment: int
    active_deliveries: int
    arrived_batches: int
    completed_batches: int


class OperationsBatchRead(DeliveryBatchRead):
    assignment_status: AssignmentStatus | None = Field(
        default=None,
        validation_alias=AliasPath("assignment", "status"),
    )


async def publish_event(
    event_type: EventType,
    entity_id: int,
    rooms: tuple[tuple[str, str], ...],
    payload: dict[str, object],
) -> None:
    event = EventEnvelope(
        event_id=uuid4(),
        event_type=event_type,
        occurred_at=datetime.now(timezone.utc),
        entity_id=str(entity_id),
        payload=payload,
    )
    await manager.broadcast_rooms(rooms, event.model_dump(mode="json"))


def batch_rooms(batch_id: int, campus_id: int, restaurant_id: int) -> tuple[tuple[str, str], ...]:
    return (
        ("batch", str(batch_id)),
        ("campus", str(campus_id)),
        ("restaurant", str(restaurant_id)),
    )


@router.get("/health")
def operations_health(
    _: User = Depends(require_role(Role.OPERATIONS)),
) -> dict[str, str]:
    return {"status": "ok"}


@router.get("/overview", response_model=OperationsOverview)
def operations_overview(
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return get_operations_overview(db)


@router.get("/batches", response_model=list[OperationsBatchRead])
def operations_batches(
    status: BatchStatus | None = Query(default=None),
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> list[object]:
    return list_operations_batches(db, status=status)


@router.get("/batches/{batch_id}", response_model=OperationsBatchRead)
def operations_batch_detail(
    batch_id: int,
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> object:
    return get_operations_batch(db, batch_id=batch_id)


@router.post(
    "/batches/{batch_id}/assignment",
    response_model=DeliveryAssignmentRead,
)
async def operations_assign_batch(
    batch_id: int,
    request: DeliveryAssignmentUpdate,
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> object:
    assignment = assign_delivery_partner(
        db,
        batch_id=batch_id,
        partner_name=request.partner_name,
        partner_phone=request.partner_phone,
    )
    batch = db.get(DeliveryBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    rooms = batch_rooms(batch.id, batch.campus_id, batch.restaurant_id)
    await publish_event(
        EventType.DELIVERY_ASSIGNED,
        batch.id,
        rooms,
        {"status": "ASSIGNED", "assigned_at": assignment.assigned_at},
    )
    await publish_event(
        EventType.BATCH_UPDATED,
        batch.id,
        rooms,
        {"status": "ASSIGNED", "changed_at": assignment.assigned_at},
    )
    return assignment


@router.post(
    "/batches/{batch_id}/dispatch",
    response_model=DeliveryAssignmentRead,
)
async def operations_dispatch_batch(
    batch_id: int,
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> object:
    assignment = dispatch_batch(db, batch_id=batch_id)
    batch = db.get(DeliveryBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    rooms = batch_rooms(batch.id, batch.campus_id, batch.restaurant_id)
    await publish_event(
        EventType.DELIVERY_DISPATCHED,
        batch.id,
        rooms,
        {"status": "DISPATCHED", "dispatched_at": assignment.dispatched_at},
    )
    await publish_event(
        EventType.BATCH_UPDATED,
        batch.id,
        rooms,
        {"status": "DISPATCHED", "changed_at": assignment.dispatched_at},
    )
    return assignment


@router.patch(
    "/batches/{batch_id}/assignment/status",
    response_model=DeliveryAssignmentRead,
)
async def operations_update_assignment_status(
    batch_id: int,
    request: DeliveryAssignmentProgressRequest,
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> object:
    assignment, changed = mark_delivery_in_transit(db, batch_id=batch_id)
    if changed:
        batch = db.get(DeliveryBatch, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found")
        await publish_event(
            EventType.BATCH_UPDATED,
            batch.id,
            batch_rooms(batch.id, batch.campus_id, batch.restaurant_id),
            {
                "status": batch.status.value,
                "assignment_status": assignment.status.value,
                "changed_at": assignment.updated_at,
            },
        )
    return assignment


@router.post(
    "/batches/{batch_id}/arrival",
    response_model=DeliveryAssignmentRead,
)
async def operations_arrive_batch(
    batch_id: int,
    _: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> object:
    assignment = mark_batch_arrived(db, batch_id=batch_id)
    batch = db.get(DeliveryBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    campus = db.get(Campus, batch.campus_id)
    if campus is None:
        raise HTTPException(status_code=404, detail="Campus not found")
    rooms = batch_rooms(batch.id, batch.campus_id, batch.restaurant_id)
    await publish_event(
        EventType.DELIVERY_ARRIVED,
        batch.id,
        rooms,
        {
            "status": "ARRIVED",
            "arrival_at": assignment.arrived_at,
            "pickup_point_name": campus.pickup_point_name,
        },
    )
    await publish_event(
        EventType.BATCH_UPDATED,
        batch.id,
        rooms,
        {"status": "ARRIVED", "changed_at": assignment.arrived_at},
    )
    return assignment


@router.post(
    "/orders/{order_id}/pickup/verify",
    response_model=PickupRecordRead,
)
async def operations_verify_pickup(
    order_id: int,
    request: PickupCredentialRequest,
    current_user: User = Depends(require_role(Role.OPERATIONS)),
    db: Session = Depends(get_db),
) -> object:
    record = verify_pickup(
        db,
        order_id=order_id,
        otp_code=request.otp_code,
        qr_token=request.qr_token,
        verified_by_id=current_user.id,
    )
    await publish_event(
        EventType.PICKUP_COMPLETED,
        order_id,
        (("order", str(order_id)),),
        {"order_id": order_id, "status": "COLLECTED", "collected_at": record.collected_at},
    )
    return record
