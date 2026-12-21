from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.enums import (
    BatchStatus,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
    SlotStatus,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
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


def create_ready_batch(db, campus, restaurant, student):
    slot = create_slot(db, campus, restaurant, student)
    menu_item = create_menu_item(db, restaurant, "Paneer Tikka", "10.00")
    order = create_order(db, slot, student, restaurant, [(menu_item, 2)])
    batch = finalize_batch(
        db, slot_id=slot.id, now=slot.expires_at + timedelta(seconds=1)
    )
    assert batch is not None
    batch.status = BatchStatus.READY
    order.status = OrderStatus.READY
    db.add(batch)
    db.add(order)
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


def test_operations_events_published_after_commit(client, db: Session, monkeypatch) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    published = []
    committed_statuses = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))
        db.expire_all()
        committed_statuses.append(db.get(DeliveryBatch, batch.id).status)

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
    assert all(value == BatchStatus.ASSIGNED for value in committed_statuses)
    assigned_event = next(
        message for _, message in published
        if message["event_type"] == "delivery.assigned"
    )
    assert "partner_name" not in assigned_event["payload"]
    assert "partner_phone" not in assigned_event["payload"]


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
