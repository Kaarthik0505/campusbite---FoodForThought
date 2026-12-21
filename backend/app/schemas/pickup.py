from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import TimestampedRead


class PickupVerificationRequest(BaseModel):
    order_id: int
    otp_code: str | None = None
    qr_token: str | None = None


class PickupCredentialRequest(BaseModel):
    otp_code: str | None = None
    qr_token: str | None = None


class PickupCredentialRead(BaseModel):
    order_id: int
    otp_code: str
    qr_token: str


class PickupRecordRead(TimestampedRead):
    order_id: int
    is_collected: bool
    collected_at: datetime | None
