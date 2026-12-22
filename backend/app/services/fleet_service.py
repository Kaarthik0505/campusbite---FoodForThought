import asyncio
import logging
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.delivery import (
    DeliveryAssignment,
    DeliveryPartner,
    DeliveryTracking,
    FleetClassConfig,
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
    VehicleType,
)
from app.models.order import Order, OrderItem
from app.models.user import User
from app.schemas.websocket import EventType
from app.websocket.events import publish_operations_event

logger = logging.getLogger(__name__)

SUPPORTED_VEHICLE_TYPES = (
    VehicleType.TWO_WHEELER,
    VehicleType.MINI_TRUCK,
    VehicleType.CARGO_VAN,
)


def _batch_manifest(
    db: Session,
    batch: DeliveryBatch,
    *,
    for_update: bool = False,
) -> dict[str, object]:
    order_query = (
        select(Order)
        .where(Order.batch_id == batch.id)
        .order_by(Order.id)
    )
    if for_update:
        order_query = order_query.with_for_update()
    orders = list(db.scalars(order_query))
    order_summaries: list[dict[str, object]] = []
    aggregate_by_item: dict[int, dict[str, object]] = {}
    fulfillable_order_count = 0
    item_count = 0
    total_load = 0

    for order in orders:
        item_query = (
            select(OrderItem)
            .where(OrderItem.order_id == order.id)
            .order_by(OrderItem.id)
        )
        if for_update:
            item_query = item_query.with_for_update()
        items = list(db.scalars(item_query))
        order_is_fulfillable = (
            order.status != OrderStatus.CANCELLED
            and order.payment_status == PaymentStatus.PAID
        )
        item_summaries: list[dict[str, object]] = []
        order_item_count = 0
        for item in items:
            fulfillable = order_is_fulfillable and item.rejected_at is None
            load_units = item.load_units_snapshot
            item_load = item.quantity * load_units if fulfillable else 0
            item_summaries.append(
                {
                    "menu_item_id": item.menu_item_id,
                    "name": item.menu_item_name,
                    "quantity": item.quantity,
                    "load_units": load_units,
                    "total_load": item_load,
                    "fulfillable": fulfillable,
                }
            )
            if not fulfillable:
                continue
            order_item_count += item.quantity
            item_count += item.quantity
            total_load += item_load
            aggregate = aggregate_by_item.setdefault(
                item.menu_item_id,
                {
                    "menu_item_id": item.menu_item_id,
                    "name": item.menu_item_name,
                    "quantity": 0,
                    "load_units": load_units,
                    "total_load": 0,
                },
            )
            aggregate["quantity"] = int(aggregate["quantity"]) + item.quantity
            aggregate["total_load"] = int(aggregate["total_load"]) + item_load
        if order_item_count > 0:
            fulfillable_order_count += 1
        order_summaries.append(
            {
                "order_id": order.id,
                "status": order.status.value,
                "payment_status": order.payment_status.value,
                "item_count": order_item_count,
                "items": item_summaries,
            }
        )

    return {
        "order_count": fulfillable_order_count,
        "item_count": item_count,
        "used_capacity": total_load,
        "orders": order_summaries,
        "aggregate_items": sorted(
            aggregate_by_item.values(),
            key=lambda item: (str(item["name"]).casefold(), int(item["menu_item_id"])),
        ),
    }


def _schematic_coordinates() -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    return (
        Decimal("0"),
        Decimal("0"),
        Decimal("0"),
        Decimal("1"),
        Decimal("1"),
        Decimal("1"),
    )


def _route_coordinates(
    batch: DeliveryBatch,
) -> tuple[tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal], bool]:
    restaurant = batch.restaurant
    campus = batch.campus
    if restaurant is None or campus is None:
        return _schematic_coordinates(), True

    coordinates = (
        campus.operation_hub_latitude,
        campus.operation_hub_longitude,
        restaurant.latitude,
        restaurant.longitude,
        campus.latitude,
        campus.longitude,
    )
    if any(value is None for value in coordinates):
        return _schematic_coordinates(), True

    points = (
        (coordinates[0], coordinates[1]),
        (coordinates[2], coordinates[3]),
        (coordinates[4], coordinates[5]),
    )
    if len(set(points)) != 3:
        return _schematic_coordinates(), True
    return coordinates, False


