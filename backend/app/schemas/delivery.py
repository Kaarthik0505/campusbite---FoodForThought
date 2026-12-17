from datetime import datetime

from pydantic import BaseModel, Field, field_validator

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
    partner_name: str = Field(min_length=1, max_length=160)
    partner_phone: str = Field(min_length=1, max_length=32)

    @field_validator("partner_name", "partner_phone")
    @classmethod
    def strip_nonblank_values(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value
