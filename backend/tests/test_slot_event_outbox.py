import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier, Event
from typing import cast
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from starlette.websockets import WebSocket

from app.core.security import create_access_token
from app.main import app
from app.models.campus import Campus
from app.models.enums import (
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
    SlotStatus,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.restaurant import Restaurant
from app.models.slot import Slot, SlotEventOutbox, SlotParticipant, SlotReminder
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.slot_event_outbox import (
    claim_pending_events,
    dispatch_pending_events,
    run_slot_scheduler_iteration,
)
from app.services.slot_service import process_due_slot_reminders
from app.websocket.manager import ConnectionManager


class FakeSocket:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.messages: list[dict[str, object]] = []

    async def send_json(self, message: dict[str, object]) -> None:
        if self.fail:
            raise RuntimeError("simulated websocket send failure")
        self.messages.append(message)


def _register_socket(manager: ConnectionManager, room: tuple[str, str], socket: FakeSocket) -> None:
    websocket = cast(WebSocket, socket)
    manager._socket_rooms[websocket] = {room}
    manager._connections.setdefault(room, set()).add(websocket)


def _create_slot_fixture(
    db: Session,
    *,
    now: datetime,
    expires_in: timedelta,
    status: SlotStatus = SlotStatus.OPEN,
) -> tuple[Slot, User, Campus]:
    campus = Campus(
        name="North Campus",
        code=f"NORTH-{id(db)}-{int(expires_in.total_seconds())}",
        pickup_point_name="North Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name="Campus Kitchen",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    participant = User(
        email=f"participant-{id(db)}-{int(expires_in.total_seconds())}@example.test",
        full_name="Participant",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([restaurant, participant])
    db.flush()
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=participant.id,
        status=status,
        duration_minutes=45,
        starts_at=now - timedelta(minutes=35),
        expires_at=now + expires_in,
    )
    db.add(slot)
    db.flush()
    db.add(
        SlotParticipant(
            slot_id=slot.id,
            user_id=participant.id,
            joined_at=slot.starts_at,
        )
    )
    db.commit()
    return slot, participant, campus


def test_scheduler_delivers_private_reminder_without_slots_request(db: Session) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, participant, campus = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=9),
    )
    bystander = User(
        email="bystander@example.test",
        full_name="Bystander",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    other_campus = Campus(
        name="South Campus",
        code="SOUTH-OUTBOX",
        pickup_point_name="South Gate",
        is_active=True,
    )
    db.add(other_campus)
    db.flush()
    outsider = User(
        email="outsider@example.test",
        full_name="Outsider",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=other_campus.id,
    )
    db.add_all([bystander, outsider])
    db.commit()

    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    socket_manager = ConnectionManager()
    recipient_socket = FakeSocket()
    bystander_socket = FakeSocket()
    outsider_socket = FakeSocket()
    _register_socket(socket_manager, ("user", str(participant.id)), recipient_socket)
    _register_socket(socket_manager, ("user", str(bystander.id)), bystander_socket)
    _register_socket(socket_manager, ("user", str(outsider.id)), outsider_socket)

    delivered = asyncio.run(
        run_slot_scheduler_iteration(
            session_factory,
            worker_id="scheduler-worker",
            connection_manager=socket_manager,
            now=now,
        )
    )

    assert delivered == 1
    assert len(recipient_socket.messages) == 1
    assert recipient_socket.messages[0]["event_type"] == "slot.reminder"
    assert "user_id" not in recipient_socket.messages[0]["payload"]
    assert bystander_socket.messages == []
    assert outsider_socket.messages == []
    reminder = db.scalar(
        select(SlotReminder).where(
            SlotReminder.slot_id == slot.id,
            SlotReminder.user_id == participant.id,
        )
    )
    assert reminder is not None
    assert reminder.created_at is not None
    assert reminder.updated_at is not None
    assert db.scalar(
        select(func.count(SlotEventOutbox.id)).where(
            SlotEventOutbox.slot_id == slot.id,
            SlotEventOutbox.event_type == "slot.reminder",
            SlotEventOutbox.delivered_at.is_not(None),
        )
    ) == 1


def test_batch_created_outbox_routes_only_authorized_batch_scopes(db: Session) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, participant, campus = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=1),
    )
    order = Order(
        slot_id=slot.id,
        user_id=participant.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(order)
    db.flush()
    db.add(
        PaymentAttempt(
            order_id=order.id,
            attempt_type=PaymentAttemptType.PAYMENT,
            amount=order.total_amount,
            status=PaymentAttemptStatus.SUCCEEDED,
            idempotency_key=uuid4(),
            request_fingerprint="0" * 64,
            simulation_reference=f"sim_{uuid4().hex}",
            completed_at=now,
        )
    )
    db.commit()
    batch = finalize_batch(
        db,
        slot_id=slot.id,
        now=slot.expires_at + timedelta(seconds=1),
    )
    assert batch is not None

    other_campus = Campus(
        name="Unrelated Campus",
        code=f"UNRELATED-{uuid4().hex[:8]}",
        pickup_point_name="Other Gate",
        is_active=True,
    )
    db.add(other_campus)
    db.commit()

    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    socket_manager = ConnectionManager()
    batch_socket = FakeSocket()
    restaurant_socket = FakeSocket()
    campus_socket = FakeSocket()
    unrelated_socket = FakeSocket()
    _register_socket(socket_manager, ("batch", str(batch.id)), batch_socket)
    _register_socket(socket_manager, ("restaurant", str(slot.restaurant_id)), restaurant_socket)
    _register_socket(socket_manager, ("campus", str(campus.id)), campus_socket)
    _register_socket(socket_manager, ("campus", str(other_campus.id)), unrelated_socket)

    delivered = asyncio.run(
        dispatch_pending_events(
            session_factory,
            worker_id="batch-created-worker",
            connection_manager=socket_manager,
            now=slot.expires_at + timedelta(seconds=2),
        )
    )

    created_messages = [
        message
        for socket in (batch_socket, restaurant_socket, campus_socket)
        for message in socket.messages
        if message["event_type"] == "batch.created"
    ]
    assert delivered >= 1
    assert len(created_messages) == 3
    assert {message["entity_id"] for message in created_messages} == {str(batch.id)}
    assert all(
        message["payload"]
        == {
            "slot_id": slot.id,
            "campus_id": campus.id,
            "restaurant_id": slot.restaurant_id,
            "eligible_order_count": 1,
        }
        for message in created_messages
    )
    assert unrelated_socket.messages == []
    assert order.batch_id == batch.id


def test_reminder_timestamp_defaults_cover_sql_inserts_and_orm_updates(db: Session) -> None:
    if db.bind.dialect.name != "postgresql":
        pytest.skip("Reminder timestamp database defaults are validated on PostgreSQL")

    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, participant, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=8),
    )

    created_at, updated_at = db.execute(
        text(
            "INSERT INTO slot_reminders (slot_id, user_id, reminded_at) "
            "VALUES (:slot_id, :user_id, :reminded_at) "
            "RETURNING created_at, updated_at"
        ),
        {
            "slot_id": slot.id,
            "user_id": participant.id,
            "reminded_at": now,
        },
    ).one()
    db.commit()

    assert created_at is not None
    assert updated_at is not None

    db.execute(
        text(
            "UPDATE slot_reminders "
            "SET updated_at = created_at - INTERVAL '1 minute' "
            "WHERE slot_id = :slot_id AND user_id = :user_id"
        ),
        {"slot_id": slot.id, "user_id": participant.id},
    )
    db.commit()
    reminder = db.scalar(
        select(SlotReminder).where(
            SlotReminder.slot_id == slot.id,
            SlotReminder.user_id == participant.id,
        )
    )
    assert reminder is not None
    reminder.reminded_at = now + timedelta(seconds=1)
    db.commit()
    db.refresh(reminder)

    assert reminder.updated_at > reminder.created_at


