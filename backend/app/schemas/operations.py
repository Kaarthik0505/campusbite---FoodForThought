from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import AssignmentStatus, BatchStatus
from app.models.enums import (
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    VehicleType,
)
from app.schemas.common import TimestampedRead


class OperationsOverviewRead(BaseModel):
    campus_count: int
    batch_count: int
    batch_status_counts: dict[str, int]
    assignment_count: int
    assignment_status_counts: dict[str, int]
    order_count: int
    order_status_counts: dict[str, int]


class BatchFleetItemRead(BaseModel):
    menu_item_id: int
    name: str
    quantity: int


class BatchFleetOrderRead(BaseModel):
    order_id: int
    item_count: int
    items: list[BatchFleetItemRead]


class OperationsBatchRead(TimestampedRead):
    id: int
    slot_id: int
    campus_id: int
    restaurant_id: int
    status: BatchStatus
    total_delivery_charge: Decimal | None
    finalized_at: datetime | None


class OperationsBatchDetailRead(TimestampedRead):
    id: int
    slot_id: int
    campus_id: int
    restaurant_id: int
    status: BatchStatus
    total_delivery_charge: Decimal | None
    finalized_at: datetime | None
    assignment_id: int | None
    assignment_status: AssignmentStatus | None
    partner_name: str | None
    partner_phone: str | None
    vehicle_id: int | None = None
    vehicle_name: str | None = None
    vehicle_type: VehicleType | None = None
    vehicle_capacity: str | None = None
    item_count: int | None = None
    order_count: int | None = None
    order_items: list[BatchFleetOrderRead] | None = None
    tracking_status: DeliveryTrackingStatus | None = None
    allocation_status: FleetAllocationStatus | None = None
    allocation_reason: str | None = None
    route_progress: int | None = None
    used_capacity: int | None = None
    remaining_capacity: int | None = None
    route_milestone: str | None = None
    current_latitude: Decimal | None = None
    current_longitude: Decimal | None = None
    destination_latitude: Decimal | None = None
    destination_longitude: Decimal | None = None
    hub_latitude: Decimal | None = None
    hub_longitude: Decimal | None = None
    route_waypoints: list[dict[str, float]] | None = None
    last_location_update_at: datetime | None = None
    pickup_point_name: str | None = None


class FleetVehicleRead(TimestampedRead):
    code: str
    name: str
    vehicle_type: VehicleType
    campus_id: int
    min_item_capacity: int
    max_item_capacity: int
    is_active: bool
    is_operational: bool
    is_available: bool
    latitude: Decimal | None
    longitude: Decimal | None


class DeliveryPartnerRead(TimestampedRead):
    name: str
    phone: str
    campus_id: int
    vehicle_id: int | None
    is_active: bool
    is_approved: bool
    is_available: bool


class FleetVehicleUpdate(BaseModel):
    min_item_capacity: int | None = None
    max_item_capacity: int | None = None
    is_active: bool | None = None
    is_operational: bool | None = None
    is_available: bool | None = None


class FleetClassConfigRead(TimestampedRead):
    vehicle_type: VehicleType
    maximum_fleet_count: int
    minimum_vehicle_capacity: int
    maximum_vehicle_capacity: int


class FleetClassConfigUpdate(BaseModel):
    maximum_fleet_count: int = Field(ge=0)
    minimum_vehicle_capacity: int = Field(ge=1)
    maximum_vehicle_capacity: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_range(self):
        if self.maximum_vehicle_capacity < self.minimum_vehicle_capacity:
            raise ValueError("maximum_vehicle_capacity must be >= minimum_vehicle_capacity")
        return self


class MenuItemLoadUpdate(BaseModel):
    load_units: int = Field(ge=1)


class FleetAllocationRead(BaseModel):
    batch_id: int
    item_count: int
    allocation_status: FleetAllocationStatus
    tracking_status: DeliveryTrackingStatus
    allocation_reason: str | None
    vehicle_id: int | None
    partner_id: int | None
    used_capacity: int = 0
    remaining_capacity: int = 0


class DeliveryTrackingRead(TimestampedRead):
    batch_id: int
    vehicle_id: int | None
    partner_id: int | None
    status: DeliveryTrackingStatus
    allocation_status: FleetAllocationStatus
    allocation_reason: str | None
    item_count: int
    order_count: int
    order_items: list[dict[str, object]] | None
    hub_latitude: Decimal | None
    hub_longitude: Decimal | None
    pickup_latitude: Decimal | None
    pickup_longitude: Decimal | None
    destination_latitude: Decimal | None
    destination_longitude: Decimal | None
    current_latitude: Decimal | None
    current_longitude: Decimal | None
    route_waypoints: list[dict[str, float]] | None
    route_progress: int
    used_capacity: int
    remaining_capacity: int
    route_milestone: str
    last_location_update_at: datetime | None
