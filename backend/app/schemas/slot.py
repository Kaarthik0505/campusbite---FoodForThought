from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import SlotStatus
from app.schemas.common import TimestampedRead


class SlotCreateRequest(BaseModel):
    campus_id: int = Field(gt=0)
    restaurant_id: int = Field(gt=0)
    duration_minutes: int = Field(default=45, ge=30, le=60)
    starts_at: datetime


class SlotRead(TimestampedRead):
    campus_id: int
    restaurant_id: int
    creator_id: int
    status: SlotStatus
    duration_minutes: int
    starts_at: datetime
    expires_at: datetime