def test_reminders_skip_outside_window_left_and_expired_participants(db: Session) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    outside_slot, _, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=11),
    )
    left_slot, left_participant, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=8),
    )
    expired_slot, _, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=-1),
    )
    db.scalar(
        select(SlotParticipant).where(
            SlotParticipant.slot_id == left_slot.id,
            SlotParticipant.user_id == left_participant.id,
        )
    ).left_at = now - timedelta(minutes=1)
    db.commit()

    reminders = process_due_slot_reminders(db, now=now)

    assert reminders == []
    assert db.scalar(select(func.count(SlotReminder.id))) == 0
    assert outside_slot.status == SlotStatus.OPEN
    assert expired_slot.status == SlotStatus.OPEN


def test_expiration_is_committed_and_queued_once(db: Session) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, _, campus = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=-1),
    )
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    socket_manager = ConnectionManager()
    socket = FakeSocket()
    _register_socket(socket_manager, ("campus", str(campus.id)), socket)

    asyncio.run(
        run_slot_scheduler_iteration(
            session_factory,
            worker_id="expiration-worker",
            connection_manager=socket_manager,
            now=now,
        )
    )
    asyncio.run(
        run_slot_scheduler_iteration(
            session_factory,
            worker_id="expiration-worker",
            connection_manager=socket_manager,
            now=now + timedelta(seconds=1),
        )
    )

    db.refresh(slot)
    assert slot.status == SlotStatus.EXPIRED
    assert len(socket.messages) == 1
    assert socket.messages[0]["event_type"] == "slot.expired"
    assert db.scalar(
        select(func.count(SlotEventOutbox.id)).where(
            SlotEventOutbox.slot_id == slot.id,
            SlotEventOutbox.event_type == "slot.expired",
        )
    ) == 1


