import asyncio
import logging
from datetime import UTC, datetime
from decimal import Decimal
from math import ceil

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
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
from app.models.order import Order, OrderItem
from app.models.restaurant import MenuItem

logger = logging.getLogger(__name__)


def _count_fulfillable_items(db: Session, batch: DeliveryBatch) -> int:
    rows = db.execute(
        select(OrderItem.quantity)
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            Order.batch_id == batch.id,
            Order.status != OrderStatus.CANCELLED,
            Order.payment_status == PaymentStatus.PAID,
            OrderItem.rejected_at.is_(None),
        )
    ).all()
    return sum(int(row[0]) for row in rows)


def _batch_breakdown(
    db: Session,
    batch: DeliveryBatch,
) -> tuple[int, int, int, list[dict[str, object]]]:
    orders = list(
        db.scalars(
            select(Order)
            .where(
                Order.batch_id == batch.id,
                Order.status != OrderStatus.CANCELLED,
                Order.payment_status == PaymentStatus.PAID,
            )
            .order_by(Order.id)
        )
    )
    order_summaries: list[dict[str, object]] = []
    total_item_count = 0
    total_load = 0
    for order in orders:
        items = list(
            db.execute(
                select(OrderItem, MenuItem.load_units)
                .where(
                    OrderItem.order_id == order.id,
                    OrderItem.rejected_at.is_(None),
                )
                .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
                .order_by(OrderItem.id)
            ).all()
        )
        item_summaries = [
            {
                "menu_item_id": item.menu_item_id,
                "name": item.menu_item_name,
                "quantity": item.quantity,
                "load_units": load_units,
                "total_load": item.quantity * load_units,
            }
            for item, load_units in items
        ]
        order_item_count = sum(item.quantity for item, _load_units in items)
        total_item_count += order_item_count
        order_load = sum(item.quantity * load_units for item, load_units in items)
        total_load += order_load
        order_summaries.append(
            {
                "order_id": order.id,
                "item_count": order_item_count,
                "items": item_summaries,
            }
        )
    return len(orders), total_item_count, total_load, order_summaries


def _route_waypoints(
    hub_latitude: Decimal,
    hub_longitude: Decimal,
    pickup_latitude: Decimal,
    pickup_longitude: Decimal,
    destination_latitude: Decimal,
    destination_longitude: Decimal,
) -> list[dict[str, float]]:
    steps_per_leg = 10
    waypoints: list[dict[str, float]] = []
    legs = (
        (hub_latitude, hub_longitude, pickup_latitude, pickup_longitude),
        (pickup_latitude, pickup_longitude, destination_latitude, destination_longitude),
    )
    for leg_index, (start_latitude, start_longitude, end_latitude, end_longitude) in enumerate(legs):
        for step in range(steps_per_leg + 1):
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


def _valid_coordinates(
    batch: DeliveryBatch,
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    restaurant = batch.restaurant
    campus = batch.campus
    if (
        restaurant is None
        or campus is None
        or restaurant.latitude is None
        or restaurant.longitude is None
        or campus.latitude is None
        or campus.longitude is None
    ):
        raise DomainError(
            "Fleet route coordinates are not configured",
            status_code=409,
        )
    return (
        campus.operation_hub_latitude or campus.latitude,
        campus.operation_hub_longitude or campus.longitude,
        restaurant.latitude,
        restaurant.longitude,
        campus.latitude,
        campus.longitude,
    )


def allocation_failure(
    db: Session,
    batch: DeliveryBatch,
    *,
    reason: str,
    item_count: int = 0,
) -> DeliveryTracking:
    tracking = db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id).with_for_update()
    )
    if tracking is None:
        tracking = DeliveryTracking(
            batch_id=batch.id,
            item_count=item_count,
            status=DeliveryTrackingStatus.ALLOCATION_FAILED,
            allocation_status=FleetAllocationStatus.FAILED,
            allocation_reason=reason,
        )
        db.add(tracking)
    else:
        if tracking.allocation_status == FleetAllocationStatus.ALLOCATED:
            raise DomainError(
                "This batch already has an active fleet allocation",
                status_code=409,
            )
        tracking.item_count = item_count
        tracking.used_capacity = total_load
        tracking.remaining_capacity = selected_vehicle.max_item_capacity - total_load
        tracking.status = DeliveryTrackingStatus.ALLOCATION_FAILED
        tracking.allocation_status = FleetAllocationStatus.FAILED
        tracking.allocation_reason = reason
        tracking.vehicle_id = None
        tracking.partner_id = None
        tracking.route_progress = 0
    db.commit()
    db.refresh(tracking)
    return tracking


