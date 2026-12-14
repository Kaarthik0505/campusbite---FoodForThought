from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.campus import Campus
from app.models.enums import Role, SlotStatus
from app.models.restaurant import Restaurant
from app.models.slot import Slot, SlotParticipant
from app.models.user import User


def validate_slot_duration(duration_minutes: int) -> None:
    if not 30 <= duration_minutes <= 60:
        raise DomainError("Slot duration must be between 30 and 60 minutes")


def create_slot(
    db: Session,
    *,
    campus_id: int,
    restaurant_id: int,
    creator_id: int,
    starts_at: datetime | None = None,
    duration_minutes: int = 45,
) -> Slot:
    validate_slot_duration(duration_minutes)
    campus = db.get(Campus, campus_id)
    restaurant = db.get(Restaurant, restaurant_id)
    creator = db.get(User, creator_id)
    if campus is None or restaurant is None or creator is None:
        raise DomainError("Campus, restaurant, and creator must exist", status_code=404)
    if not campus.is_active or not restaurant.is_active:
        raise DomainError("Campus and restaurant must be active")
    if restaurant.campus_id != campus.id:
        raise DomainError("Restaurant must belong to the selected campus")
    if creator.role != Role.STUDENT or creator.campus_id != campus.id:
        raise DomainError("Slot creator must be a student at the selected campus", status_code=403)

    start = starts_at or datetime.now(timezone.utc)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        duration_minutes=duration_minutes,
        starts_at=start,
        expires_at=start + timedelta(minutes=duration_minutes),
        status=SlotStatus.OPEN,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def ensure_slot_accepts_members(db: Session, slot_id: int) -> Slot:
    slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
    if slot is None:
        raise DomainError("Slot not found", status_code=404)
    if slot.status != SlotStatus.OPEN:
        raise DomainError("Slot is not open for new participants", status_code=409)
    now = datetime.now(timezone.utc)
    expires_at = slot.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now >= expires_at:
        raise DomainError("Slot has expired", status_code=409)
    if slot.delivery_batch is not None:
        raise DomainError("Slot membership is finalized", status_code=409)
    return slot


def join_slot(db: Session, *, slot_id: int, user_id: int) -> SlotParticipant:
    slot = ensure_slot_accepts_members(db, slot_id)
    user = db.get(User, user_id)
    if user is None:
        raise DomainError("User not found", status_code=404)
    if user.role != Role.STUDENT:
        raise DomainError("Only students can join a slot", status_code=403)
    if user.campus_id != slot.campus_id:
        raise DomainError("Student and slot must belong to the same campus", status_code=403)

    participant = db.scalar(
        select(SlotParticipant).where(
            SlotParticipant.slot_id == slot_id,
            SlotParticipant.user_id == user_id,
            SlotParticipant.left_at.is_(None),
        )
    )
    if participant is not None:
        raise DomainError("Student is already an active participant", status_code=409)
    participant = SlotParticipant(
        slot_id=slot.id,
        user_id=user.id,
        joined_at=datetime.now(timezone.utc),
    )
    db.add(participant)
    db.commit()
    db.refresh(participant)
    return participant