def test_slot_expiration_does_not_leak_across_campuses_via_restaurant_room(
    db: Session,
) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    north = Campus(
        name="North Campus",
        code="NORTH-ROOM-ISOLATION",
        pickup_point_name="North Gate",
        is_active=True,
    )
    south = Campus(
        name="South Campus",
        code="SOUTH-ROOM-ISOLATION",
        pickup_point_name="South Gate",
        is_active=True,
    )
    db.add_all([north, south])
    db.flush()
    restaurant = Restaurant(
        campus_id=north.id,
        name="Campus Kitchen",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    creator = User(
        email="south-slot-creator@example.test",
        full_name="South Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=south.id,
    )
    db.add_all([restaurant, creator])
    db.flush()
    slot = Slot(
        campus_id=south.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        status=SlotStatus.OPEN,
        duration_minutes=45,
        starts_at=now - timedelta(minutes=46),
        expires_at=now - timedelta(minutes=1),
    )
    db.add(slot)
    db.commit()

    north_socket = FakeSocket()
    restaurant_socket = FakeSocket()
    south_socket = FakeSocket()
    socket_manager = ConnectionManager()
    _register_socket(socket_manager, ("campus", str(north.id)), north_socket)
    _register_socket(socket_manager, ("restaurant", str(restaurant.id)), restaurant_socket)
    _register_socket(socket_manager, ("campus", str(south.id)), south_socket)
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

    asyncio.run(
        run_slot_scheduler_iteration(
            session_factory,
            worker_id="campus-isolation-worker",
            connection_manager=socket_manager,
            now=now,
        )
    )

    assert north_socket.messages == []
    assert restaurant_socket.messages == []
    assert len(south_socket.messages) == 1
    assert south_socket.messages[0]["event_type"] == "slot.expired"


def test_integrity_error_rolls_back_reminder_and_outbox(db: Session, monkeypatch) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    _create_slot_fixture(db, now=now, expires_in=timedelta(minutes=8))

    def fail_commit() -> None:
        raise IntegrityError("simulated commit failure", {}, RuntimeError("database failure"))

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", fail_commit)
        with pytest.raises(IntegrityError):
            process_due_slot_reminders(db, now=now)

    assert db.scalar(select(func.count(SlotReminder.id))) == 0
    assert db.scalar(select(func.count(SlotEventOutbox.id))) == 0


def test_integrity_error_rolls_back_expiration_and_outbox(db: Session, monkeypatch) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, _, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=-1),
    )

    def fail_commit() -> None:
        raise IntegrityError("simulated commit failure", {}, RuntimeError("database failure"))

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", fail_commit)
        from app.services.slot_service import close_expired_slots

        with pytest.raises(IntegrityError):
            close_expired_slots(db, now=now)

    db.refresh(slot)
    assert slot.status == SlotStatus.OPEN
    assert db.scalar(
        select(func.count(SlotEventOutbox.id)).where(
            SlotEventOutbox.slot_id == slot.id
        )
    ) == 0