def _route_waypoints(
    coordinates: tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal],
) -> list[dict[str, float]]:
    hub_latitude, hub_longitude, pickup_latitude, pickup_longitude, campus_latitude, campus_longitude = coordinates
    steps_per_leg = 10
    waypoints: list[dict[str, float]] = []
    legs = (
        (hub_latitude, hub_longitude, pickup_latitude, pickup_longitude),
        (pickup_latitude, pickup_longitude, campus_latitude, campus_longitude),
    )
    for leg_index, (start_latitude, start_longitude, end_latitude, end_longitude) in enumerate(legs):
        for step in range(steps_per_leg + 1):
            if leg_index == 1 and step == 0:
                continue
            ratio = step / steps_per_leg
            waypoints.append(
                {
                    "latitude": float(start_latitude)
                    + (float(end_latitude) - float(start_latitude)) * ratio,
                    "longitude": float(start_longitude)
                    + (float(end_longitude) - float(start_longitude)) * ratio,
                }
            )
    return waypoints


def _fleet_recommendations(
    db: Session,
    *,
    campus_id: int,
    used_capacity: int,
) -> tuple[list[dict[str, object]], str | None]:
    configs = {
        config.vehicle_type: config
        for config in db.scalars(
            select(FleetClassConfig).where(
                FleetClassConfig.vehicle_type.in_(SUPPORTED_VEHICLE_TYPES)
            )
        )
    }
    vehicles = list(
        db.scalars(
            select(FleetVehicle)
            .where(
                FleetVehicle.campus_id == campus_id,
                FleetVehicle.vehicle_type.in_(SUPPORTED_VEHICLE_TYPES),
                FleetVehicle.is_active.is_(True),
                FleetVehicle.is_operational.is_(True),
            )
            .order_by(FleetVehicle.max_item_capacity, FleetVehicle.id)
        )
    )
    configured_fit: list[FleetVehicle] = []
    available_fit: list[FleetVehicle] = []
    for vehicle in vehicles:
        config = configs.get(vehicle.vehicle_type)
        if (
            config is None
            or vehicle.min_item_capacity < config.minimum_vehicle_capacity
            or vehicle.max_item_capacity > config.maximum_vehicle_capacity
            or not vehicle.min_item_capacity <= used_capacity <= vehicle.max_item_capacity
        ):
            continue
        configured_fit.append(vehicle)
        if vehicle.is_available:
            available_fit.append(vehicle)

    available_fit.sort(
        key=lambda vehicle: (
            vehicle.max_item_capacity,
            vehicle.min_item_capacity,
            SUPPORTED_VEHICLE_TYPES.index(vehicle.vehicle_type),
            vehicle.id,
        )
    )
    result = [
        {
            "id": vehicle.id,
            "code": vehicle.code,
            "name": vehicle.name,
            "vehicle_type": vehicle.vehicle_type.value,
            "min_item_capacity": vehicle.min_item_capacity,
            "max_item_capacity": vehicle.max_item_capacity,
            "used_capacity": used_capacity,
            "remaining_capacity": vehicle.max_item_capacity - used_capacity,
        }
        for vehicle in available_fit
    ]
    if used_capacity <= 0:
        return [], "No fulfillable paid items remain in this batch"
    if result:
        return result, None
    if configured_fit:
        return [], "No compatible vehicle is currently available"
    return [], "No configured vehicle can carry this batch's required load"


