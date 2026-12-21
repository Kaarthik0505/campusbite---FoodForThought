from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import AssignmentStatus, BatchStatus, OrderStatus
from app.schemas.common import TimestampedRead


class OperationsOverviewRead(BaseModel):
    campus_count: int
    batch_count: int
    batch_status_counts: dict[str, int]
    assignment_count: int
    assignment_status_counts: dict[str, int]
    order_count: int
    order_status_counts: dict[str, int]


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
    pickup_point_name: str | None


class DeliveryAssignmentCreate(BaseModel):
    partner_name: str = Field(min_length=1)
    partner_phone: str = Field(min_length=1)


class AssignmentStatusUpdate(BaseModel):
    status: AssignmentStatus


class OperationsPickupVerifyRequest(BaseModel):
    otp_code: str | None = None
    qr_token: str | None = None
