<<<<<<< HEAD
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
=======
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.exceptions import DomainError
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.delivery import DeliveryAssignment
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
from app.schemas.websocket import EventType
from app.services.operations_service import (
    _batch_detail_read,
    _batch_read,
    arrival_batch,
    create_or_update_assignment,
    dispatch_batch,
    get_operations_batch_detail,
    list_operations_batches,
    operations_overview,
    update_assignment_status,
    verify_pickup_for_operations,
)
from app.websocket.events import (
    delivery_event_payload,
    publish_operations_event,
    publish_order_event,
)
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665

router = APIRouter()

operations_user = require_role(Role.OPERATIONS)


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
    _: User = Depends(operations_user),
) -> dict[str, str]:
    return {"status": "ok"}


<<<<<<< HEAD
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
=======
@router.get("/overview", response_model=OperationsOverviewRead)
def overview(
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsOverviewRead:
    return operations_overview(db)


@router.get("/batches", response_model=list[OperationsBatchRead])
def list_batches(
    status_filter: BatchStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[OperationsBatchRead]:
    batches, _ = list_operations_batches(
        db, status=status_filter, page=page, page_size=page_size
    )
    return [_batch_read(batch) for batch in batches]


@router.get("/batches/{batch_id}", response_model=OperationsBatchDetailRead)
def batch_detail(
    batch_id: int,
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsBatchDetailRead:
    batch = get_operations_batch_detail(db, batch_id)
    return _batch_detail_read(batch)
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665


@router.post(
    "/batches/{batch_id}/assignment",
    response_model=DeliveryAssignmentRead,
<<<<<<< HEAD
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
=======
    status_code=status.HTTP_201_CREATED,
)
async def create_assignment(
    batch_id: int,
    body: DeliveryAssignmentCreate,
    user: User = Depends(operations_user),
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
            delivery_event_payload(batch, assignment),
        )
    return DeliveryAssignmentRead.model_validate(assignment)
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665


@router.patch(
    "/batches/{batch_id}/assignment/status",
    response_model=DeliveryAssignmentRead,
)
<<<<<<< HEAD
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
=======
async def update_assignment_status_endpoint(
    batch_id: int,
    body: AssignmentStatusUpdate,
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryAssignmentRead:
    assignment = update_assignment_status(
        db, batch_id=batch_id, status=body.status
    )
    batch = db.get(DeliveryBatch, batch_id)
    if batch is not None:
        event_type = {
            AssignmentStatus.PICKED_UP: EventType.DELIVERY_DISPATCHED,
            AssignmentStatus.IN_TRANSIT: EventType.DELIVERY_DISPATCHED,
            AssignmentStatus.ARRIVED: EventType.DELIVERY_ARRIVED,
        }.get(assignment.status, EventType.DELIVERY_ASSIGNED)
        await publish_operations_event(
            batch,
            event_type,
            delivery_event_payload(batch, assignment),
        )
    return DeliveryAssignmentRead.model_validate(assignment)


@router.post(
    "/batches/{batch_id}/dispatch",
    response_model=OperationsBatchDetailRead,
)
async def dispatch(
    batch_id: int,
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsBatchDetailRead:
    batch = dispatch_batch(db, batch_id=batch_id)
    await publish_operations_event(
        batch,
        EventType.DELIVERY_DISPATCHED,
        delivery_event_payload(batch, batch.assignment),
    )
    return _batch_detail_read(batch)
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665


@router.post(
    "/batches/{batch_id}/arrival",
<<<<<<< HEAD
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
=======
    response_model=OperationsBatchDetailRead,
)
async def arrival(
    batch_id: int,
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsBatchDetailRead:
    batch = arrival_batch(db, batch_id=batch_id)
    await publish_operations_event(
        batch,
        EventType.DELIVERY_ARRIVED,
        delivery_event_payload(batch, batch.assignment),
    )
    return _batch_detail_read(batch)
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665


@router.post(
    "/orders/{order_id}/pickup/verify",
    response_model=PickupRecordRead,
)
<<<<<<< HEAD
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
=======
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
    if order is not None:
        await publish_order_event(
            order,
            EventType.PICKUP_COMPLETED,
            {
                "order_id": order.id,
                "batch_id": order.batch_id,
                "status": order.status.value,
            },
        )
    return PickupRecordRead.model_validate(record)
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665
