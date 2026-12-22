from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryAssignment
from app.models.delivery import (
    DeliveryPartner,
    DeliveryTracking,
    FleetVehicle,
)
from app.models.enums import (
    AssignmentStatus,
    BatchStatus,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
    SlotStatus,
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    VehicleType,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.operations_service import update_assignment_status
from app.services.fleet_service import (
    advance_tracking,
    allocate_ready_batch,
    assign_proposed_fleet,
)
from app.services.slot_service import create_slot as create_active_slot
from app.websocket import manager as websocket_manager


def auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


def create_environment(db: Session):
    campus = Campus(
        name="Campus A",
        code="CAMPUS-A",
        pickup_point_name="Campus A Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()

    restaurant = Restaurant(
        campus_id=campus.id,
        name="Restaurant A",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    db.add(restaurant)
    db.flush()

    student = User(
        email="student@test.local",
        full_name="Student One",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    ops = User(
        email="ops@test.local",
        full_name="Ops",
        hashed_password="not-used",
        role=Role.OPERATIONS,
    )
    restaurant_user = User(
        email="owner@test.local",
        full_name="Owner",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
    )
    db.add_all([student, ops, restaurant_user])
    db.flush()
    return campus, restaurant, student, ops, restaurant_user


def create_menu_item(db: Session, restaurant: Restaurant, name: str, price: str) -> MenuItem:
    item = MenuItem(
        restaurant_id=restaurant.id,
        name=name,
        description=f"{name} description",
        price=Decimal(price),
        is_available=True,
    )
    db.add(item)
    db.commit()
    return item


def create_slot(
    db: Session, campus: Campus, restaurant: Restaurant, creator: User
) -> Slot:
    now = datetime.now(UTC)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        duration_minutes=45,
        starts_at=now - timedelta(minutes=46),
        expires_at=now - timedelta(minutes=1),
        status=SlotStatus.OPEN,
    )
    db.add(slot)
    db.commit()
    return slot


def create_order(
    db: Session,
    slot: Slot,
    student: User,
    restaurant: Restaurant,
    items: list[tuple[MenuItem, int]],
) -> Order:
    subtotal = sum((item.price * quantity for item, quantity in items), Decimal("0.00"))
    order = Order(
        slot_id=slot.id,
        user_id=student.id,
        restaurant_id=restaurant.id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=subtotal,
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=subtotal,
    )
    db.add(order)
    db.flush()
    for item, quantity in items:
        db.add(
            OrderItem(
                order_id=order.id,
                menu_item_id=item.id,
                menu_item_name=item.name,
                quantity=quantity,
                unit_price=item.price,
                line_total=item.price * quantity,
            )
        )
    db.add(
        PaymentAttempt(
            order_id=order.id,
            attempt_type=PaymentAttemptType.PAYMENT,
            amount=order.total_amount,
            status=PaymentAttemptStatus.SUCCEEDED,
            idempotency_key=uuid4(),
            request_fingerprint="0" * 64,
            simulation_reference=f"sim_{uuid4().hex}",
            completed_at=datetime.now(UTC),
        )
    )
    db.commit()
    return order


def create_ready_batch(db, campus, restaurant, student, additional_students=None):
    slot = create_slot(db, campus, restaurant, student)
    menu_item = create_menu_item(db, restaurant, "Paneer Tikka", "10.00")
    order = create_order(db, slot, student, restaurant, [(menu_item, 2)])
    orders = [order]
    for additional_student in additional_students or []:
        orders.append(
            create_order(db, slot, additional_student, restaurant, [(menu_item, 1)])
        )
    batch = finalize_batch(
        db, slot_id=slot.id, now=slot.expires_at + timedelta(seconds=1)
    )
    assert batch is not None
    batch.status = BatchStatus.READY
    db.add(batch)
    for batch_order in orders:
        batch_order.status = OrderStatus.READY
        db.add(batch_order)
    db.commit()
    return batch, order


def test_operations_overview_requires_ops_role(client, db: Session) -> None:
    campus, restaurant, student, ops, restaurant_user = create_environment(db)
    response = client.get(
        "/api/v1/operations/overview", headers=auth_headers(student)
    )
    assert response.status_code == 403
    response = client.get(
        "/api/v1/operations/overview", headers=auth_headers(restaurant_user)
    )
    assert response.status_code == 403


def test_operations_overview_returns_counts(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    create_ready_batch(db, campus, restaurant, student)

    response = client.get(
        "/api/v1/operations/overview", headers=auth_headers(ops)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["campus_count"] == 1
    assert body["batch_count"] >= 1
    assert body["order_count"] >= 1
    assert body["batch_status_counts"]["READY"] >= 1


def test_operations_batches_list(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    response = client.get(
        "/api/v1/operations/batches", headers=auth_headers(ops)
    )
    assert response.status_code == 200, response.text
    bodies = response.json()
    assert any(b["id"] == batch.id for b in bodies)


def test_operations_batch_detail(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    response = client.get(
        f"/api/v1/operations/batches/{batch.id}", headers=auth_headers(ops)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == batch.id
    assert body["pickup_point_name"] == "Campus A Gate"


def test_operations_batch_detail_404(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    response = client.get(
        "/api/v1/operations/batches/99999", headers=auth_headers(ops)
    )
    assert response.status_code == 404


def test_assignment_requires_ready_batch(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    batch.status = BatchStatus.PREPARING
    db.add(batch)
    db.commit()

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 409, response.text


def test_create_assignment_moves_batch_to_assigned(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["partner_name"] == "Sim Partner"
    assert body["partner_phone"] == "555-0100"
    assert body["status"] == "ASSIGNED"

    db.expire_all()
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.ASSIGNED


def test_dispatch_requires_assigned_batch(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert response.status_code == 409, response.text


def test_dispatch_and_arrival_flow(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "DISPATCHED"

    db.expire_all()
    assert db.get(Order, order.id).status == OrderStatus.DISPATCHED

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ARRIVED"

    db.expire_all()
    assert db.get(Order, order.id).status == OrderStatus.ARRIVED


def test_arrival_creates_pickup_credential(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    arrival_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert arrival_response.status_code == 200, arrival_response.text

    record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    )
    assert record is not None
    assert record.otp_code
    assert record.qr_token


def test_verify_pickup_after_arrival(client, db: Session, monkeypatch) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    published = []
    available_batch_statuses = []

    async def fake_broadcast(rooms, message):
        published.append((tuple(rooms), message))
        if message["event_type"] == "pickup.available":
            db.expire_all()
            available_batch_statuses.append(db.get(DeliveryBatch, batch.id).status)

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    arrival_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert arrival_response.status_code == 200, arrival_response.text
    assert available_batch_statuses == [BatchStatus.ARRIVED]

    db.expire_all()
    record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    )
    assert record is not None

    response = client.post(
        f"/api/v1/operations/orders/{order.id}/pickup/verify",
        json={"otp_code": record.otp_code},
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_collected"] is True

    db.expire_all()
    assert db.get(Order, order.id).status == OrderStatus.COLLECTED
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.COMPLETED
    pickup_event = next(
        message for _, message in published
        if message["event_type"] == "pickup.completed"
    )
    assert pickup_event["entity_id"] == str(order.id)
    assert pickup_event["payload"]["status"] == "COLLECTED"
    assert all(
        room != ("campus", str(campus.id))
        for rooms, message in published
        if message["event_type"] == "pickup.completed"
        for room in rooms
    )
    record = db.scalar(select(PickupRecord).where(PickupRecord.order_id == order.id))
    assert record is not None
    assert record.otp_code not in str(pickup_event)
    assert record.qr_token not in str(pickup_event)


def test_student_restaurant_operations_pickup_workflow(
    client,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    campus, restaurant, student, ops, restaurant_user = create_environment(db)
    item = create_menu_item(db, restaurant, "Campus Meal", "12.00")
    slot = create_active_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        starts_at=datetime.now(UTC) - timedelta(minutes=1),
        duration_minutes=45,
    )

    order_response = client.post(
        "/api/v1/orders",
        json={
            "slot_id": slot.id,
            "items": [{"menu_item_id": item.id, "quantity": 1}],
        },
        headers=auth_headers(student),
    )
    assert order_response.status_code == 201, order_response.text
    order_id = order_response.json()["id"]

    monkeypatch.setattr(
        "app.services.payment_service.simulate_payment_outcome",
        lambda _: True,
    )
    payment_response = client.post(
        f"/api/v1/orders/{order_id}/payments",
        headers={
            **auth_headers(student),
            "Idempotency-Key": str(uuid4()),
        },
    )
    assert payment_response.status_code == 200, payment_response.text
    assert payment_response.json()["order"]["payment_status"] == "PAID"

    slot.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    batch = finalize_batch(db, slot_id=slot.id, now=datetime.now(UTC))
    assert batch is not None
    batch_id = batch.id

    accepted = client.post(
        f"/api/v1/restaurant/batches/{batch_id}/accept",
        headers=auth_headers(restaurant_user),
    )
    assert accepted.status_code == 200, accepted.text
    preparing = client.patch(
        f"/api/v1/restaurant/batches/{batch_id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(restaurant_user),
    )
    assert preparing.status_code == 200, preparing.text
    ready = client.post(
        f"/api/v1/restaurant/batches/{batch_id}/ready",
        headers=auth_headers(restaurant_user),
    )
    assert ready.status_code == 200, ready.text
    assert ready.json()["status"] == "READY"

    assignment = client.post(
        f"/api/v1/operations/batches/{batch_id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    assert assignment.status_code == 201, assignment.text
    dispatch = client.post(
        f"/api/v1/operations/batches/{batch_id}/dispatch",
        headers=auth_headers(ops),
    )
    assert dispatch.status_code == 200, dispatch.text
    arrival = client.post(
        f"/api/v1/operations/batches/{batch_id}/arrival",
        headers=auth_headers(ops),
    )
    assert arrival.status_code == 200, arrival.text

    pickup_record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order_id)
    )
    assert pickup_record is not None
    collected = client.post(
        f"/api/v1/operations/orders/{order_id}/pickup/verify",
        json={"otp_code": pickup_record.otp_code},
        headers=auth_headers(ops),
    )
    assert collected.status_code == 200, collected.text

    db.expire_all()
    assert db.get(Order, order_id).status == OrderStatus.COLLECTED
    assert db.get(DeliveryBatch, batch_id).status == BatchStatus.COMPLETED


def test_verify_pickup_wrong_credential(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )

    db.expire_all()
    record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    )
    assert record is not None

    response = client.post(
        f"/api/v1/operations/orders/{order.id}/pickup/verify",
        json={"otp_code": "WRONG"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 403, response.text


def test_verify_pickup_before_arrival(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)

    record = PickupRecord(
        order_id=order.id,
        otp_code="ABCD1234",
        qr_token="qr-token-value",
        is_collected=False,
    )
    db.add(record)
    db.commit()

    response = client.post(
        f"/api/v1/operations/orders/{order.id}/pickup/verify",
        json={"otp_code": "ABCD1234"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 409, response.text


def test_assignment_status_transition(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )

    dispatch_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert dispatch_response.status_code == 200, dispatch_response.text

    invalid_payload_response = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "COMPLETED"},
        headers=auth_headers(ops),
    )
    assert invalid_payload_response.status_code == 422, invalid_payload_response.text

    response = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "IN_TRANSIT"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "IN_TRANSIT"


def test_invalid_assignment_status_transition(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )

    response = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "IN_TRANSIT"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 409, response.text


@pytest.mark.parametrize(
    "requested_status",
    [AssignmentStatus.PICKED_UP, AssignmentStatus.ARRIVED],
)
def test_assignment_service_rejects_dedicated_lifecycle_transitions(
    client, db: Session, requested_status: AssignmentStatus
) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 201, response.text

    with pytest.raises(DomainError, match="Use the dispatch and arrival actions"):
        update_assignment_status(
            db, batch_id=batch.id, status=requested_status
        )

    db.rollback()
    db.refresh(batch)
    db.refresh(order)
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert batch.status == BatchStatus.ASSIGNED
    assert assignment is not None
    assert assignment.status == AssignmentStatus.ASSIGNED
    assert order.status == OrderStatus.READY


def test_pickup_completion_waits_for_every_batch_member(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    second_student = User(
        email="second.student@test.local",
        full_name="Second Student",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(second_student)
    db.commit()
    batch, _ = create_ready_batch(
        db, campus, restaurant, student, additional_students=[second_student]
    )
    orders = list(
        db.scalars(select(Order).where(Order.batch_id == batch.id).order_by(Order.id))
    )
    assert len(orders) == 2

    headers = auth_headers(ops)
    assert client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=headers,
    ).status_code == 201
    assert client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch", headers=headers
    ).status_code == 200
    assert client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival", headers=headers
    ).status_code == 200

    pickup_records = {
        record.order_id: record
        for record in db.scalars(
            select(PickupRecord).where(PickupRecord.order_id.in_([o.id for o in orders]))
        )
    }
    for index, order in enumerate(orders):
        response = client.post(
            f"/api/v1/operations/orders/{order.id}/pickup/verify",
            json={"otp_code": pickup_records[order.id].otp_code},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        db.expire_all()
        if index == 0:
            assert db.get(DeliveryBatch, batch.id).status == BatchStatus.ARRIVED
            assignment = db.scalar(
                select(DeliveryAssignment).where(
                    DeliveryAssignment.batch_id == batch.id
                )
            )
            assert assignment.status == AssignmentStatus.ARRIVED

    db.expire_all()
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.COMPLETED
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment.status == AssignmentStatus.COMPLETED


def test_pickup_and_batch_completion_roll_back_together(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    headers = auth_headers(ops)
    published = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=headers,
    )
    client.post(f"/api/v1/operations/batches/{batch.id}/dispatch", headers=headers)
    client.post(f"/api/v1/operations/batches/{batch.id}/arrival", headers=headers)
    db.expire_all()
    record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    )
    assert record is not None
    published.clear()

    def fail_when_completing_assignment(session, _flush_context, _instances) -> None:
        if session is db and any(
            isinstance(entity, DeliveryAssignment)
            and entity.status == AssignmentStatus.COMPLETED
            for entity in session.dirty
        ):
            raise RuntimeError("simulated completion write failure")

    event.listen(Session, "before_flush", fail_when_completing_assignment)
    try:
        with pytest.raises(RuntimeError, match="simulated completion write failure"):
            client.post(
                f"/api/v1/operations/orders/{order.id}/pickup/verify",
                json={"otp_code": record.otp_code},
                headers=headers,
            )
    finally:
        event.remove(Session, "before_flush", fail_when_completing_assignment)
        db.rollback()

    db.expire_all()
    assert db.get(Order, order.id).status == OrderStatus.ARRIVED
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.ARRIVED
    assert db.get(PickupRecord, record.id).is_collected is False
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment.status == AssignmentStatus.ARRIVED
    assert published == []


def test_operations_events_published_after_commit(client, db: Session, monkeypatch) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    published = []
    committed_statuses = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))
        db.expire_all()
        committed_statuses.append(
            (message["event_type"], db.get(DeliveryBatch, batch.id).status)
        )

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )

    assert response.status_code == 201, response.text
    event_types = [message["event_type"] for _, message in published]
    assert "delivery.assigned" in event_types
    rooms = {room for room_list, _ in published for room in room_list}
    assert ("batch", str(batch.id)) in rooms
    assert ("role", "OPERATIONS") in rooms
    assert committed_statuses
    assert all(status == BatchStatus.ASSIGNED for _, status in committed_statuses)
    assigned_event = next(
        message for _, message in published
        if message["event_type"] == "delivery.assigned"
    )
    assert "partner_name" not in assigned_event["payload"]
    assert "partner_phone" not in assigned_event["payload"]

    published.clear()
    committed_statuses.clear()
    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    dispatch_event = next(
        message for _, message in published
        if message["event_type"] == "delivery.dispatched"
    )
    assert dispatch_event["entity_id"] == str(batch.id)
    assert "partner_phone" not in str(dispatch_event["payload"])
    assert committed_statuses
    assert all(status == BatchStatus.DISPATCHED for _, status in committed_statuses)

    published.clear()
    committed_statuses.clear()
    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    arrival_event = next(
        message for _, message in published
        if message["event_type"] == "delivery.arrived"
    )
    assert arrival_event["entity_id"] == str(batch.id)
    assert "otp_code" not in str(arrival_event["payload"])
    assert "qr_token" not in str(arrival_event["payload"])
    assert committed_statuses
    assert all(status == BatchStatus.ARRIVED for _, status in committed_statuses)


def test_invalid_assignment_does_not_publish_event(client, db: Session, monkeypatch) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    batch.status = BatchStatus.PREPARING
    db.commit()
    published = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )

    assert response.status_code == 409
    assert published == []


def test_arrival_notifies_only_order_owner_without_pickup_credentials(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    published = []

    async def fake_broadcast(rooms, message):
        published.append((tuple(rooms), message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    assignment_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )
    assert assignment_response.status_code == 201
    dispatch_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert dispatch_response.status_code == 200
    arrival_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert arrival_response.status_code == 200

    available = [
        (rooms, message)
        for rooms, message in published
        if message["event_type"] == "pickup.available"
    ]
    assert len(available) == 1
    rooms, event = available[0]
    assert rooms == (("user", str(student.id)),)
    assert event["entity_id"] == str(order.id)
    assert event["payload"]["order_id"] == order.id
    assert "available_at" in event["payload"]
    assert "otp_code" not in event["payload"]
    assert "qr_token" not in event["payload"]

    db.expire_all()
    record = db.scalar(select(PickupRecord).where(PickupRecord.order_id == order.id))
    assert record is not None
    assert record.otp_code not in str(event)
    assert record.qr_token not in str(event)


def test_unauthenticated_operations_rejected(client, db: Session) -> None:
    create_environment(db)
    response = client.get("/api/v1/operations/overview")
    assert response.status_code == 401
    response = client.post("/api/v1/operations/batches/1/dispatch")
    assert response.status_code == 401


def test_automatic_fleet_allocation_selects_smallest_fit(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    campus.latitude = Decimal("12.971600")
    campus.longitude = Decimal("77.594600")
    restaurant.latitude = Decimal("12.972000")
    restaurant.longitude = Decimal("77.595000")
    db.commit()

    batch, _ = create_ready_batch(db, campus, restaurant, student)
    bike = FleetVehicle(
        code="TEST-BIKE",
        name="Test Bike",
        vehicle_type=VehicleType.BIKE,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=5,
        is_active=True,
        is_operational=True,
        is_available=True,
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
    )
    scooter = FleetVehicle(
        code="TEST-SCOOTER",
        name="Test Scooter",
        vehicle_type=VehicleType.SCOOTER,
        campus_id=campus.id,
        min_item_capacity=3,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=True,
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
    )
    db.add_all([bike, scooter])
    db.flush()
    partner = DeliveryPartner(
        name="Test Bike Partner",
        phone="+910000001111",
        campus_id=campus.id,
        vehicle_id=bike.id,
        is_active=True,
        is_approved=True,
        is_available=True,
    )
    db.add(partner)
    db.commit()

    tracking = allocate_ready_batch(db, batch.id)
    assert tracking.allocation_status == FleetAllocationStatus.PENDING
    assert tracking.vehicle_id == bike.id
    assert tracking.partner_id == partner.id
    assert tracking.item_count == 2
    assert tracking.route_progress == 0
    assert tracking.route_waypoints
    assert tracking.destination_latitude == campus.latitude
    assert tracking.destination_longitude == campus.longitude

    db.refresh(batch)
    assert batch.status == BatchStatus.READY
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment is None

    tracking = assign_proposed_fleet(db, batch.id)
    assert tracking.allocation_status == FleetAllocationStatus.ALLOCATED
    db.refresh(batch)
    assert batch.status == BatchStatus.ASSIGNED
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment is not None
    assert assignment.vehicle_id == bike.id
    assert assignment.partner_id == partner.id
    assert assignment.item_count == 2


def test_automatic_fleet_allocation_is_idempotent(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    campus.latitude = Decimal("12.971600")
    campus.longitude = Decimal("77.594600")
    restaurant.latitude = Decimal("12.972000")
    restaurant.longitude = Decimal("77.595000")
    db.commit()
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    vehicle = FleetVehicle(
        code="TEST-BIKE-IDEMPOTENT",
        name="Test Bike",
        vehicle_type=VehicleType.BIKE,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=5,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.flush()
    partner = DeliveryPartner(
        name="Test Partner",
        phone="+910000001112",
        campus_id=campus.id,
        vehicle_id=vehicle.id,
        is_active=True,
        is_approved=True,
        is_available=True,
    )
    db.add(partner)
    db.commit()

    first = allocate_ready_batch(db, batch.id)
    second = allocate_ready_batch(db, batch.id)
    assert first.id == second.id
    assert db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
    ).id == first.id
    assert db.scalars(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ).all().__len__() == 0

    assign_proposed_fleet(db, batch.id)
    assert db.scalars(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ).all().__len__() == 1


def test_automatic_fleet_allocation_failure_keeps_batch_ready(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    campus.latitude = Decimal("12.971600")
    campus.longitude = Decimal("77.594600")
    restaurant.latitude = Decimal("12.972000")
    restaurant.longitude = Decimal("77.595000")
    db.commit()
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    tracking = allocate_ready_batch(db, batch.id)
    assert tracking.allocation_status == FleetAllocationStatus.FAILED
    assert tracking.status == DeliveryTrackingStatus.ALLOCATION_FAILED
    assert tracking.allocation_reason
    db.refresh(batch)
    assert batch.status == BatchStatus.READY


def test_backend_tracking_reaches_configured_destination(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    campus.latitude = Decimal("12.971600")
    campus.longitude = Decimal("77.594600")
    restaurant.latitude = Decimal("12.972000")
    restaurant.longitude = Decimal("77.595000")
    db.commit()
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    vehicle = FleetVehicle(
        code="TEST-BIKE-TRACK",
        name="Test Bike",
        vehicle_type=VehicleType.BIKE,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=5,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.flush()
    partner = DeliveryPartner(
        name="Test Tracking Partner",
        phone="+910000001113",
        campus_id=campus.id,
        vehicle_id=vehicle.id,
        is_active=True,
        is_approved=True,
        is_available=True,
    )
    db.add(partner)
    db.commit()

    tracking = allocate_ready_batch(db, batch.id)
    tracking = assign_proposed_fleet(db, batch.id)
    tracking.status = DeliveryTrackingStatus.IN_TRANSIT
    db.commit()

    for _ in range(25):
        tracking = advance_tracking(db, batch.id)
        if tracking.status == DeliveryTrackingStatus.ARRIVED:
            break

    assert tracking.status == DeliveryTrackingStatus.ARRIVED
    assert tracking.route_progress == 100
    assert tracking.current_latitude == campus.latitude
    assert tracking.current_longitude == campus.longitude
