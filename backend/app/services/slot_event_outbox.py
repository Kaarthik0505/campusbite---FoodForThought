import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.models.enums import SlotStatus
from app.models.slot import Slot, SlotEventOutbox, SlotParticipant
from app.schemas.websocket import EventEnvelope, EventType
from app.services.slot_service import close_expired_slots, process_due_slot_reminders
from app.websocket.manager import ConnectionManager, RoomKey, manager

logger = logging.getLogger(__name__)

OUTBOX_CLAIM_SECONDS = 30
OUTBOX_BATCH_SIZE = 100


@dataclass(frozen=True)
class PendingSlotEvent:
    id: int
    event_id: UUID
    event_type: str
    entity_id: str
    occurred_at: datetime
    payload: dict[str, object]
    slot_id: int
    target_user_id: int | None
    rooms: tuple[RoomKey, ...]
    attempt_count: int

    def envelope(self) -> dict[str, object]:
        return EventEnvelope(
            event_id=self.event_id,
            event_type=EventType(self.event_type),
            occurred_at=self.occurred_at,
            entity_id=self.entity_id,
            payload=self.payload,
        ).model_dump(mode="json")


SessionFactory = Callable[[], Session]


def _utc(value: datetime | None) -> datetime:
    current = value or datetime.now(UTC)
    if current.tzinfo is None:
        return current.replace(tzinfo=UTC)
    return current.astimezone(UTC)


def enqueue_due_slot_events(
    session_factory: SessionFactory,
    *,
    now: datetime | None = None,
) -> None:
    current_time = _utc(now)
    with session_factory() as db:
        close_expired_slots(db, now=current_time)
        process_due_slot_reminders(db, now=current_time)


def _event_rooms(event: SlotEventOutbox) -> tuple[RoomKey, ...]:
    if event.target_user_id is not None:
        return (("user", str(event.target_user_id)),)
    if event.event_type == EventType.BATCH_CREATED.value:
        if event.batch_id is None:
            raise ValueError("batch.created outbox event is missing its batch_id")
        return (
            ("batch", str(event.batch_id)),
            ("restaurant", str(event.restaurant_id)),
            ("campus", str(event.campus_id)),
        )
    return (
        ("slot", str(event.slot_id)),
        ("campus", str(event.campus_id)),
    )


def _reminder_is_still_eligible(
    db: Session,
    event: SlotEventOutbox,
    now: datetime,
) -> bool:
    if event.event_type != EventType.SLOT_REMINDER.value:
        return True
    if event.target_user_id is None:
        return False
    return (
        db.scalar(
            select(SlotParticipant.id)
            .join(Slot, Slot.id == SlotParticipant.slot_id)
            .where(
                SlotParticipant.slot_id == event.slot_id,
                SlotParticipant.user_id == event.target_user_id,
                SlotParticipant.left_at.is_(None),
                Slot.status == SlotStatus.OPEN,
                Slot.starts_at <= now,
                Slot.expires_at > now,
            )
        )
        is not None
    )


