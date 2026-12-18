from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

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
    menu_item_id: int
    name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class BatchOrderRead(BaseModel):
    id: int
    status: OrderStatus
    payment_status: PaymentStatus
    items_subtotal: Decimal
    delivery_fee: Decimal
    platform_fee: Decimal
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


class PreparationUpdateRequest(BaseModel):
    status: BatchStatus