def test_failed_dispatch_is_retryable_with_stable_event_id(db: Session) -> None:
    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, participant, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=8),
    )
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    from app.services.slot_service import process_due_slot_reminders

    process_due_slot_reminders(db, now=now)
    outbox = db.scalar(
        select(SlotEventOutbox).where(
            SlotEventOutbox.slot_id == slot.id,
            SlotEventOutbox.target_user_id == participant.id,
        )
    )
    assert outbox is not None
    original_event_id = outbox.event_id
    socket_manager = ConnectionManager()
    socket = FakeSocket(fail=True)
    _register_socket(socket_manager, ("user", str(participant.id)), socket)

    failed_dispatch = asyncio.run(
        dispatch_pending_events(
            session_factory,
            worker_id="before-restart",
            connection_manager=socket_manager,
            now=now,
        )
    )
    db.refresh(outbox)
    assert failed_dispatch == 0
    assert outbox.delivered_at is None
    assert outbox.claimed_by is None
    next_attempt_at = outbox.next_attempt_at
    if next_attempt_at.tzinfo is None:
        next_attempt_at = next_attempt_at.replace(tzinfo=UTC)
    assert next_attempt_at == now + timedelta(seconds=2)
    assert outbox.event_id == original_event_id

    reconnected_socket = FakeSocket()
    _register_socket(socket_manager, ("user", str(participant.id)), reconnected_socket)
    successful_dispatch = asyncio.run(
        dispatch_pending_events(
            session_factory,
            worker_id="after-restart",
            connection_manager=socket_manager,
            now=now + timedelta(seconds=3),
        )
    )

    db.refresh(outbox)
    assert successful_dispatch == 1
    assert outbox.delivered_at is not None
    assert reconnected_socket.messages[0]["event_id"] == str(original_event_id)


def test_postgres_workers_do_not_claim_the_same_outbox_event(db: Session) -> None:
    if db.bind.dialect.name != "postgresql":
        pytest.skip("Concurrent outbox claiming requires PostgreSQL row locks")

    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    _, participant, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=8),
    )
    process_due_slot_reminders(db, now=now)
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    barrier = Barrier(2)

    def claim(worker_id: str) -> list:
        barrier.wait()
        return claim_pending_events(
            session_factory,
            worker_id=worker_id,
            active_rooms={("user", str(participant.id))},
            now=now,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(claim, "worker-one")
        second = executor.submit(claim, "worker-two")
        claimed = first.result() + second.result()

    assert len(claimed) == 1


def test_postgres_simultaneous_reminder_processors_create_one_logical_event(db: Session) -> None:
    if db.bind.dialect.name != "postgresql":
        pytest.skip("Concurrent reminder processing requires PostgreSQL row locks")

    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, participant, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=8),
    )
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    barrier = Barrier(2)

    def process() -> int:
        barrier.wait()
        with session_factory() as session:
            return len(process_due_slot_reminders(session, now=now))

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(process)
        second = executor.submit(process)
        created = first.result() + second.result()

    assert created == 1
    assert db.scalar(
        select(func.count(SlotReminder.id)).where(
            SlotReminder.slot_id == slot.id,
            SlotReminder.user_id == participant.id,
        )
    ) == 1
    assert db.scalar(
        select(func.count(SlotEventOutbox.id)).where(
            SlotEventOutbox.dedupe_key == f"slot.reminder:{slot.id}:{participant.id}"
        )
    ) == 1