def claim_pending_events(
    session_factory: SessionFactory,
    *,
    worker_id: str,
    active_rooms: set[RoomKey],
    now: datetime | None = None,
    limit: int = OUTBOX_BATCH_SIZE,
) -> list[PendingSlotEvent]:
    current_time = _utc(now)
    claim_expires_at = current_time + timedelta(seconds=OUTBOX_CLAIM_SECONDS)
    user_ids = [int(value) for scope, value in active_rooms if scope == "user"]
    campus_ids = [int(value) for scope, value in active_rooms if scope == "campus"]
    slot_ids = [int(value) for scope, value in active_rooms if scope == "slot"]
    restaurant_ids = [int(value) for scope, value in active_rooms if scope == "restaurant"]
    batch_ids = [int(value) for scope, value in active_rooms if scope == "batch"]
    active_targets = []
    if user_ids:
        active_targets.append(SlotEventOutbox.target_user_id.in_(user_ids))
    for column, entity_ids in (
        (SlotEventOutbox.campus_id, campus_ids),
        (SlotEventOutbox.slot_id, slot_ids),
        (SlotEventOutbox.restaurant_id, restaurant_ids),
        (SlotEventOutbox.batch_id, batch_ids),
    ):
        if entity_ids:
            active_targets.append(
                and_(
                    SlotEventOutbox.target_user_id.is_(None),
                    column.in_(entity_ids),
                )
            )
    if not active_targets:
        return []

    with session_factory() as db:
        candidates = list(
            db.scalars(
                select(SlotEventOutbox)
                .where(
                    or_(*active_targets),
                    SlotEventOutbox.delivered_at.is_(None),
                    SlotEventOutbox.discarded_at.is_(None),
                    SlotEventOutbox.next_attempt_at <= current_time,
                    or_(
                        SlotEventOutbox.claim_expires_at.is_(None),
                        SlotEventOutbox.claim_expires_at <= current_time,
                    ),
                )
                .order_by(SlotEventOutbox.id)
                .limit(limit)
            ).all()
        )
        eligible_ids = [event.id for event in candidates]
        if not eligible_ids:
            return []

        claimed = list(
            db.scalars(
                select(SlotEventOutbox)
                .where(
                    SlotEventOutbox.id.in_(eligible_ids),
                    SlotEventOutbox.delivered_at.is_(None),
                    SlotEventOutbox.discarded_at.is_(None),
                    SlotEventOutbox.next_attempt_at <= current_time,
                    or_(
                        SlotEventOutbox.claim_expires_at.is_(None),
                        SlotEventOutbox.claim_expires_at <= current_time,
                    ),
                )
                .order_by(SlotEventOutbox.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).all()
        )
        pending: list[PendingSlotEvent] = []
        for event in claimed:
            if not _reminder_is_still_eligible(db, event, current_time):
                event.discarded_at = current_time
                event.claimed_by = None
                event.claim_expires_at = None
                continue
            event.claimed_by = worker_id
            event.claim_expires_at = claim_expires_at
            event.attempt_count += 1
            pending.append(
                PendingSlotEvent(
                    id=event.id,
                    event_id=event.event_id,
                    event_type=event.event_type,
                    entity_id=event.entity_id,
                    occurred_at=event.occurred_at,
                    payload=event.payload,
                    slot_id=event.slot_id,
                    target_user_id=event.target_user_id,
                    rooms=_event_rooms(event),
                    attempt_count=event.attempt_count,
                )
            )
        if claimed:
            db.commit()
        return pending


def mark_event_delivered(
    session_factory: SessionFactory,
    *,
    event_id: int,
    worker_id: str,
    now: datetime | None = None,
) -> bool:
    current_time = _utc(now)
    with session_factory() as db:
        result = db.execute(
            update(SlotEventOutbox)
            .where(
                SlotEventOutbox.id == event_id,
                SlotEventOutbox.claimed_by == worker_id,
                SlotEventOutbox.delivered_at.is_(None),
                SlotEventOutbox.discarded_at.is_(None),
            )
            .values(
                delivered_at=current_time,
                claimed_by=None,
                claim_expires_at=None,
            )
        )
        db.commit()
        return result.rowcount == 1


def discard_event(
    session_factory: SessionFactory,
    *,
    event_id: int,
    worker_id: str,
    now: datetime | None = None,
) -> bool:
    current_time = _utc(now)
    with session_factory() as db:
        result = db.execute(
            update(SlotEventOutbox)
            .where(
                SlotEventOutbox.id == event_id,
                SlotEventOutbox.claimed_by == worker_id,
                SlotEventOutbox.delivered_at.is_(None),
                SlotEventOutbox.discarded_at.is_(None),
            )
            .values(
                discarded_at=current_time,
                claimed_by=None,
                claim_expires_at=None,
            )
        )
        db.commit()
        return result.rowcount == 1


def release_event_for_retry(
    session_factory: SessionFactory,
    *,
    event_id: int,
    worker_id: str,
    attempt_count: int,
    now: datetime | None = None,
) -> bool:
    current_time = _utc(now)
    retry_seconds = min(60, 2 ** min(attempt_count, 6))
    with session_factory() as db:
        result = db.execute(
            update(SlotEventOutbox)
            .where(
                SlotEventOutbox.id == event_id,
                SlotEventOutbox.claimed_by == worker_id,
                SlotEventOutbox.delivered_at.is_(None),
                SlotEventOutbox.discarded_at.is_(None),
            )
            .values(
                next_attempt_at=current_time + timedelta(seconds=retry_seconds),
                claimed_by=None,
                claim_expires_at=None,
            )
        )
        db.commit()
        return result.rowcount == 1


async def dispatch_pending_events(
    session_factory: SessionFactory,
    *,
    worker_id: str,
    connection_manager: ConnectionManager = manager,
    now: datetime | None = None,
) -> int:
    active_rooms = connection_manager.active_rooms
    events = await asyncio.to_thread(
        claim_pending_events,
        session_factory,
        worker_id=worker_id,
        active_rooms=active_rooms,
        now=now,
    )
    delivered_count = 0
    for event in events:
        try:
            sent = await connection_manager.broadcast_rooms(event.rooms, event.envelope())
        except Exception:
            logger.exception("Slot event dispatch failed for outbox id %s", event.id)
            await asyncio.to_thread(
                release_event_for_retry,
                session_factory,
                event_id=event.id,
                worker_id=worker_id,
                attempt_count=event.attempt_count,
                now=now,
            )
            continue
        if sent:
            marked = await asyncio.to_thread(
                mark_event_delivered,
                session_factory,
                event_id=event.id,
                worker_id=worker_id,
                now=now,
            )
            delivered_count += int(marked)
        else:
            await asyncio.to_thread(
                release_event_for_retry,
                session_factory,
                event_id=event.id,
                worker_id=worker_id,
                attempt_count=event.attempt_count,
                now=now,
            )
    return delivered_count


async def run_slot_scheduler_iteration(
    session_factory: SessionFactory,
    *,
    worker_id: str,
    connection_manager: ConnectionManager = manager,
    now: datetime | None = None,
) -> int:
    await asyncio.to_thread(enqueue_due_slot_events, session_factory, now=now)
    return await dispatch_pending_events(
        session_factory,
        worker_id=worker_id,
        connection_manager=connection_manager,
        now=now,
    )


async def run_slot_scheduler(
    session_factory: SessionFactory,
    *,
    interval_seconds: int,
    connection_manager: ConnectionManager = manager,
) -> None:
    worker_id = str(uuid4())
    while True:
        try:
            await run_slot_scheduler_iteration(
                session_factory,
                worker_id=worker_id,
                connection_manager=connection_manager,
            )
        except Exception:
            logger.exception("Slot event scheduler iteration failed")
        await asyncio.sleep(interval_seconds)
