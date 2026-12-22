from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.exceptions import DomainError
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.delivery import DeliveryPartner, FleetVehicle
from app.models.enums import AssignmentStatus, BatchStatus, Role
from app.models.order import Order
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.delivery import (
    DeliveryAssignmentProgressRequest,
    DeliveryAssignmentRead,
    DeliveryAssignmentUpdate,
)
from app.schemas.operations import (
    DeliveryPartnerRead,
    DeliveryTrackingRead,
    FleetAllocationRead,
    FleetVehicleRead,
    FleetVehicleUpdate,
    OperationsBatchDetailRead,
    OperationsBatchRead,
    OperationsOverviewRead,
)
from app.schemas.pickup import PickupCredentialRequest, PickupRecordRead
from app.schemas.websocket import EventEnvelope, EventType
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
from app.services.fleet_service import (
    advance_tracking,
    assign_proposed_fleet,
    allocate_ready_batch,
    get_tracking,
    list_fleet_vehicles,
)
from app.websocket.events import (
    publish_operations_event,
)
from app.websocket.manager import manager

router = APIRouter()
operations_user = require_role(Role.OPERATIONS)
AUTH_ERROR_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token"},
    403: {"model": ErrorResponse, "description": "Operations role is required"},
}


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


@router.get("/health", responses=AUTH_ERROR_RESPONSES)
def operations_health(_: User = Depends(operations_user)) -> dict[str, str]:
    return {"status": "ok"}


