from datetime import datetime, timezone
from uuid import uuid4

from anyio import from_thread
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.db.session import get_db
from app.models.campus import Campus
from app.models.enums import Role, SlotStatus
from app.models.restaurant import Restaurant
from app.models.slot import Slot, SlotParticipant
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.slot import SlotCreateRequest, SlotRead
from app.schemas.websocket import EventEnvelope, EventType
from app.services.slot_service import (
    active_participant_count,
    close_expired_slots,
    create_slot,
    join_slot,
    leave_slot,
)
from app.websocket.manager import manager

router = APIRouter()

AUTH_ERROR_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token"},
    403: {"model": ErrorResponse, "description": "Student role or active campus is required"},
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _student_campus_id(db: Session, current_user: User) -> int:
    if current_user.campus_id is None:
        raise HTTPException(status_code=403, detail="Student campus is unavailable")
    campus = db.get(Campus, current_user.campus_id)
    if campus is None or not campus.is_active:
        raise HTTPException(status_code=403, detail="Student campus is unavailable")
    return campus.id


def _publish_event(
    entity_id: int,
    event_type: EventType,
    payload: dict[str, object],
    rooms: tuple,
) -> None:
    envelope = EventEnvelope(
        event_id=uuid4(),
        event_type=event_type,
        occurred_at=_utc_now(),
        entity_id=str(entity_id),
        payload=payload,
    )
    from_thread.run(manager.broadcast_rooms, rooms, envelope.model_dump(mode="json"))


def _slot_read(db: Session, slot: Slot, current_user: User) -> SlotRead:
    restaurant = db.get(Restaurant, slot.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    is_joined = db.scalar(
        select(SlotParticipant.id).where(
            SlotParticipant.slot_id == slot.id,
            SlotParticipant.user_id == current_user.id,
            SlotParticipant.left_at.is_(None),
        )
    ) is not None
    return SlotRead(
        id=slot.id,
        created_at=slot.created_at,
        updated_at=slot.updated_at,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        creator_id=slot.creator_id,
        status=slot.status,
        duration_minutes=slot.duration_minutes,
        starts_at=slot.starts_at,
        expires_at=slot.expires_at,
        restaurant_name=restaurant.name,
        cuisine_type=restaurant.cuisine_type,
        participant_count=active_participant_count(db, slot.id),
        is_joined=is_joined,
    )


@router.get(
    "",
    response_model=list[SlotRead],
    responses=AUTH_ERROR_RESPONSES,
)
def list_slots(
    restaurant_id: int | None = Query(default=None, gt=0),
    status: SlotStatus | None = Query(default=None),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> list[SlotRead]:
    campus_id = _student_campus_id(db, current_user)
    close_expired_slots(db, campus_id)
    query = select(Slot).where(Slot.campus_id == campus_id)
    if restaurant_id is not None:
        query = query.where(Slot.restaurant_id == restaurant_id)
    if status is not None:
        query = query.where(Slot.status == status)
    slots = list(db.scalars(query.order_by(Slot.starts_at.desc(), Slot.id.desc())).all())
    return [_slot_read(db, slot, current_user) for slot in slots]


@router.post(
    "",
    response_model=SlotRead,
    status_code=201,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Restaurant not found"},
        409: {"model": ErrorResponse, "description": "Invalid slot state"},
    },
)
def create_slot_endpoint(
    request: SlotCreateRequest,
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> SlotRead:
    campus_id = _student_campus_id(db, current_user)
    slot = create_slot(
        db,
        campus_id=campus_id,
        restaurant_id=request.restaurant_id,
        creator_id=current_user.id,
        duration_minutes=request.duration_minutes,
    )
    read = _slot_read(db, slot, current_user)
    _publish_event(
        slot.id,
        EventType.SLOT_CREATED,
        {
            "campus_id": slot.campus_id,
            "restaurant_id": slot.restaurant_id,
            "starts_at": slot.starts_at.isoformat(),
            "expires_at": slot.expires_at.isoformat(),
            "duration_minutes": slot.duration_minutes,
        },
        (("campus", str(slot.campus_id)), ("slot", str(slot.id))),
    )
    return read


@router.get(
    "/{slot_id}",
    response_model=SlotRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Slot not found"},
    },
)
def get_slot(
    slot_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> SlotRead:
    campus_id = _student_campus_id(db, current_user)
    slot = db.get(Slot, slot_id)
    if slot is None:
        raise HTTPException(status_code=404, detail="Slot not found")
    if campus_id != slot.campus_id:
        raise HTTPException(status_code=404, detail="Slot not found")
    if slot.status == SlotStatus.OPEN:
        close_expired_slots(db, slot.campus_id)
        db.refresh(slot)
    return _slot_read(db, slot, current_user)


@router.post(
    "/{slot_id}/join",
    response_model=SlotRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Slot not found"},
        409: {"model": ErrorResponse, "description": "Join conflict"},
    },
)
def join_slot_endpoint(
    slot_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> SlotRead:
    _student_campus_id(db, current_user)
    participant = join_slot(db, slot_id=slot_id, user_id=current_user.id)
    slot = participant.slot
    read = _slot_read(db, slot, current_user)
    _publish_event(
        slot.id,
        EventType.SLOT_PARTICIPANT_JOINED,
        {"participant_count": read.participant_count},
        (("campus", str(slot.campus_id)), ("slot", str(slot.id))),
    )
    return read


@router.delete(
    "/{slot_id}/participants/me",
    response_model=SlotRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Slot not found"},
        409: {"model": ErrorResponse, "description": "Slot is closed"},
    },
)
def leave_slot_endpoint(
    slot_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> SlotRead:
    campus_id = _student_campus_id(db, current_user)
    slot = db.get(Slot, slot_id)
    if slot is None or campus_id != slot.campus_id:
        raise HTTPException(status_code=404, detail="Slot not found")
    did_leave = leave_slot(db, slot_id=slot_id, user_id=current_user.id)
    db.refresh(slot)
    read = _slot_read(db, slot, current_user)
    if did_leave:
        _publish_event(
            slot.id,
            EventType.SLOT_PARTICIPANT_LEFT,
            {"participant_count": read.participant_count},
            (("campus", str(slot.campus_id)), ("slot", str(slot.id))),
        )
    return read
