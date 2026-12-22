from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import BatchStatus, OrderStatus, PaymentStatus, SlotStatus
from app.schemas.common import ORMModel, TimestampedRead


class RestaurantRead(ORMModel):
    id: int
    campus_id: int
    name: str
    cuisine_type: str
    base_delivery_fee: Decimal
    is_active: bool
    campus_name: str
    pickup_point_name: str
    description: str
    available_menu_item_count: int


class MenuItemRead(ORMModel):
    id: int
    restaurant_id: int
    name: str
    description: str | None
    price: Decimal
    is_available: bool
    load_units: int


class RestaurantSummaryRead(BaseModel):
    id: int
    name: str
    cuisine_type: str
    campus_id: int
    base_delivery_fee: Decimal
    is_active: bool


class RestaurantOverviewRead(BaseModel):
    restaurant: RestaurantSummaryRead
    status_counts: dict[str, int]
    pending_decisions: int


class BatchQueueItem(TimestampedRead):
    slot_id: int
    campus_id: int
    restaurant_id: int
    status: BatchStatus
    total_delivery_charge: Decimal | None
    finalized_at: datetime | None
    order_count: int
    item_count: int


class BatchQueuePage(BaseModel):
    items: list[BatchQueueItem]
    total: int
    page: int
    page_size: int


class BatchSlotContextRead(BaseModel):
    id: int
    status: SlotStatus
    starts_at: datetime
    expires_at: datetime
    duration_minutes: int


class BatchOrderItemRead(BaseModel):
    id: int
    menu_item_id: int
    name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    special_instructions: str | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    refund_status: str | None = None


class BatchOrderRead(BaseModel):
    id: int
    status: OrderStatus
    payment_status: PaymentStatus
    items_subtotal: Decimal
    direct_item_tax_total: Decimal | None
    shared_item_charge_amount: Decimal | None
    delivery_fee: Decimal | None
    platform_fee: Decimal | None
    total_amount: Decimal
    created_at: datetime
    items: list[BatchOrderItemRead]


class PreparationItemRead(BaseModel):
    menu_item_id: int
    name: str
    quantity: int


class BatchDetailRead(TimestampedRead):
    slot_id: int
    campus_id: int
    restaurant_id: int
    status: BatchStatus
    total_delivery_charge: Decimal | None
    finalized_at: datetime | None
    slot: BatchSlotContextRead
    orders: list[BatchOrderRead]
    preparation_items: list[PreparationItemRead]
    vehicle_type: str | None = None
    vehicle_name: str | None = None
    vehicle_capacity: str | None = None
    allocation_status: str | None = None
    tracking_status: str | None = None
    item_count: int | None = None
    order_count: int | None = None
    used_capacity: int | None = None
    remaining_capacity: int | None = None
    route_progress: int | None = None
    route_milestone: str | None = None
    route_is_schematic: bool | None = None


class PreparationUpdateRequest(BaseModel):
    status: BatchStatus


class RejectItemsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_ids: list[int] = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("item_ids")
    @classmethod
    def item_ids_are_positive(cls, value: list[int]) -> list[int]:
        if any(item_id <= 0 for item_id in value):
            raise ValueError("Item IDs must be positive integers")
        return value

    @field_validator("reason")
    @classmethod
    def reason_has_content(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Rejection reason must not be blank")
        return stripped
