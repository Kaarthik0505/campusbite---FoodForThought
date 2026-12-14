from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import BatchStatus
from app.schemas.common import TimestampedRead


class DeliveryBatchRead(TimestampedRead):
    slot_id: int
    campus_id: int
    restaurant_id: int
    status: BatchStatus
    total_delivery_charge: Decimal
    finalized_at: datetime | None


class BatchFinalizeRequest(BaseModel):
    total_delivery_charge: Decimal
