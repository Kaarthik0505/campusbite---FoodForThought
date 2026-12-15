from pydantic import BaseModel, Field

from app.models.enums import Role
from app.schemas.common import TimestampedRead


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class WebSocketTicketResponse(BaseModel):
    ticket: str
    expires_in: int


class UserRead(TimestampedRead):
    email: str
    full_name: str
    role: Role
    campus_id: int | None
    restaurant_id: int | None
