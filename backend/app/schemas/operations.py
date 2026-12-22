from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import AssignmentStatus, BatchStatus, OrderStatus, PaymentStatus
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
    load_units: int = 1
    total_load: int = 0
    fulfillable: bool = True


class BatchFleetOrderRead(BaseModel):
    order_id: int
    status: OrderStatus = OrderStatus.CONFIRMED
    payment_status: PaymentStatus = PaymentStatus.PAID
    item_count: int
    items: list[BatchFleetItemRead]


class FleetAggregateItemRead(BaseModel):
    menu_item_id: int
    name: str
    quantity: int
    load_units: int
    total_load: int


class FleetVehicleOptionRead(BaseModel):
    id: int
    code: str
    name: str
    vehicle_type: VehicleType
    min_item_capacity: int
    max_item_capacity: int
    used_capacity: int
    remaining_capacity: int


class FleetManifestRead(BaseModel):
    batch_id: int
    status: BatchStatus
    capacity_unit: str
    order_count: int
    item_count: int
    used_capacity: int
    aggregate_items: list[FleetAggregateItemRead]
    orders: list[BatchFleetOrderRead]
    available_vehicles: list[FleetVehicleOptionRead]
    recommended_vehicle_id: int | None
    recommendation_reason: str | None
    route_is_schematic: bool
    hub_latitude: Decimal
    hub_longitude: Decimal
    pickup_latitude: Decimal
    pickup_longitude: Decimal
    destination_latitude: Decimal
    destination_longitude: Decimal
    route_waypoints: list[dict[str, float]]


class FleetAssignmentRequest(BaseModel):
    vehicle_id: int = Field(gt=0)


class FleetVehicleCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=160)
    vehicle_type: VehicleType
    campus_id: int = Field(gt=0)
    min_item_capacity: int = Field(ge=1)
    max_item_capacity: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_capacity_range(self):
        if self.max_item_capacity < self.min_item_capacity:
            raise ValueError("max_item_capacity must be >= min_item_capacity")
        return self


class FleetCampusRead(BaseModel):
    id: int
    name: str


class FleetMenuItemRead(BaseModel):
    id: int
    name: str
    restaurant_name: str
    load_units: int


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
    route_is_schematic: bool = True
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


class FleetClassConfigRead(TimestampedRead):
    vehicle_type: VehicleType
    maximum_fleet_count: int
    minimum_vehicle_capacity: int
    maximum_vehicle_capacity: int
    active_vehicle_count: int
    available_vehicle_count: int


class FleetClassConfigUpdate(BaseModel):
    maximum_fleet_count: int = Field(ge=0)
    minimum_vehicle_capacity: int = Field(ge=1)
    maximum_vehicle_capacity: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_range(self):
        if self.maximum_vehicle_capacity < self.minimum_vehicle_capacity:
            raise ValueError("maximum_vehicle_capacity must be >= minimum_vehicle_capacity")
        return self


class FleetClassConfigCreate(FleetClassConfigUpdate):
    vehicle_type: VehicleType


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
    route_is_schematic: bool
    last_location_update_at: datetime | None
