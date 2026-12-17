from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.main import app
from app.models.campus import Campus
from app.models.enums import Role, SlotStatus
from app.models.restaurant import Restaurant
from app.models.slot import Slot, SlotParticipant
from app.models.user import User


def create_campus(db: Session, code: str) -> Campus:
    campus = Campus(name=f"{code.title()} Campus", code=code, pickup_point_name=f"{code.title()} Gate")
    db.add(campus)
    db.commit()
    return campus


def create_student(db: Session, email: str, campus: Campus) -> User:
    student = User(
        email=email,
        full_name=email,
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(student)
    db.commit()
    return student


def create_restaurant(db: Session, campus: Campus, name: str) -> Restaurant:
    restaurant = Restaurant(
        campus_id=campus.id,
        name=name,
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    db.add(restaurant)
    db.commit()
    return restaurant


def request_as(client, method: str, path: str, user: User, json=None):
    token = create_access_token(str(user.id))
    return client.request(
        method,
        path,
        headers={"Authorization": f"Bearer {token}"},
        json=json,
    )


def test_create_slot_uses_authenticated_campus_and_creator_participation(client, db: Session) -> None:
    north = create_campus(db, "NORTH")
    south = create_campus(db, "SOUTH")
    restaurant = create_restaurant(db, north, "Campus Kitchen")
    student = create_student(db, "north@example.test", north)

    response = request_as(
        client,
        "POST",
        "/api/v1/slots",
        student,
        {"restaurant_id": restaurant.id, "duration_minutes": 45},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["campus_id"] == north.id
    assert body["duration_minutes"] == 45
    assert body["participant_count"] == 1
    assert body["is_joined"] is True


def test_student_can_create_slot_for_platform_restaurant_at_their_campus(client, db: Session) -> None:
    north = create_campus(db, "NORTH")
    south = create_campus(db, "SOUTH")
    north_restaurant = create_restaurant(db, north, "Campus Kitchen")
    south_student = create_student(db, "south@example.test", south)

    response = request_as(
        client,
        "POST",
        "/api/v1/slots",
        south_student,
        {"restaurant_id": north_restaurant.id, "duration_minutes": 30},
    )

    assert response.status_code == 201
    assert response.json()["campus_id"] == south.id
    assert response.json()["restaurant_id"] == north_restaurant.id


def test_create_slot_hides_inactive_restaurant(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Closed Kitchen")
    restaurant.is_active = False
    db.commit()
    student = create_student(db, "student@example.test", campus)

    response = request_as(
        client,
        "POST",
        "/api/v1/slots",
        student,
        {"restaurant_id": restaurant.id, "duration_minutes": 45},
    )

    assert response.status_code == 404


def test_inactive_student_campus_cannot_discover_slots(client, db: Session) -> None:
    campus = create_campus(db, "CLOSED")
    campus.is_active = False
    db.commit()
    student = create_student(db, "inactive@example.test", campus)

    response = request_as(client, "GET", "/api/v1/slots", student)

    assert response.status_code == 403


@pytest.mark.parametrize("duration", [29, 61])
def test_create_slot_rejects_invalid_duration(client, db: Session, duration: int) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    student = create_student(db, f"student-{duration}@example.test", campus)

    response = request_as(
        client,
        "POST",
        "/api/v1/slots",
        student,
        {"restaurant_id": restaurant.id, "duration_minutes": duration},
    )
    assert response.status_code == 422


def test_north_and_south_discovery_is_campus_isolated(client, db: Session) -> None:
    north = create_campus(db, "NORTH")
    south = create_campus(db, "SOUTH")
    restaurant = create_restaurant(db, north, "Campus Kitchen")
    north_student = create_student(db, "north@example.test", north)
    south_student = create_student(db, "south@example.test", south)
    north_slot = Slot(
        campus_id=north.id,
        restaurant_id=restaurant.id,
        creator_id=north_student.id,
        status=SlotStatus.OPEN,
        duration_minutes=45,
        starts_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=45),
    )
    db.add(north_slot)
    db.flush()
    db.add(SlotParticipant(slot_id=north_slot.id, user_id=north_student.id, joined_at=datetime.now(timezone.utc)))
    db.commit()

    north_response = request_as(client, "GET", "/api/v1/slots", north_student)
    south_response = request_as(client, "GET", "/api/v1/slots", south_student)
    north_detail = request_as(client, "GET", f"/api/v1/slots/{north_slot.id}", north_student)
    south_detail = request_as(client, "GET", f"/api/v1/slots/{north_slot.id}", south_student)

    assert north_response.status_code == 200
    assert [slot["id"] for slot in north_response.json()] == [north_slot.id]
    assert south_response.status_code == 200
    assert south_response.json() == []
    assert north_detail.status_code == 200
    assert south_detail.status_code == 404


def test_join_leave_duplicate_and_cross_campus(client, db: Session, monkeypatch) -> None:
    from app.schemas.websocket import EventType

    published_events = []
    published_rooms = []

    def capture_event(_entity_id, event_type, _payload, rooms) -> None:
        published_events.append(event_type)
        published_rooms.append(rooms)

    monkeypatch.setattr(
        "app.api.v1.endpoints.slots._publish_event",
        capture_event,
    )
    north = create_campus(db, "NORTH")
    south = create_campus(db, "SOUTH")
    restaurant = create_restaurant(db, north, "Campus Kitchen")
    creator = create_student(db, "creator@example.test", north)
    joiner = create_student(db, "joiner@example.test", north)
    outsider = create_student(db, "outsider@example.test", south)
    slot = Slot(
        campus_id=north.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        status=SlotStatus.OPEN,
        duration_minutes=45,
        starts_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=45),
    )
    db.add(slot)
    db.flush()
    db.add(SlotParticipant(slot_id=slot.id, user_id=creator.id, joined_at=datetime.now(timezone.utc)))
    db.commit()

    join = request_as(client, "POST", f"/api/v1/slots/{slot.id}/join", joiner)
    duplicate = request_as(client, "POST", f"/api/v1/slots/{slot.id}/join", joiner)
    cross_campus = request_as(client, "POST", f"/api/v1/slots/{slot.id}/join", outsider)
    assert join.status_code == 200
    assert join.json()["participant_count"] == 2
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Student is already an active participant"
    assert cross_campus.status_code == 403
    assert published_events == [EventType.SLOT_PARTICIPANT_JOINED]
    assert published_rooms == [(("campus", str(north.id)), ("slot", str(slot.id)))]

    leave = request_as(client, "DELETE", f"/api/v1/slots/{slot.id}/participants/me", joiner)
    repeated_leave = request_as(client, "DELETE", f"/api/v1/slots/{slot.id}/participants/me", joiner)
    assert leave.status_code == 200
    assert leave.json()["participant_count"] == 1
    assert repeated_leave.status_code == 200
    assert published_events == [
        EventType.SLOT_PARTICIPANT_JOINED,
        EventType.SLOT_PARTICIPANT_LEFT,
    ]
    assert published_rooms == [
        (("campus", str(north.id)), ("slot", str(slot.id))),
        (("campus", str(north.id)), ("slot", str(slot.id))),
    ]


def test_expired_slot_cannot_join_or_leave(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    creator = create_student(db, "creator@example.test", campus)
    joiner = create_student(db, "joiner@example.test", campus)
    now = datetime.now(timezone.utc)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        status=SlotStatus.OPEN,
        duration_minutes=30,
        starts_at=now - timedelta(minutes=31),
        expires_at=now - timedelta(minutes=1),
    )
    db.add(slot)
    db.flush()
    db.add(SlotParticipant(slot_id=slot.id, user_id=creator.id, joined_at=now - timedelta(minutes=31)))
    db.commit()

    join = request_as(client, "POST", f"/api/v1/slots/{slot.id}/join", joiner)
    leave = request_as(client, "DELETE", f"/api/v1/slots/{slot.id}/participants/me", creator)
    detail = request_as(client, "GET", f"/api/v1/slots/{slot.id}", creator)

    assert join.status_code == 409
    assert leave.status_code == 409
    assert detail.status_code == 200
    assert detail.json()["status"] == "EXPIRED"


def test_slot_reminder_is_created_once_for_active_participant(client, db: Session) -> None:
    from app.models.slot import SlotReminder
    from app.services.slot_service import process_due_slot_reminders

    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    participant = create_student(db, "participant@example.test", campus)
    now = datetime.now(timezone.utc)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=participant.id,
        status=SlotStatus.OPEN,
        duration_minutes=45,
        starts_at=now - timedelta(minutes=36),
        expires_at=now + timedelta(minutes=9),
    )
    db.add(slot)
    db.flush()
    db.add(
        SlotParticipant(
            slot_id=slot.id,
            user_id=participant.id,
            joined_at=now - timedelta(minutes=36),
        )
    )
    db.commit()

    first = process_due_slot_reminders(db)
    second = process_due_slot_reminders(db)
    count = db.scalar(
        select(SlotReminder).where(
            SlotReminder.slot_id == slot.id,
            SlotReminder.user_id == participant.id,
        )
    )

    assert len(first) == 1
    assert second == []
    assert count is not None


def test_slot_discovery_requires_student(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant_user = User(
        email="restaurant@example.test",
        full_name="Restaurant",
        hashed_password="unused",
        role=Role.RESTAURANT,
        restaurant_id=None,
    )
    db.add(restaurant_user)
    db.commit()

    unauthenticated = client.get("/api/v1/slots")
    wrong_role = request_as(client, "GET", "/api/v1/slots", restaurant_user)

    assert unauthenticated.status_code == 401
    assert wrong_role.status_code == 403