def get_fleet_manifest(db: Session, batch_id: int) -> dict[str, object]:
    batch = db.get(DeliveryBatch, batch_id)
    if batch is None:
        raise DomainError("Batch not found", status_code=404)
    if batch.status != BatchStatus.READY:
        raise DomainError("Fleet recommendation requires a ready batch", status_code=409)

    manifest = _batch_manifest(db, batch)
    options, reason = _fleet_recommendations(
        db,
        campus_id=batch.campus_id,
        used_capacity=int(manifest["used_capacity"]),
    )
    coordinates, route_is_schematic = _route_coordinates(batch)
    return {
        "batch_id": batch.id,
        "status": batch.status.value,
        "capacity_unit": "load unit",
        "order_count": manifest["order_count"],
        "item_count": manifest["item_count"],
        "used_capacity": manifest["used_capacity"],
        "aggregate_items": manifest["aggregate_items"],
        "orders": manifest["orders"],
        "available_vehicles": options,
        "recommended_vehicle_id": options[0]["id"] if options else None,
        "recommendation_reason": reason,
        "route_is_schematic": route_is_schematic,
        "hub_latitude": coordinates[0],
        "hub_longitude": coordinates[1],
        "pickup_latitude": coordinates[2],
        "pickup_longitude": coordinates[3],
        "destination_latitude": coordinates[4],
        "destination_longitude": coordinates[5],
        "route_waypoints": _route_waypoints(coordinates),
    }


