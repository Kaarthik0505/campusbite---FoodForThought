from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import AssignmentStatus, BatchStatus, OrderStatus, PaymentStatus
from app.schemas.common import TimestampedRead


class OrderItemCreate(BaseModel):
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    special_instructions: str | None = Field(default=None, max_length=500)


class OrderCreateRequest(BaseModel):
    slot_id: int = Field(gt=0)
    items: list[OrderItemCreate] = Field(min_length=1)


class OrderItemRead(TimestampedRead):
    order_id: int
    menu_item_id: int
    menu_item_name: str
    quantity: int
    special_instructions: str | None
    unit_price: Decimal
    line_total: Decimal
    direct_tax_amount: Decimal
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    refund_status: str | None = None


class OrderRead(TimestampedRead):
    batch_id: int | None
    slot_id: int
    user_id: int
    restaurant_id: int
    campus_id: int
    status: OrderStatus
    payment_status: PaymentStatus
    batch_status: BatchStatus | None
    delivery_status: AssignmentStatus | None
    pickup_point_name: str
    items_subtotal: Decimal
    direct_item_tax_total: Decimal
    shared_item_charge_amount: Decimal
    delivery_fee: Decimal
    platform_fee: Decimal
    total_amount: Decimal
    items: list[OrderItemRead]
    fleet_status: str | None = None
    route_milestone: str | None = None
    route_progress: int | None = None
    route_is_schematic: bool | None = None
