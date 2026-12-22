from pydantic import BaseModel

from app.schemas.common import TimestampedRead


class StudentRewardEntryRead(TimestampedRead):
    slot_id: int
    participant_count: int
    coins: int


class StudentRewardsRead(BaseModel):
    balance_coins: int
    entries: list[StudentRewardEntryRead]