def assign_fleet_vehicle(
    db: Session,
    *,
    batch_id: int,
    vehicle_id: int,
) -> DeliveryTracking:
    try:
        batch = db.scalar(
            select(DeliveryBatch)
            .where(DeliveryBatch.id == batch_id)
            .with_for_update()
        )
        if batch is None:
            raise DomainError("Batch not found", status_code=404)

        tracking = db.scalar(
            select(DeliveryTracking)
            .where(DeliveryTracking.batch_id == batch_id)
            .with_for_update()
        )
        if (
            batch.status == BatchStatus.ASSIGNED
            and tracking is not None
            and tracking.allocation_status == FleetAllocationStatus.ALLOCATED
        ):
            if tracking.vehicle_id == vehicle_id:
                return tracking
            raise DomainError("This batch already has a different fleet assignment", status_code=409)
        if batch.status != BatchStatus.READY:
            raise DomainError("Fleet assignment requires a ready batch", status_code=409)

        manifest = _batch_manifest(db, batch, for_update=True)
        used_capacity = int(manifest["used_capacity"])
        if used_capacity <= 0:
            raise DomainError("No fulfillable paid items remain in this batch", status_code=409)

        vehicle_hint = db.get(FleetVehicle, vehicle_id)
        if vehicle_hint is None or vehicle_hint.vehicle_type not in SUPPORTED_VEHICLE_TYPES:
            raise DomainError("Vehicle is not part of a supported fleet class", status_code=409)
        config = db.scalar(
            select(FleetClassConfig)
            .where(FleetClassConfig.vehicle_type == vehicle_hint.vehicle_type)
            .with_for_update()
        )
        if config is None:
            raise DomainError("Fleet class is not configured", status_code=409)

        vehicle = db.scalar(
            select(FleetVehicle)
            .where(
                FleetVehicle.id == vehicle_id,
                FleetVehicle.campus_id == batch.campus_id,
                FleetVehicle.vehicle_type == vehicle_hint.vehicle_type,
                FleetVehicle.is_active.is_(True),
                FleetVehicle.is_operational.is_(True),
                FleetVehicle.is_available.is_(True),
                FleetVehicle.min_item_capacity >= config.minimum_vehicle_capacity,
                FleetVehicle.max_item_capacity <= config.maximum_vehicle_capacity,
                FleetVehicle.min_item_capacity <= used_capacity,
                FleetVehicle.max_item_capacity >= used_capacity,
            )
            .with_for_update()
        )
        if vehicle is None:
            raise DomainError(
                "The selected vehicle is unavailable or no longer fits this batch",
                status_code=409,
            )

        partner = db.scalar(
            select(DeliveryPartner)
            .where(
                DeliveryPartner.campus_id == batch.campus_id,
                DeliveryPartner.vehicle_id == vehicle.id,
                DeliveryPartner.is_active.is_(True),
                DeliveryPartner.is_approved.is_(True),
                DeliveryPartner.is_available.is_(True),
            )
            .order_by(DeliveryPartner.id)
            .with_for_update()
        )
        coordinates, route_is_schematic = _route_coordinates(batch)
        waypoints = _route_waypoints(coordinates)
        if tracking is None:
            tracking = DeliveryTracking(batch_id=batch.id)
            db.add(tracking)

        tracking.vehicle_id = vehicle.id
        tracking.partner_id = partner.id if partner is not None else None
        tracking.status = DeliveryTrackingStatus.PARTNER_ASSIGNED
        tracking.allocation_status = FleetAllocationStatus.ALLOCATED
        tracking.allocation_reason = None
        tracking.item_count = int(manifest["item_count"])
        tracking.order_count = int(manifest["order_count"])
        tracking.order_items = manifest["orders"]
        tracking.used_capacity = used_capacity
        tracking.remaining_capacity = vehicle.max_item_capacity - used_capacity
        (
            tracking.hub_latitude,
            tracking.hub_longitude,
            tracking.pickup_latitude,
            tracking.pickup_longitude,
            tracking.destination_latitude,
            tracking.destination_longitude,
        ) = coordinates
        tracking.route_waypoints = waypoints
        tracking.route_progress = 0
        tracking.route_is_schematic = route_is_schematic
        tracking.route_milestone = FleetRouteMilestone.AT_HUB
        tracking.current_latitude = coordinates[0]
        tracking.current_longitude = coordinates[1]
        tracking.last_location_update_at = datetime.now(UTC)

        assignment = db.scalar(
            select(DeliveryAssignment)
            .where(DeliveryAssignment.batch_id == batch.id)
            .with_for_update()
        )
        if assignment is None:
            assignment = DeliveryAssignment(batch_id=batch.id)
            db.add(assignment)
        if assignment.status == AssignmentStatus.COMPLETED:
            raise DomainError("Cannot reassign a completed delivery", status_code=409)
        assignment.partner_id = partner.id if partner is not None else None
        assignment.vehicle_id = vehicle.id
        assignment.partner_name = None
        assignment.partner_phone = None
        assignment.item_count = tracking.item_count
        assignment.status = AssignmentStatus.ASSIGNED
        assignment.assigned_at = assignment.assigned_at or datetime.now(UTC)

        vehicle.is_available = False
        if partner is not None:
            partner.is_available = False
        vehicle.latitude = coordinates[0]
        vehicle.longitude = coordinates[1]
        batch.status = BatchStatus.ASSIGNED

        db.commit()
        db.refresh(tracking)
        return tracking
    except Exception:
        db.rollback()
        raise


def get_tracking(db: Session, batch_id: int) -> DeliveryTracking:
    tracking = db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch_id)
    )
    if tracking is None:
        raise DomainError("Fleet allocation has not been initialized", status_code=404)
    return tracking


def list_fleet_vehicles(db: Session, campus_id: int | None = None) -> list[FleetVehicle]:
    query = select(FleetVehicle).order_by(
        FleetVehicle.campus_id,
        FleetVehicle.vehicle_type,
        FleetVehicle.max_item_capacity,
    )
    if campus_id is not None:
        query = query.where(FleetVehicle.campus_id == campus_id)
    return list(db.scalars(query))