def test_postgres_concurrent_join_keeps_one_active_membership(db: Session) -> None:
    if db.bind.dialect.name != "postgresql":
        pytest.skip("Concurrent membership requires PostgreSQL row locks")

    now = datetime.now(UTC)
    slot, creator, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=20),
    )
    student = User(
        email="concurrent-join@example.test",
        full_name="Concurrent Join",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=creator.campus_id,
    )
    db.add(student)
    db.commit()
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    barrier = Barrier(2)

    def join() -> bool:
        from app.core.exceptions import DomainError
        from app.services.slot_service import join_slot

        barrier.wait()
        with session_factory() as session:
            try:
                join_slot(session, slot_id=slot.id, user_id=student.id)
                return True
            except DomainError as exc:
                if exc.status_code != 409:
                    raise
                return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(join)
        second = executor.submit(join)
        assert sum((first.result(), second.result())) == 1

    assert db.scalar(
        select(func.count(SlotParticipant.id)).where(
            SlotParticipant.slot_id == slot.id,
            SlotParticipant.user_id == student.id,
            SlotParticipant.left_at.is_(None),
        )
    ) == 1


def test_postgres_concurrent_leave_blocks_reminder_processing(db: Session) -> None:
    if db.bind.dialect.name != "postgresql":
        pytest.skip("Concurrent slot locking requires PostgreSQL row locks")

    now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    slot, participant, _ = _create_slot_fixture(
        db,
        now=now,
        expires_in=timedelta(minutes=8),
    )
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    leave_transaction = session_factory()
    locked_slot = leave_transaction.scalar(
        select(Slot).where(Slot.id == slot.id).with_for_update()
    )
    assert locked_slot is not None
    active_participant = leave_transaction.scalar(
        select(SlotParticipant).where(
            SlotParticipant.slot_id == slot.id,
            SlotParticipant.user_id == participant.id,
        )
    )
    assert active_participant is not None
    active_participant.left_at = now
    leave_transaction.flush()

    concurrent_session = session_factory()
    assert process_due_slot_reminders(concurrent_session, now=now) == []
    concurrent_session.close()
    leave_transaction.commit()
    leave_transaction.close()

    with session_factory() as after_leave:
        assert process_due_slot_reminders(after_leave, now=now) == []
        assert after_leave.scalar(select(func.count(SlotEventOutbox.id))) == 0


def test_user_private_room_is_automatic_and_not_client_subscribable(client, db: Session) -> None:
    campus = Campus(
        name="Private Room Campus",
        code="PRIVATE-ROOM",
        pickup_point_name="Private Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    first = User(
        email="private-first@example.test",
        full_name="Private First",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    second = User(
        email="private-second@example.test",
        full_name="Private Second",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([first, second])
    db.commit()
    ticket_response = client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {create_access_token(str(first.id))}"},
    )
    ticket = ticket_response.json()["ticket"]

    from app.websocket.manager import manager

    with client.websocket_connect(f"/api/v1/ws?ticket={ticket}") as websocket:
        assert websocket.receive_json() == {"type": "connected"}
        assert ("user", str(first.id)) in manager.active_rooms
        assert ("user", str(second.id)) not in manager.active_rooms
        websocket.send_json(
            {"action": "subscribe", "scope": "user", "entity_id": second.id}
        )
        assert websocket.receive_json() == {
            "type": "error",
            "detail": "Invalid subscription message",
        }


def test_application_lifespan_starts_and_stops_slot_scheduler(monkeypatch) -> None:
    import app.main as main_module

    started = Event()
    stopped = Event()

    async def fake_scheduler(session_factory, *, interval_seconds, connection_manager=None):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    previous_disabled = getattr(app.state, "disable_slot_scheduler", False)
    app.state.disable_slot_scheduler = False
    monkeypatch.setattr(main_module, "run_slot_scheduler", fake_scheduler)
    try:
        with TestClient(app):
            assert started.wait(timeout=2)
            assert app.state.slot_scheduler_task is not None
        assert stopped.wait(timeout=2)
        assert app.state.slot_scheduler_task is None
    finally:
        app.state.disable_slot_scheduler = previous_disabled
