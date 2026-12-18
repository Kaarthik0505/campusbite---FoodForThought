from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import SlotStatus
from app.schemas.common import ORMModel, TimestampedRead


class SlotCreateRequest(BaseModel):
    restaurant_id: int = Field(gt=0)
    duration_minutes: int = Field(default=45, ge=30, le=60)


class SlotParticipantRead(ORMModel):
    id: int
    user_id: int
    joined_at: datetime
    left_at: datetime | None


class SlotRead(TimestampedRead):
    campus_id: int
    restaurant_id: int
    creator_id: int
    status: SlotStatus
    duration_minutes: int
    starts_at: datetime
    expires_at: datetime
    restaurant_name: str
    cuisine_type: str
    participant_count: int
    is_joined: bool
