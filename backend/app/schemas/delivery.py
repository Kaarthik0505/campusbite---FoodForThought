from datetime import datetime

from pydantic import BaseModel

from app.models.enums import AssignmentStatus
from app.schemas.common import TimestampedRead


class DeliveryAssignmentRead(TimestampedRead):
    batch_id: int
    partner_name: str | None
    partner_phone: str | None
    status: AssignmentStatus
    assigned_at: datetime | None
    dispatched_at: datetime | None
    arrived_at: datetime | None


class DeliveryAssignmentUpdate(BaseModel):
    partner_name: str
    partner_phone: str
