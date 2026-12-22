from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.exceptions import DomainError
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryPartner, FleetVehicle
from app.models.delivery import FleetClassConfig
from app.models.restaurant import MenuItem, Restaurant
from app.models.enums import AssignmentStatus, BatchStatus, Role, VehicleType
from app.schemas.restaurant import MenuItemRead
from app.models.order import Order
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.delivery import (
    DeliveryAssignmentProgressRequest,
    DeliveryAssignmentRead,
)
from app.schemas.operations import (
    DeliveryPartnerRead,
    DeliveryTrackingRead,
    FleetAssignmentRequest,
    FleetCampusRead,
    FleetClassConfigCreate,
    FleetManifestRead,
    FleetMenuItemRead,
    FleetVehicleCreate,
    FleetVehicleRead,
    FleetVehicleUpdate,
    FleetClassConfigRead,
    FleetClassConfigUpdate,
    MenuItemLoadUpdate,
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
    dispatch_batch,
    get_operations_batch_detail,
    list_operations_batches,
    operations_overview,
    update_assignment_status,
    verify_pickup_for_operations,
)
from app.services.fleet_service import (
    advance_tracking,
    assign_fleet_vehicle,
    get_fleet_manifest,
    get_tracking,
    list_fleet_vehicles,
    SUPPORTED_VEHICLE_TYPES,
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


@router.get("/fleet/campuses", response_model=list[FleetCampusRead])
def fleet_campuses(
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[FleetCampusRead]:
    return [
        FleetCampusRead(id=campus.id, name=campus.name)
        for campus in db.scalars(select(Campus).order_by(Campus.name))
    ]


@router.get(
    "/fleet/classes",
    response_model=list[FleetClassConfigRead],
)
def fleet_classes(
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[FleetClassConfigRead]:
    configs = db.scalars(
        select(FleetClassConfig)
        .where(FleetClassConfig.vehicle_type.in_(SUPPORTED_VEHICLE_TYPES))
        .order_by(FleetClassConfig.vehicle_type)
    )
    result = []
    for config in configs:
        counts = db.execute(
            select(
                func.count(FleetVehicle.id),
                func.count(FleetVehicle.id).filter(
                    FleetVehicle.is_available.is_(True),
                    FleetVehicle.is_operational.is_(True),
                ),
            ).where(
                FleetVehicle.vehicle_type == config.vehicle_type,
                FleetVehicle.is_active.is_(True),
            )
        ).one()
        result.append(
            FleetClassConfigRead(
                id=config.id,
                created_at=config.created_at,
                updated_at=config.updated_at,
                vehicle_type=config.vehicle_type,
                maximum_fleet_count=config.maximum_fleet_count,
                minimum_vehicle_capacity=config.minimum_vehicle_capacity,
                maximum_vehicle_capacity=config.maximum_vehicle_capacity,
                active_vehicle_count=int(counts[0]),
                available_vehicle_count=int(counts[1]),
            )
        )
    return result


@router.post(
    "/fleet/classes",
    response_model=FleetClassConfigRead,
    status_code=status.HTTP_201_CREATED,
)
def create_fleet_class(
    body: FleetClassConfigCreate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetClassConfigRead:
    vehicle_type = body.vehicle_type
    if vehicle_type not in SUPPORTED_VEHICLE_TYPES:
        raise DomainError("Unsupported vehicle class", status_code=422)
    if db.scalar(
        select(FleetClassConfig.id).where(FleetClassConfig.vehicle_type == vehicle_type)
    ) is not None:
        raise DomainError("Fleet class is already configured", status_code=409)
    config = FleetClassConfig(
        vehicle_type=vehicle_type,
        maximum_fleet_count=body.maximum_fleet_count,
        minimum_vehicle_capacity=body.minimum_vehicle_capacity,
        maximum_vehicle_capacity=body.maximum_vehicle_capacity,
    )
    db.add(config)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise DomainError("Fleet class is already configured", status_code=409) from error
    db.refresh(config)
    return FleetClassConfigRead(
        id=config.id,
        created_at=config.created_at,
        updated_at=config.updated_at,
        vehicle_type=config.vehicle_type,
        maximum_fleet_count=config.maximum_fleet_count,
        minimum_vehicle_capacity=config.minimum_vehicle_capacity,
        maximum_vehicle_capacity=config.maximum_vehicle_capacity,
        active_vehicle_count=0,
        available_vehicle_count=0,
    )


@router.patch(
    "/fleet/classes/{vehicle_type}",
    response_model=FleetClassConfigRead,
)
def update_fleet_class(
    vehicle_type: str,
    body: FleetClassConfigUpdate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetClassConfigRead:
    try:
        enum_type = VehicleType(vehicle_type)
    except ValueError as error:
        raise DomainError("Unsupported vehicle class", status_code=422) from error
    if enum_type not in SUPPORTED_VEHICLE_TYPES:
        raise DomainError("Unsupported vehicle class", status_code=422)
    config = db.scalar(
        select(FleetClassConfig)
        .where(FleetClassConfig.vehicle_type == enum_type)
        .with_for_update()
    )
    if config is None:
        raise DomainError("Fleet class configuration not found", status_code=404)
    active_vehicles = list(
        db.scalars(
            select(FleetVehicle)
            .where(
                FleetVehicle.vehicle_type == enum_type,
                FleetVehicle.is_active.is_(True),
            )
            .with_for_update()
        )
    )
    if len(active_vehicles) > body.maximum_fleet_count:
        raise DomainError(
            "Maximum fleet count cannot be lower than the active inventory",
            status_code=409,
        )
    if any(
        vehicle.min_item_capacity < body.minimum_vehicle_capacity
        or vehicle.max_item_capacity > body.maximum_vehicle_capacity
        for vehicle in active_vehicles
    ):
        raise DomainError(
            "Update or deactivate existing vehicles before narrowing this capacity range",
            status_code=409,
        )
    config.maximum_fleet_count = body.maximum_fleet_count
    config.minimum_vehicle_capacity = body.minimum_vehicle_capacity
    config.maximum_vehicle_capacity = body.maximum_vehicle_capacity
    db.commit()
    db.refresh(config)
    return FleetClassConfigRead(
        id=config.id,
        created_at=config.created_at,
        updated_at=config.updated_at,
        vehicle_type=config.vehicle_type,
        maximum_fleet_count=config.maximum_fleet_count,
        minimum_vehicle_capacity=config.minimum_vehicle_capacity,
        maximum_vehicle_capacity=config.maximum_vehicle_capacity,
        active_vehicle_count=len(active_vehicles),
        available_vehicle_count=sum(
            vehicle.is_available and vehicle.is_operational
            for vehicle in active_vehicles
        ),
    )


@router.post(
    "/fleet/vehicles",
    response_model=FleetVehicleRead,
    status_code=status.HTTP_201_CREATED,
)
def create_fleet_vehicle(
    body: FleetVehicleCreate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetVehicleRead:
    if body.vehicle_type not in SUPPORTED_VEHICLE_TYPES:
        raise DomainError("Unsupported vehicle class", status_code=422)
    config = db.scalar(
        select(FleetClassConfig)
        .where(FleetClassConfig.vehicle_type == body.vehicle_type)
        .with_for_update()
    )
    if config is None:
        raise DomainError("Fleet class configuration not found", status_code=409)
    if (
        body.min_item_capacity < config.minimum_vehicle_capacity
        or body.max_item_capacity > config.maximum_vehicle_capacity
    ):
        raise DomainError(
            "Vehicle capacity must be within its configured class range",
            status_code=422,
        )
    if db.get(Campus, body.campus_id) is None:
        raise DomainError("Campus not found", status_code=404)
    active_count = db.scalar(
        select(func.count(FleetVehicle.id)).where(
            FleetVehicle.vehicle_type == body.vehicle_type,
            FleetVehicle.is_active.is_(True),
        )
    )
    if int(active_count or 0) >= config.maximum_fleet_count:
        raise DomainError("Maximum fleet count for this class has been reached", status_code=409)
    vehicle = FleetVehicle(
        code=body.code,
        name=body.name,
        vehicle_type=body.vehicle_type,
        campus_id=body.campus_id,
        min_item_capacity=body.min_item_capacity,
        max_item_capacity=body.max_item_capacity,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise DomainError("Fleet vehicle code is already in use", status_code=409) from error
    db.refresh(vehicle)
    return FleetVehicleRead.model_validate(vehicle)


@router.get("/fleet/menu-items", response_model=list[FleetMenuItemRead])
def fleet_menu_items(
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> list[FleetMenuItemRead]:
    rows = db.execute(
        select(MenuItem, Restaurant.name)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .order_by(Restaurant.name, MenuItem.name, MenuItem.id)
    ).all()
    return [
        FleetMenuItemRead(
            id=item.id,
            name=item.name,
            restaurant_name=restaurant_name,
            load_units=item.load_units,
        )
        for item, restaurant_name in rows
    ]


@router.patch(
    "/menu-items/{menu_item_id}/load",
    response_model=MenuItemRead,
)
def update_menu_item_load(
    menu_item_id: int,
    body: MenuItemLoadUpdate,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> MenuItemRead:
    item = db.scalar(
        select(MenuItem).where(MenuItem.id == menu_item_id).with_for_update()
    )
    if item is None:
        raise DomainError("Menu item not found", status_code=404)
    item.load_units = body.load_units
    db.commit()
    db.refresh(item)
    return MenuItemRead.model_validate(item)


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
    vehicle_hint = db.get(FleetVehicle, vehicle_id)
    if vehicle_hint is None:
        raise DomainError("Fleet vehicle not found", status_code=404)
    config = db.scalar(
        select(FleetClassConfig)
        .where(FleetClassConfig.vehicle_type == vehicle_hint.vehicle_type)
        .with_for_update()
    )
    if config is None:
        raise DomainError("Fleet class configuration not found", status_code=409)
    vehicle = db.scalar(
        select(FleetVehicle)
        .where(FleetVehicle.id == vehicle_id)
        .with_for_update()
    )
    if vehicle is None:
        raise DomainError("Fleet vehicle not found", status_code=404)
    if not vehicle.is_available:
        raise DomainError("An assigned vehicle cannot be reconfigured", status_code=409)
    minimum = body.min_item_capacity if body.min_item_capacity is not None else vehicle.min_item_capacity
    maximum = body.max_item_capacity if body.max_item_capacity is not None else vehicle.max_item_capacity
    if (
        minimum < config.minimum_vehicle_capacity
        or maximum > config.maximum_vehicle_capacity
        or maximum < minimum
    ):
        raise DomainError("Invalid fleet capacity range", status_code=422)
    if body.is_active is True and not vehicle.is_active:
        active_count = db.scalar(
            select(func.count(FleetVehicle.id)).where(
                FleetVehicle.vehicle_type == vehicle.vehicle_type,
                FleetVehicle.is_active.is_(True),
            )
        )
        if int(active_count or 0) >= config.maximum_fleet_count:
            raise DomainError(
                "Maximum fleet count for this class has been reached",
                status_code=409,
            )
    vehicle.min_item_capacity = minimum
    vehicle.max_item_capacity = maximum
    if body.is_active is not None:
        vehicle.is_active = body.is_active
    if body.is_operational is not None:
        vehicle.is_operational = body.is_operational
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


@router.get(
    "/batches/{batch_id}/fleet-manifest",
    response_model=FleetManifestRead,
    responses={
        404: {"model": ErrorResponse, "description": "Batch not found"},
        409: {"model": ErrorResponse, "description": "Batch is not ready for fleet allocation"},
        **AUTH_ERROR_RESPONSES,
    },
)
def fleet_manifest(
    batch_id: int,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> FleetManifestRead:
    return FleetManifestRead.model_validate(get_fleet_manifest(db, batch_id))


@router.post(
    "/batches/{batch_id}/allocation/assign",
    response_model=DeliveryTrackingRead,
)
async def assign_allocation(
    batch_id: int,
    body: FleetAssignmentRequest,
    _: User = Depends(operations_user),
    db: Session = Depends(get_db),
) -> DeliveryTrackingRead:
    tracking = assign_fleet_vehicle(
        db,
        batch_id=batch_id,
        vehicle_id=body.vehicle_id,
    )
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
        await publish_operations_event(
            batch,
            EventType.FLEET_ALLOCATED,
            {
                "batch_id": batch_id,
                "vehicle_id": tracking.vehicle_id,
                "vehicle_type": (
                    tracking.vehicle.vehicle_type.value
                    if tracking.vehicle is not None
                    else None
                ),
                "used_capacity": tracking.used_capacity,
                "remaining_capacity": tracking.remaining_capacity,
                "route_milestone": tracking.route_milestone.value,
            },
        )
        await publish_operations_event(
            batch,
            EventType.DELIVERY_ASSIGNED,
            {
                "batch_id": batch_id,
                "assignment_status": batch.assignment.status.value
                if batch.assignment is not None
                else AssignmentStatus.ASSIGNED.value,
                "assigned_at": batch.assignment.assigned_at
                if batch.assignment is not None
                else None,
            },
        )
    return _tracking_read(tracking)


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
        await publish_operations_event(
            batch,
            EventType.FLEET_PROGRESS,
            {
                "batch_id": batch_id,
                "route_milestone": tracking.route_milestone.value,
                "route_progress": tracking.route_progress,
                "tracking_status": tracking.status.value,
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