@router.get(
    "/overview",
    response_model=OperationsOverviewRead,
    responses=AUTH_ERROR_RESPONSES,
)
def overview(
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> OperationsOverviewRead:
    return operations_overview(db)


def _tracking_read(tracking) -> DeliveryTrackingRead:
    return DeliveryTrackingRead.model_validate(tracking)


@router.get(
    "/fleet/vehicles",
    response_model=list[FleetVehicleRead],
)
def fleet_vehicles(
    campus_id: int | None = Query(default=None, ge=1),
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[FleetVehicleRead]:
    vehicles = list_fleet_vehicles(db, campus_id=campus_id)
    return [FleetVehicleRead.model_validate(vehicle) for vehicle in vehicles]


@router.patch(
    "/fleet/vehicles/{vehicle_id}",
    response_model=FleetVehicleRead,
)
def update_fleet_vehicle(
    vehicle_id: int,
    body: FleetVehicleUpdate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetVehicleRead:
    vehicle = db.scalar(
        select(FleetVehicle).where(FleetVehicle.id == vehicle_id).with_for_update()
    )
    if vehicle is None:
        raise DomainError("Fleet vehicle not found", status_code=404)
    minimum = body.min_item_capacity if body.min_item_capacity is not None else vehicle.min_item_capacity
    maximum = body.max_item_capacity if body.max_item_capacity is not None else vehicle.max_item_capacity
    if minimum < 1 or maximum < minimum:
        raise DomainError("Invalid fleet capacity range", status_code=422)
    vehicle.min_item_capacity = minimum
    vehicle.max_item_capacity = maximum
    if body.is_active is not None:
        vehicle.is_active = body.is_active
    if body.is_operational is not None:
        vehicle.is_operational = body.is_operational
    if body.is_available is not None:
        vehicle.is_available = body.is_available
    db.commit()
    db.refresh(vehicle)
    return FleetVehicleRead.model_validate(vehicle)


@router.get(
    "/fleet/partners",
    response_model=list[DeliveryPartnerRead],
)
def fleet_partners(
    campus_id: int | None = Query(default=None, ge=1),
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[DeliveryPartnerRead]:
    query = select(DeliveryPartner).order_by(
        DeliveryPartner.campus_id,
        DeliveryPartner.is_available.desc(),
        DeliveryPartner.id,
    )
    if campus_id is not None:
        query = query.where(DeliveryPartner.campus_id == campus_id)
    partners = list(db.scalars(query))
    return [DeliveryPartnerRead.model_validate(partner) for partner in partners]


@router.post(
    "/batches/{batch_id}/allocation",
    response_model=FleetAllocationRead,
)
async def retry_allocation(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetAllocationRead:
    tracking = allocate_ready_batch(db, batch_id)
    await publish_operations_event(
        db.get(DeliveryBatch, batch_id),
        EventType.BATCH_UPDATED,
        {
            "batch_id": batch_id,
            "allocation_status": tracking.allocation_status.value,
            "tracking_status": tracking.status.value,
        },
    )
    return FleetAllocationRead(
        batch_id=batch_id,
        item_count=tracking.item_count,
        allocation_status=tracking.allocation_status,
        tracking_status=tracking.status,
        allocation_reason=tracking.allocation_reason,
        vehicle_id=tracking.vehicle_id,
        partner_id=tracking.partner_id,
    )


@router.post(
    "/batches/{batch_id}/allocation/assign",
    response_model=FleetAllocationRead,
)
async def assign_allocation(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetAllocationRead:
    tracking = assign_proposed_fleet(db, batch_id)
    batch = db.get(DeliveryBatch, batch_id)
    if batch is not None:
        await publish_operations_event(
            batch,
            EventType.BATCH_UPDATED,
            {
                "batch_id": batch_id,
                "status": batch.status.value,
                "allocation_status": tracking.allocation_status.value,
                "tracking_status": tracking.status.value,
            },
        )
    return FleetAllocationRead(
        batch_id=batch_id,
        item_count=tracking.item_count,
        allocation_status=tracking.allocation_status,
        tracking_status=tracking.status,
        allocation_reason=tracking.allocation_reason,
        vehicle_id=tracking.vehicle_id,
        partner_id=tracking.partner_id,
    )


@router.get(
    "/batches/{batch_id}/tracking",
    response_model=DeliveryTrackingRead,
)
def delivery_tracking(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryTrackingRead:
    return _tracking_read(get_tracking(db, batch_id))


@router.post(
    "/batches/{batch_id}/tracking/advance",
    response_model=DeliveryTrackingRead,
)
async def advance_delivery_tracking(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryTrackingRead:
    tracking = advance_tracking(db, batch_id)
    batch = db.get(DeliveryBatch, batch_id)
    if batch is not None:
        await publish_operations_event(
            batch,
            EventType.BATCH_UPDATED,
            {
                "batch_id": batch_id,
                "tracking_status": tracking.status.value,
                "route_progress": tracking.route_progress,
            },
        )
    return _tracking_read(tracking)


@router.get(
    "/batches",
    response_model=list[OperationsBatchRead],
    responses=AUTH_ERROR_RESPONSES,
)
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


@router.get(
    "/batches/{batch_id}",
    response_model=OperationsBatchDetailRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Batch not found"},
    },
)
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
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Batch not found"},
        409: {"model": ErrorResponse, "description": "Batch is not ready for assignment"},
    },
)
async def create_assignment(
    batch_id: int,
    body: DeliveryAssignmentUpdate,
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
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Batch or assignment not found"},
        409: {"model": ErrorResponse, "description": "Invalid assignment transition"},
    },
)
async def update_assignment_status_endpoint(
    batch_id: int,
    body: DeliveryAssignmentProgressRequest,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryAssignmentRead:
    assignment = update_assignment_status(
        db, batch_id=batch_id, status=AssignmentStatus(body.status)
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
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Batch not found"},
        409: {"model": ErrorResponse, "description": "Batch is not assignable for dispatch"},
    },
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
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Batch not found"},
        409: {"model": ErrorResponse, "description": "Batch is not eligible for arrival"},
    },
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
    responses={
        **AUTH_ERROR_RESPONSES,
        403: {
            "model": ErrorResponse,
            "description": "Operations role required or pickup credential is invalid",
        },
        404: {"model": ErrorResponse, "description": "Order or pickup record not found"},
        409: {"model": ErrorResponse, "description": "Pickup is not eligible"},
    },
)
async def verify_pickup_endpoint(
    order_id: int,
    body: PickupCredentialRequest = Body(
        ..., description="Provide exactly one of otp_code or qr_token."
    ),
    user: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> PickupRecordRead:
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
        if order.batch_id is not None:
            batch = db.get(DeliveryBatch, order.batch_id)
            batch_completed = (
                batch is not None and batch.status == BatchStatus.COMPLETED
            )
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