def advance_tracking(db: Session, batch_id: int) -> DeliveryTracking:
    try:
        tracking = db.scalar(
            select(DeliveryTracking)
            .where(DeliveryTracking.batch_id == batch_id)
            .with_for_update()
        )
        if tracking is None:
            raise DomainError("Fleet tracking has not been initialized", status_code=404)
        if tracking.status not in (
            DeliveryTrackingStatus.PARTNER_ASSIGNED,
            DeliveryTrackingStatus.IN_TRANSIT,
        ):
            return tracking

        waypoints = tracking.route_waypoints or []
        if len(waypoints) < 3 or len(waypoints) % 2 == 0:
            raise DomainError("Fleet route is incomplete", status_code=409)
        midpoint = (len(waypoints) - 1) // 2
        current_step = int(round(tracking.route_progress * (len(waypoints) - 1) / 100))
        limit = midpoint if tracking.status == DeliveryTrackingStatus.PARTNER_ASSIGNED else len(waypoints) - 1
        next_step = min(current_step + 1, limit)

        tracking.route_progress = int(round(next_step * 100 / (len(waypoints) - 1)))
        waypoint = waypoints[next_step]
        tracking.current_latitude = Decimal(str(waypoint["latitude"]))
        tracking.current_longitude = Decimal(str(waypoint["longitude"]))
        tracking.last_location_update_at = datetime.now(UTC)
        if next_step < midpoint:
            tracking.route_milestone = FleetRouteMilestone.HUB_TO_RESTAURANT
        elif next_step == midpoint:
            tracking.route_milestone = FleetRouteMilestone.AT_RESTAURANT
            if tracking.status == DeliveryTrackingStatus.PARTNER_ASSIGNED:
                tracking.status = DeliveryTrackingStatus.AWAITING_PICKUP
        else:
            tracking.route_milestone = FleetRouteMilestone.RESTAURANT_TO_CAMPUS

        if next_step == len(waypoints) - 1:
            tracking.route_progress = 100
            tracking.status = DeliveryTrackingStatus.ARRIVED
            tracking.route_milestone = FleetRouteMilestone.AT_CAMPUS
            tracking.current_latitude = tracking.destination_latitude
            tracking.current_longitude = tracking.destination_longitude
            vehicle = (
                db.scalar(
                    select(FleetVehicle)
                    .where(FleetVehicle.id == tracking.vehicle_id)
                    .with_for_update()
                )
                if tracking.vehicle_id is not None
                else None
            )
            partner = (
                db.scalar(
                    select(DeliveryPartner)
                    .where(DeliveryPartner.id == tracking.partner_id)
                    .with_for_update()
                )
                if tracking.partner_id is not None
                else None
            )
            if vehicle is not None:
                vehicle.is_available = True
                vehicle.latitude = tracking.destination_latitude
                vehicle.longitude = tracking.destination_longitude
            if partner is not None:
                partner.is_available = True

        db.commit()
        db.refresh(tracking)
        return tracking
    except Exception:
        db.rollback()
        raise


async def run_fleet_tracking_scheduler(
    session_factory,
    *,
    interval_seconds: float = 5.0,
) -> None:
    while True:
        try:
            with session_factory() as db:
                tracking_rows = db.scalars(
                    select(DeliveryTracking).where(
                        DeliveryTracking.status.in_(
                            (
                                DeliveryTrackingStatus.PARTNER_ASSIGNED,
                                DeliveryTrackingStatus.IN_TRANSIT,
                            )
                        )
                    )
                ).all()
                for tracking in tracking_rows:
                    before = (
                        tracking.status,
                        tracking.route_progress,
                        tracking.route_milestone,
                    )
                    updated = advance_tracking(db, tracking.batch_id)
                    after = (
                        updated.status,
                        updated.route_progress,
                        updated.route_milestone,
                    )
                    if before == after:
                        continue
                    batch = db.get(DeliveryBatch, updated.batch_id)
                    if batch is not None:
                        await publish_operations_event(
                            batch,
                            EventType.FLEET_PROGRESS,
                            {
                                "batch_id": batch.id,
                                "route_milestone": updated.route_milestone.value,
                                "route_progress": updated.route_progress,
                                "tracking_status": updated.status.value,
                            },
                        )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Fleet tracking scheduler iteration failed")
        await asyncio.sleep(interval_seconds)
