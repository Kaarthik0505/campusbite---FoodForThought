from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import OrderStatus, PaymentStatus, SlotStatus
from app.schemas.common import TimestampedRead


class CampusRead(TimestampedRead):
    name: str
    code: str
    pickup_point_name: str
    is_active: bool


class RestaurantRead(TimestampedRead):
    campus_id: int
    name: str
    cuisine_type: str
    base_delivery_fee: Decimal
    is_active: bool


class MenuItemRead(TimestampedRead):
    restaurant_id: int
    name: str
    description: str | None
    price: Decimal
    is_available: bool


class SlotCreateRequest(BaseModel):
    restaurant_id: int = Field(gt=0)
    duration_minutes: int = Field(default=45, ge=30, le=60)
    starts_at: datetime | None = None


class SlotParticipantRead(TimestampedRead):
    slot_id: int
    user_id: int
    joined_at: datetime
    left_at: datetime | None


class OrderItemRead(TimestampedRead):
    menu_item_id: int
    name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderListRead(TimestampedRead):
    slot_id: int
    restaurant_id: int
    campus_id: int
    status: OrderStatus
    payment_status: PaymentStatus
    items_subtotal: Decimal
    delivery_share: Decimal
    total_amount: Decimal


class OrderDetailRead(OrderListRead):
    items: list[OrderItemRead]


class PaymentConfirmResponse(TimestampedRead):
    id: int
    slot_id: int
    restaurant_id: int
    campus_id: int
    status: OrderStatus
    payment_status: PaymentStatus
    items_subtotal: Decimal
    delivery_share: Decimal
    total_amount: Decimal


class PickupCredentialRead(BaseModel):
    order_id: int
    otp_code: str
    qr_token: str
