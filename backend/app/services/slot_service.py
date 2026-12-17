from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.campus import Campus
from app.models.enums import OrderStatus, PaymentStatus, Role, SlotStatus
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.slot import Slot, SlotEventOutbox, SlotParticipant, SlotReminder
from app.models.user import User
from app.schemas.websocket import EventType

REMINDER_WINDOW_MINUTES = 10


def _as_utc(value: datetime | None) -> datetime:
    now = value or datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _queue_expiration_event(db: Session, slot: Slot, occurred_at: datetime) -> None:
    dedupe_key = f"{EventType.SLOT_EXPIRED.value}:{slot.id}"
    if db.scalar(select(SlotEventOutbox.id).where(SlotEventOutbox.dedupe_key == dedupe_key)):
        return
    db.add(
        SlotEventOutbox(
            event_id=uuid4(),
            dedupe_key=dedupe_key,
            event_type=EventType.SLOT_EXPIRED.value,
            entity_id=str(slot.id),
            occurred_at=occurred_at,
            payload={"expires_at": slot.expires_at.isoformat(), "status": SlotStatus.EXPIRED.value},
            slot_id=slot.id,
            campus_id=slot.campus_id,
            restaurant_id=slot.restaurant_id,
            next_attempt_at=occurred_at,
        )
    )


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
    if campus is None or creator is None:
        raise DomainError("Campus and creator must exist", status_code=404)
    if not campus.is_active:
        raise DomainError("Campus is unavailable", status_code=403)
    if restaurant is None or not restaurant.is_active:
        raise DomainError("Restaurant not found", status_code=404)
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
    db.flush()
    db.add(
        SlotParticipant(
            slot_id=slot.id,
            user_id=creator.id,
            joined_at=start,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Slot membership could not be created", status_code=409) from exc
    db.refresh(slot)
    return slot


def ensure_slot_accepts_members(
    db: Session,
    slot_id: int,
    *,
    now: datetime | None = None,
) -> Slot:
    slot = db.scalar(select(Slot).where(Slot.id == slot_id).with_for_update())
    if slot is None:
        raise DomainError("Slot not found", status_code=404)
    current_time = _as_utc(now)
    if current_time >= _as_utc(slot.expires_at):
        slot.status = SlotStatus.EXPIRED
        _queue_expiration_event(db, slot, current_time)
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        raise DomainError("Slot has expired", status_code=409)
    if slot.status != SlotStatus.OPEN:
        raise DomainError("Slot is not open for new participants", status_code=409)
    if slot.delivery_batch is not None:
        raise DomainError("Slot membership is finalized", status_code=409)
    return slot


def expire_open_slot_if_due(
    db: Session,
    slot: Slot,
    *,
    now: datetime | None = None,
) -> bool:
    current_time = _as_utc(now)
    if slot.status != SlotStatus.OPEN or current_time < _as_utc(slot.expires_at):
        return False
    slot.status = SlotStatus.EXPIRED
    _queue_expiration_event(db, slot, current_time)
    return True


def join_slot(
    db: Session,
    *,
    slot_id: int,
    user_id: int,
    now: datetime | None = None,
) -> SlotParticipant:
    slot = ensure_slot_accepts_members(db, slot_id, now=now)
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
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Student is already an active participant", status_code=409) from exc
    db.refresh(participant)
    return participant


def leave_slot(
    db: Session,
    *,
    slot_id: int,
    user_id: int,
    now: datetime | None = None,
) -> bool:
    ensure_slot_accepts_members(db, slot_id, now=now)
    order_needing_cancellation = db.scalar(
        select(Order.id)
        .where(
            Order.slot_id == slot_id,
            Order.user_id == user_id,
            or_(
                Order.status != OrderStatus.CANCELLED,
                Order.payment_status == PaymentStatus.PAID,
            ),
        )
        .limit(1)
    )
    if order_needing_cancellation is not None:
        db.rollback()
        raise DomainError(
            "Cancel your order and complete any required refund before leaving the slot",
            status_code=409,
        )
    participant = db.scalar(
        select(SlotParticipant).where(
            SlotParticipant.slot_id == slot_id,
            SlotParticipant.user_id == user_id,
            SlotParticipant.left_at.is_(None),
        ).with_for_update()
    )
    if participant is None:
        db.rollback()
        return False
    participant.left_at = datetime.now(timezone.utc)
    db.commit()
    return True


def close_expired_slots(
    db: Session,
    campus_id: int | None = None,
    *,
    now: datetime | None = None,
) -> list[Slot]:
    current_time = _as_utc(now)
    query = select(Slot).where(
        Slot.status == SlotStatus.OPEN,
        Slot.expires_at <= current_time,
    )
    if campus_id is not None:
        query = query.where(Slot.campus_id == campus_id)
    slots = list(db.scalars(query.order_by(Slot.id).with_for_update(skip_locked=True)).all())
    for slot in slots:
        slot.status = SlotStatus.EXPIRED
        _queue_expiration_event(db, slot, current_time)
    if slots:
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
    return slots


def active_participant_count(db: Session, slot_id: int) -> int:
    return db.scalar(
        select(func.count(SlotParticipant.id)).where(
            SlotParticipant.slot_id == slot_id,
            SlotParticipant.left_at.is_(None),
        )
    ) or 0


def process_due_slot_reminders(
    db: Session,
    *,
    now: datetime | None = None,
    reminder_window_minutes: int = REMINDER_WINDOW_MINUTES,
) -> list[SlotReminder]:
    current_time = _as_utc(now)
    slots = list(
        db.scalars(
            select(Slot).where(
                Slot.status == SlotStatus.OPEN,
                Slot.starts_at <= current_time,
                Slot.expires_at > current_time,
                Slot.expires_at <= current_time + timedelta(minutes=reminder_window_minutes),
            ).order_by(Slot.id).with_for_update(skip_locked=True)
        ).all()
    )
    reminders: list[SlotReminder] = []
    try:
        for slot in slots:
            participants = list(
                db.scalars(
                    select(SlotParticipant)
                    .where(
                        SlotParticipant.slot_id == slot.id,
                        SlotParticipant.left_at.is_(None),
                    )
                    .order_by(SlotParticipant.id)
                )
                .all()
            )
            for participant in participants:
                existing = db.scalar(
                    select(SlotReminder.id).where(
                        SlotReminder.slot_id == slot.id,
                        SlotReminder.user_id == participant.user_id,
                    )
                )
                if existing is not None:
                    continue
                reminder = SlotReminder(
                    slot_id=slot.id,
                    user_id=participant.user_id,
                    reminded_at=current_time,
                )
                db.add(reminder)
                db.flush()
                db.add(
                    SlotEventOutbox(
                        event_id=uuid4(),
                        dedupe_key=(
                            f"{EventType.SLOT_REMINDER.value}:{slot.id}:{participant.user_id}"
                        ),
                        event_type=EventType.SLOT_REMINDER.value,
                        entity_id=str(slot.id),
                        occurred_at=current_time,
                        payload={
                            "expires_at": slot.expires_at.isoformat(),
                            "reminder_window_minutes": reminder_window_minutes,
                        },
                        slot_id=slot.id,
                        campus_id=slot.campus_id,
                        restaurant_id=slot.restaurant_id,
                        target_user_id=participant.user_id,
                        next_attempt_at=current_time,
                    )
                )
                reminders.append(reminder)
        if reminders:
            db.commit()
    except Exception:
        db.rollback()
        raise
    return reminders