def allocate_ready_batch(db: Session, batch_id: int) -> DeliveryTracking:
    batch = db.scalar(
        select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise DomainError("Batch not found", status_code=404)

    try:
        existing_tracking = db.scalar(
            select(DeliveryTracking).where(
                DeliveryTracking.batch_id == batch.id
            ).with_for_update()
        )
        if (
            existing_tracking is not None
            and existing_tracking.allocation_status == FleetAllocationStatus.ALLOCATED
        ):
            db.commit()
            return existing_tracking

        if batch.status != BatchStatus.READY:
            raise DomainError(
                "Fleet allocation requires a ready batch",
                status_code=409,
            )

        order_count, item_count, total_load, order_items = _batch_breakdown(db, batch)
        if item_count <= 0:
            return allocation_failure(
                db,
                batch,
                reason="No fulfillable active items remain in this batch",
                item_count=0,
            )

        try:
            (
                hub_latitude,
                hub_longitude,
                pickup_latitude,
                pickup_longitude,
                destination_latitude,
                destination_longitude,
            ) = _valid_coordinates(batch)
        except DomainError as error:
            return allocation_failure(
                db,
                batch,
                reason=error.detail,
                item_count=item_count,
            )

        vehicles = list(
            db.scalars(
                select(FleetVehicle)
                .where(
                    FleetVehicle.campus_id == batch.campus_id,
                    FleetVehicle.is_active.is_(True),
                    FleetVehicle.is_operational.is_(True),
                    FleetVehicle.is_available.is_(True),
                    FleetVehicle.min_item_capacity <= total_load,
                    FleetVehicle.max_item_capacity >= total_load,
                )
                .order_by(
                    FleetVehicle.max_item_capacity,
                    FleetVehicle.min_item_capacity,
                    FleetVehicle.id,
                )
                .with_for_update()
            )
        )
        if not vehicles:
            return allocation_failure(
                db,
                batch,
                reason="No available vehicle can carry the required item count",
                item_count=item_count,
            )

        selected_vehicle: FleetVehicle | None = None
        selected_partner: DeliveryPartner | None = None
        for vehicle in vehicles:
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
            if partner is not None:
                selected_vehicle = vehicle
                selected_partner = partner
                break
        if selected_vehicle is None or selected_partner is None:
            return allocation_failure(
                db,
                batch,
                reason="No eligible available delivery partner is associated with a suitable vehicle",
                item_count=item_count,
            )

        waypoints = _route_waypoints(
            hub_latitude,
            hub_longitude,
            pickup_latitude,
            pickup_longitude,
            destination_latitude,
            destination_longitude,
        )
        tracking = existing_tracking
        if tracking is None:
            tracking = DeliveryTracking(
                batch_id=batch.id,
                vehicle_id=selected_vehicle.id,
                partner_id=selected_partner.id,
                status=DeliveryTrackingStatus.PARTNER_ASSIGNED,
                allocation_status=FleetAllocationStatus.PENDING,
                allocation_reason=None,
                item_count=item_count,
                used_capacity=total_load,
                remaining_capacity=selected_vehicle.max_item_capacity - total_load,
                order_count=order_count,
                order_items=order_items,
                hub_latitude=hub_latitude,
                hub_longitude=hub_longitude,
                pickup_latitude=pickup_latitude,
                pickup_longitude=pickup_longitude,
                destination_latitude=destination_latitude,
                destination_longitude=destination_longitude,
                current_latitude=hub_latitude,
                current_longitude=hub_longitude,
                route_waypoints=waypoints,
                route_progress=0,
                route_milestone=FleetRouteMilestone.AT_HUB,
                last_location_update_at=datetime.now(UTC),
            )
            db.add(tracking)
        else:
            tracking.vehicle_id = selected_vehicle.id
            tracking.partner_id = selected_partner.id
            tracking.status = DeliveryTrackingStatus.PARTNER_ASSIGNED
            tracking.allocation_status = FleetAllocationStatus.PENDING
            tracking.allocation_reason = None
            tracking.item_count = item_count
            tracking.order_count = order_count
            tracking.order_items = order_items
            tracking.hub_latitude = hub_latitude
            tracking.hub_longitude = hub_longitude
            tracking.pickup_latitude = pickup_latitude
            tracking.pickup_longitude = pickup_longitude
            tracking.destination_latitude = destination_latitude
            tracking.destination_longitude = destination_longitude
            tracking.current_latitude = hub_latitude
            tracking.current_longitude = hub_longitude
            tracking.route_waypoints = waypoints
            tracking.route_progress = 0
            tracking.last_location_update_at = datetime.now(UTC)

        selected_vehicle.latitude = pickup_latitude
        selected_vehicle.longitude = pickup_longitude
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


def assign_proposed_fleet(db: Session, batch_id: int) -> DeliveryTracking:
    try:
        batch = db.scalar(
            select(DeliveryBatch).where(DeliveryBatch.id == batch_id).with_for_update()
        )
        if batch is None:
            raise DomainError("Batch not found", status_code=404)
        if batch.status != BatchStatus.READY:
            raise DomainError(
                "Fleet assignment requires a ready batch",
                status_code=409,
            )

        tracking = db.scalar(
            select(DeliveryTracking)
            .where(DeliveryTracking.batch_id == batch_id)
            .with_for_update()
        )
        if tracking is None:
            raise DomainError("Fleet allocation has not been prepared", status_code=409)
        if tracking.allocation_status == FleetAllocationStatus.ALLOCATED:
            return tracking
        if tracking.allocation_status != FleetAllocationStatus.PENDING:
            raise DomainError("Fleet allocation cannot be assigned", status_code=409)
        if tracking.vehicle_id is None or tracking.partner_id is None:
            raise DomainError("Fleet allocation is incomplete", status_code=409)

        order_count, item_count, current_load, order_items = _batch_breakdown(db, batch)
        if tracking.item_count != item_count or tracking.used_capacity != current_load:
            raise DomainError(
                "The batch manifest changed; recalculate fleet allocation",
                status_code=409,
            )
        tracking.order_count = order_count
        tracking.order_items = order_items

        vehicle = db.scalar(
            select(FleetVehicle)
            .where(
                FleetVehicle.id == tracking.vehicle_id,
                FleetVehicle.campus_id == batch.campus_id,
                FleetVehicle.is_active.is_(True),
                FleetVehicle.is_operational.is_(True),
                FleetVehicle.is_available.is_(True),
                FleetVehicle.min_item_capacity <= tracking.used_capacity,
                FleetVehicle.max_item_capacity >= tracking.used_capacity,
            )
            .with_for_update()
        )
        if vehicle is None:
            raise DomainError("The proposed vehicle is no longer available", status_code=409)
        partner = db.scalar(
            select(DeliveryPartner)
            .where(
                DeliveryPartner.id == tracking.partner_id,
                DeliveryPartner.campus_id == batch.campus_id,
                DeliveryPartner.vehicle_id == vehicle.id,
                DeliveryPartner.is_active.is_(True),
                DeliveryPartner.is_approved.is_(True),
                DeliveryPartner.is_available.is_(True),
            )
            .with_for_update()
        )
        if partner is None:
            raise DomainError("The proposed delivery partner is no longer available", status_code=409)

        assignment = db.scalar(
            select(DeliveryAssignment)
            .where(DeliveryAssignment.batch_id == batch.id)
            .with_for_update()
        )
        if assignment is None:
            assignment = DeliveryAssignment(
                batch_id=batch.id,
                partner_id=partner.id,
                vehicle_id=vehicle.id,
                partner_name=partner.name,
                partner_phone=partner.phone,
                item_count=tracking.item_count,
                status=AssignmentStatus.ASSIGNED,
                assigned_at=datetime.now(UTC),
            )
            db.add(assignment)
        elif assignment.status == AssignmentStatus.COMPLETED:
            raise DomainError("Cannot reassign a completed delivery", status_code=409)
        else:
            assignment.partner_id = partner.id
            assignment.vehicle_id = vehicle.id
            assignment.partner_name = partner.name
            assignment.partner_phone = partner.phone
            assignment.item_count = tracking.item_count
            assignment.status = AssignmentStatus.ASSIGNED
            assignment.assigned_at = assignment.assigned_at or datetime.now(UTC)

        vehicle.is_available = False
        partner.is_available = False
        if tracking.hub_latitude is not None and tracking.hub_longitude is not None:
            vehicle.latitude = tracking.hub_latitude
            vehicle.longitude = tracking.hub_longitude
        tracking.allocation_status = FleetAllocationStatus.ALLOCATED
        tracking.status = DeliveryTrackingStatus.PARTNER_ASSIGNED
        tracking.remaining_capacity = vehicle.max_item_capacity - tracking.used_capacity
        tracking.last_location_update_at = datetime.now(UTC)
        batch.status = BatchStatus.ASSIGNED

        db.commit()
        db.refresh(tracking)
        return tracking
    except Exception:
        db.rollback()
        raise


def list_fleet_vehicles(db: Session, campus_id: int | None = None) -> list[FleetVehicle]:
    query = select(FleetVehicle).order_by(FleetVehicle.campus_id, FleetVehicle.max_item_capacity)
    if campus_id is not None:
        query = query.where(FleetVehicle.campus_id == campus_id)
    return list(db.scalars(query))


def advance_tracking(db: Session, batch_id: int) -> DeliveryTracking:
    tracking = db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch_id).with_for_update()
    )
    if tracking is None:
        raise DomainError("Fleet tracking has not been initialized", status_code=404)
    if tracking.status not in (
        DeliveryTrackingStatus.IN_TRANSIT,
        DeliveryTrackingStatus.PARTNER_ASSIGNED,
    ):
        db.rollback()
        return tracking

    if tracking.status == DeliveryTrackingStatus.PARTNER_ASSIGNED:
        tracking.status = DeliveryTrackingStatus.AWAITING_PICKUP
        db.commit()
        db.refresh(tracking)
        return tracking

    waypoints = tracking.route_waypoints or []
    if len(waypoints) < 2:
        db.rollback()
        return tracking

    step_count = len(waypoints) - 1
    next_step = min(ceil(tracking.route_progress * step_count / 100) + 1, step_count)
    tracking.route_progress = int(round(next_step * 100 / step_count))
    if tracking.route_progress < 50:
        tracking.route_milestone = FleetRouteMilestone.HUB_TO_RESTAURANT
    elif tracking.route_progress == 50:
        tracking.route_milestone = FleetRouteMilestone.AT_RESTAURANT
    elif tracking.route_progress < 100:
        tracking.route_milestone = FleetRouteMilestone.RESTAURANT_TO_CAMPUS
    waypoint = waypoints[next_step]
    tracking.current_latitude = Decimal(str(waypoint["latitude"]))
    tracking.current_longitude = Decimal(str(waypoint["longitude"]))
    tracking.last_location_update_at = datetime.now(UTC)

    if next_step >= step_count:
        tracking.route_progress = 100
        tracking.status = DeliveryTrackingStatus.ARRIVED
        tracking.route_milestone = FleetRouteMilestone.AT_CAMPUS
        tracking.current_latitude = tracking.destination_latitude
        tracking.current_longitude = tracking.destination_longitude
        if tracking.vehicle_id is not None:
            vehicle = db.get(FleetVehicle, tracking.vehicle_id)
            if vehicle is not None:
                vehicle.is_available = True
                vehicle.latitude = tracking.destination_latitude
                vehicle.longitude = tracking.destination_longitude
        if tracking.partner_id is not None:
            partner = db.get(DeliveryPartner, tracking.partner_id)
            if partner is not None:
                partner.is_available = True

    db.commit()
    db.refresh(tracking)
    return tracking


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
                        DeliveryTracking.status == DeliveryTrackingStatus.IN_TRANSIT
                    )
                ).all()
                for tracking in tracking_rows:
                    advance_tracking(db, tracking.batch_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Fleet tracking scheduler iteration failed")
        await asyncio.sleep(interval_seconds)
