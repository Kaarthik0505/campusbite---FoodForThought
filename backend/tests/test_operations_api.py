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
    FleetClassConfig,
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
    VehicleType,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.operations_service import dispatch_batch, update_assignment_status
from app.services.fleet_service import (
    advance_tracking,
    assign_fleet_vehicle,
    get_fleet_manifest,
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


def assign_test_vehicle(client, db, batch, ops):
    config = db.scalar(
        select(FleetClassConfig).where(
            FleetClassConfig.vehicle_type == VehicleType.TWO_WHEELER
        )
    )
    if config is None:
        db.add(
            FleetClassConfig(
                vehicle_type=VehicleType.TWO_WHEELER,
                maximum_fleet_count=2,
                minimum_vehicle_capacity=1,
                maximum_vehicle_capacity=60,
            )
        )
        db.flush()
    vehicle = FleetVehicle(
        code=f"TEST-{uuid4().hex[:12]}",
        name="Test two-wheeler",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=batch.campus_id,
        min_item_capacity=1,
        max_item_capacity=60,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.commit()

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/allocation/assign",
        json={"vehicle_id": vehicle.id},
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    for _ in range(10):
        tracking = advance_tracking(db, batch.id)
    assert tracking.status == DeliveryTrackingStatus.AWAITING_PICKUP
    return response, vehicle


def advance_test_vehicle_to_campus(client, db, batch, ops):
    response = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "IN_TRANSIT"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    for _ in range(10):
        tracking = advance_tracking(db, batch.id)
    assert tracking.status == DeliveryTrackingStatus.ARRIVED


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
    _, vehicle = assign_test_vehicle(client, db, batch, ops)
    batch.status = BatchStatus.PREPARING
    db.add(batch)
    db.commit()

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/allocation/assign",
        json={"vehicle_id": vehicle.id},
        headers=auth_headers(ops),
    )
    assert response.status_code == 409, response.text


def test_explicit_vehicle_assignment_moves_batch_to_assigned(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)

    response, vehicle = assign_test_vehicle(client, db, batch, ops)
    body = response.json()
    assert body["vehicle_id"] == vehicle.id
    assert body["status"] == "PARTNER_ASSIGNED"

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

    assign_test_vehicle(client, db, batch, ops)

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "DISPATCHED"

    db.expire_all()
    assert db.get(Order, order.id).status == OrderStatus.DISPATCHED

    advance_test_vehicle_to_campus(client, db, batch, ops)
    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ARRIVED"

    db.expire_all()
    assert db.get(Order, order.id).status == OrderStatus.ARRIVED


def test_arrival_is_rejected_until_simulated_route_reaches_campus(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    assign_test_vehicle(client, db, batch, ops)
    assert client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    ).status_code == 200

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert response.status_code == 409
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.DISPATCHED
    assert db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    ) is None

    advance_test_vehicle_to_campus(client, db, batch, ops)
    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text


def test_arrival_creates_pickup_credential(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)

    assign_test_vehicle(client, db, batch, ops)
    client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    advance_test_vehicle_to_campus(client, db, batch, ops)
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

    assign_test_vehicle(client, db, batch, ops)
    client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    advance_test_vehicle_to_campus(client, db, batch, ops)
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

    assignment, _ = assign_test_vehicle(client, db, batch, ops)
    assert assignment.status_code == 200
    dispatch = client.post(
        f"/api/v1/operations/batches/{batch_id}/dispatch",
        headers=auth_headers(ops),
    )
    assert dispatch.status_code == 200, dispatch.text
    advance_test_vehicle_to_campus(client, db, batch, ops)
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

    assign_test_vehicle(client, db, batch, ops)
    client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    advance_test_vehicle_to_campus(client, db, batch, ops)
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

    assign_test_vehicle(client, db, batch, ops)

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

    assign_test_vehicle(client, db, batch, ops)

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
    assign_test_vehicle(client, db, batch, ops)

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
    assign_test_vehicle(client, db, batch, ops)
    assert client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch", headers=headers
    ).status_code == 200
    advance_test_vehicle_to_campus(client, db, batch, ops)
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

    assign_test_vehicle(client, db, batch, ops)
    client.post(f"/api/v1/operations/batches/{batch.id}/dispatch", headers=headers)
    advance_test_vehicle_to_campus(client, db, batch, ops)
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

    response, _ = assign_test_vehicle(client, db, batch, ops)
    assert response.status_code == 200
    event_types = [message["event_type"] for _, message in published]
    assert "delivery.assigned" in event_types
    assert "fleet.allocated" in event_types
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
    advance_test_vehicle_to_campus(client, db, batch, ops)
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
        f"/api/v1/operations/batches/{batch.id}/allocation/assign",
        json={"vehicle_id": 1},
        headers=auth_headers(ops),
    )

    assert response.status_code == 409
    assert published == []


def test_fleet_progress_event_is_published_after_tracking_commit(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=1,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=10,
        )
    )
    vehicle = FleetVehicle(
        code="TEST-PROGRESS-EVENT",
        name="Progress vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.commit()
    assign_fleet_vehicle(db, batch_id=batch.id, vehicle_id=vehicle.id)

    published = []
    persisted_states = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))
        db.expire_all()
        persisted = db.scalar(
            select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
        )
        persisted_states.append(
            (message["event_type"], persisted.route_milestone.value, persisted.route_progress)
        )

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)
    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/tracking/advance",
        headers=auth_headers(ops),
    )

    assert response.status_code == 200, response.text
    progress_event = next(
        message for _, message in published if message["event_type"] == "fleet.progress"
    )
    assert progress_event["payload"]["route_milestone"] == response.json()["route_milestone"]
    assert progress_event["payload"]["route_progress"] == response.json()["route_progress"]
    assert persisted_states
    assert all(
        milestone == response.json()["route_milestone"]
        and progress == response.json()["route_progress"]
        for _, milestone, progress in persisted_states
    )


def test_arrival_notifies_only_order_owner_without_pickup_credentials(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    published = []

    async def fake_broadcast(rooms, message):
        published.append((tuple(rooms), message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    assignment_response, _ = assign_test_vehicle(client, db, batch, ops)
    assert assignment_response.status_code == 200
    dispatch_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert dispatch_response.status_code == 200
    advance_test_vehicle_to_campus(client, db, batch, ops)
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


def test_empty_batch_manifest_cannot_be_assigned(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    item = db.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
    item.rejected_at = datetime.now(UTC)
    item.rejection_reason = "Unavailable"
    db.commit()

    manifest_response = client.get(
        f"/api/v1/operations/batches/{batch.id}/fleet-manifest",
        headers=auth_headers(ops),
    )
    assert manifest_response.status_code == 200, manifest_response.text
    assert manifest_response.json()["used_capacity"] == 0
    assert manifest_response.json()["order_count"] == 0
    assert manifest_response.json()["recommendation_reason"] == (
        "No fulfillable paid items remain in this batch"
    )
    assignment_response = client.post(
        f"/api/v1/operations/batches/{batch.id}/allocation/assign",
        json={"vehicle_id": 1},
        headers=auth_headers(ops),
    )
    assert assignment_response.status_code == 409
    assert assignment_response.json()["detail"] == (
        "No fulfillable paid items remain in this batch"
    )
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.READY
    assert db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
    ) is None
    assert db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ) is None


def test_mixed_batch_manifest_uses_only_active_item_snapshots(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    rejected_item = db.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
    rejected_item.rejected_at = datetime.now(UTC)
    rejected_item.rejection_reason = "Unavailable"
    active_menu_item = create_menu_item(db, restaurant, "Active item", "5.00")
    db.add(
        OrderItem(
            order_id=order.id,
            menu_item_id=active_menu_item.id,
            menu_item_name=active_menu_item.name,
            quantity=3,
            load_units_snapshot=2,
            unit_price=Decimal("5.00"),
            line_total=Decimal("15.00"),
        )
    )
    db.commit()

    manifest = get_fleet_manifest(db, batch.id)
    assert manifest["used_capacity"] == 6
    assert manifest["item_count"] == 3
    assert manifest["order_count"] == 1
    items = manifest["orders"][0]["items"]
    assert [item["fulfillable"] for item in items] == [False, True]
    assert [item["total_load"] for item in items] == [0, 6]


def test_fleet_manifest_recommends_smallest_compatible_vehicle(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    campus.latitude = Decimal("12.971600")
    campus.longitude = Decimal("77.594600")
    restaurant.latitude = Decimal("12.972000")
    restaurant.longitude = Decimal("77.595000")
    db.commit()

    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=2,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=10,
        )
    )
    small = FleetVehicle(
        code="TEST-SMALL",
        name="Test small vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=2,
        is_active=True,
        is_operational=True,
        is_available=True,
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
    )
    large = FleetVehicle(
        code="TEST-LARGE",
        name="Test large vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=2,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=True,
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
    )
    too_small = FleetVehicle(
        code="TEST-TOO-SMALL",
        name="Test too-small vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=1,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add_all([small, large, too_small])
    db.commit()

    manifest = get_fleet_manifest(db, batch.id)
    assert manifest["used_capacity"] == 2
    assert manifest["item_count"] == 2
    assert manifest["recommended_vehicle_id"] == small.id
    assert manifest["available_vehicles"][0]["remaining_capacity"] == 0
    assert [vehicle["id"] for vehicle in manifest["available_vehicles"]] == [
        small.id,
        large.id,
    ]
    assert manifest["route_waypoints"]

    db.refresh(batch)
    assert batch.status == BatchStatus.READY
    assert db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ) is None
    assert db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
    ) is None


def test_fleet_configuration_api_persists_limits_load_and_inventory(
    client, db: Session
) -> None:
    campus, restaurant, _, ops, _ = create_environment(db)
    class_response = client.post(
        "/api/v1/operations/fleet/classes",
        json={
            "vehicle_type": "TWO_WHEELER",
            "maximum_fleet_count": 1,
            "minimum_vehicle_capacity": 1,
            "maximum_vehicle_capacity": 8,
        },
        headers=auth_headers(ops),
    )
    assert class_response.status_code == 201, class_response.text

    vehicle_response = client.post(
        "/api/v1/operations/fleet/vehicles",
        json={
            "code": "CONFIGURED-VEHICLE",
            "name": "Configured vehicle",
            "vehicle_type": "TWO_WHEELER",
            "campus_id": campus.id,
            "min_item_capacity": 1,
            "max_item_capacity": 8,
        },
        headers=auth_headers(ops),
    )
    assert vehicle_response.status_code == 201, vehicle_response.text

    menu_item = create_menu_item(db, restaurant, "Configured item", "8.00")
    load_response = client.patch(
        f"/api/v1/operations/menu-items/{menu_item.id}/load",
        json={"load_units": 4},
        headers=auth_headers(ops),
    )
    assert load_response.status_code == 200, load_response.text

    db.expire_all()
    persisted_vehicle = db.get(FleetVehicle, vehicle_response.json()["id"])
    persisted_item = db.get(MenuItem, menu_item.id)
    assert persisted_vehicle is not None
    assert persisted_vehicle.max_item_capacity == 8
    assert persisted_item is not None
    assert persisted_item.load_units == 4
    class_rows = client.get(
        "/api/v1/operations/fleet/classes",
        headers=auth_headers(ops),
    )
    assert class_rows.status_code == 200, class_rows.text
    assert class_rows.json()[0]["maximum_fleet_count"] == 1
    assert class_rows.json()[0]["active_vehicle_count"] == 1
    assert class_rows.json()[0]["available_vehicle_count"] == 1

    over_limit_response = client.post(
        "/api/v1/operations/fleet/vehicles",
        json={
            "code": "OVER-LIMIT-VEHICLE",
            "name": "Over limit vehicle",
            "vehicle_type": "TWO_WHEELER",
            "campus_id": campus.id,
            "min_item_capacity": 1,
            "max_item_capacity": 8,
        },
        headers=auth_headers(ops),
    )
    assert over_limit_response.status_code == 409


def test_fleet_configuration_rejects_invalid_values_and_non_operations_users(
    client, db: Session
) -> None:
    _, _, student, ops, _ = create_environment(db)
    invalid_count = client.post(
        "/api/v1/operations/fleet/classes",
        json={
            "vehicle_type": "TWO_WHEELER",
            "maximum_fleet_count": -1,
            "minimum_vehicle_capacity": 1,
            "maximum_vehicle_capacity": 8,
        },
        headers=auth_headers(ops),
    )
    invalid_range = client.post(
        "/api/v1/operations/fleet/classes",
        json={
            "vehicle_type": "MINI_TRUCK",
            "maximum_fleet_count": 2,
            "minimum_vehicle_capacity": 9,
            "maximum_vehicle_capacity": 8,
        },
        headers=auth_headers(ops),
    )
    unauthorized = client.get(
        "/api/v1/operations/fleet/classes",
        headers=auth_headers(student),
    )
    assert invalid_count.status_code == 422
    assert invalid_range.status_code == 422
    assert unauthorized.status_code == 403


def test_fleet_manifest_excludes_unbatched_orders_and_private_data(
    client, db: Session
) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)
    menu_item = db.scalar(
        select(MenuItem).where(MenuItem.restaurant_id == restaurant.id)
    )
    other_student = User(
        email="other-student@test.local",
        full_name="Other Student",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(other_student)
    db.commit()
    create_order(
        db,
        db.get(Slot, order.slot_id),
        other_student,
        restaurant,
        [(menu_item, 5)],
    )
    db.add(
        PickupRecord(
            order_id=order.id,
            otp_code="SECRETOTP",
            qr_token="SECRETQR",
            is_collected=False,
        )
    )
    db.commit()

    response = client.get(
        f"/api/v1/operations/batches/{batch.id}/fleet-manifest",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    manifest = response.json()
    assert manifest["order_count"] == 1
    assert manifest["item_count"] == 2
    assert [row["order_id"] for row in manifest["orders"]] == [order.id]
    serialized = response.text
    assert "other-student@test.local" not in serialized
    assert "SECRETOTP" not in serialized
    assert "SECRETQR" not in serialized
    assert "partner_phone" not in serialized


def test_fleet_manifest_reports_over_capacity_without_mutating_batch(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=1,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=1,
        )
    )
    db.add(
        FleetVehicle(
            code="TEST-OVER-CAPACITY",
            name="Too-small vehicle",
            vehicle_type=VehicleType.TWO_WHEELER,
            campus_id=campus.id,
            min_item_capacity=1,
            max_item_capacity=1,
            is_active=True,
            is_operational=True,
            is_available=True,
        )
    )
    db.commit()

    manifest = get_fleet_manifest(db, batch.id)
    assert manifest["used_capacity"] == 2
    assert manifest["available_vehicles"] == []
    assert manifest["recommendation_reason"] == (
        "No configured vehicle can carry this batch's required load"
    )
    db.refresh(batch)
    assert batch.status == BatchStatus.READY
    assert db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ) is None
    assert db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
    ) is None


def test_fleet_assignment_does_not_assign_a_delivery_partner(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=1,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=10,
        )
    )
    vehicle = FleetVehicle(
        code="TEST-VEHICLE-ONLY",
        name="Vehicle-only allocation",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.flush()
    partner = DeliveryPartner(
        name="Legacy partner",
        phone="+10000000000",
        campus_id=campus.id,
        vehicle_id=vehicle.id,
        is_active=True,
        is_approved=True,
        is_available=True,
    )
    db.add(partner)
    db.commit()

    tracking = assign_fleet_vehicle(db, batch_id=batch.id, vehicle_id=vehicle.id)
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment is not None
    assert tracking.partner_id is None
    assert assignment.partner_id is None
    assert partner.is_available is True


def test_explicit_fleet_assignment_is_idempotent_and_reserves_vehicle(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=1,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=10,
        )
    )
    vehicle = FleetVehicle(
        code="TEST-TWO-WHEELER-IDEMPOTENT",
        name="Test two-wheeler",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.commit()

    first = assign_fleet_vehicle(db, batch_id=batch.id, vehicle_id=vehicle.id)
    second = assign_fleet_vehicle(db, batch_id=batch.id, vehicle_id=vehicle.id)
    assert first.id == second.id
    assert second.vehicle_id == vehicle.id
    assert db.get(FleetVehicle, vehicle.id).is_available is False
    assert db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ).vehicle_id == vehicle.id
    assert db.scalars(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    ).all().__len__() == 1


def test_fleet_assignment_rejects_empty_or_unavailable_manifest(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=1,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=10,
        )
    )
    vehicle = FleetVehicle(
        code="TEST-UNAVAILABLE",
        name="Unavailable vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=False,
    )
    db.add(vehicle)
    db.commit()

    manifest = get_fleet_manifest(db, batch.id)
    assert manifest["available_vehicles"] == []
    assert manifest["recommendation_reason"] == "No compatible vehicle is currently available"
    with pytest.raises(DomainError, match="unavailable or no longer fits"):
        assign_fleet_vehicle(db, batch_id=batch.id, vehicle_id=vehicle.id)
    db.refresh(batch)
    assert batch.status == BatchStatus.READY
    assert db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
    ) is None


def test_fleet_route_requires_restaurant_pickup_then_releases_at_campus(db: Session) -> None:
    campus, restaurant, student, _, _ = create_environment(db)
    campus.latitude = Decimal("12.971600")
    campus.longitude = Decimal("77.594600")
    campus.operation_hub_latitude = Decimal("12.965000")
    campus.operation_hub_longitude = Decimal("77.588000")
    restaurant.latitude = Decimal("12.972000")
    restaurant.longitude = Decimal("77.595000")
    db.commit()
    batch, _ = create_ready_batch(db, campus, restaurant, student)
    db.add(
        FleetClassConfig(
            vehicle_type=VehicleType.TWO_WHEELER,
            maximum_fleet_count=1,
            minimum_vehicle_capacity=1,
            maximum_vehicle_capacity=10,
        )
    )
    vehicle = FleetVehicle(
        code="TEST-ROUTE",
        name="Route vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=5,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add(vehicle)
    db.commit()

    tracking = assign_fleet_vehicle(db, batch_id=batch.id, vehicle_id=vehicle.id)

    for _ in range(10):
        tracking = advance_tracking(db, batch.id)
    assert tracking.status == DeliveryTrackingStatus.AWAITING_PICKUP
    assert tracking.route_milestone.value == "AT_RESTAURANT"

    batch = db.get(DeliveryBatch, batch.id)
    dispatch_batch(db, batch_id=batch.id)
    update_assignment_status(
        db, batch_id=batch.id, status=AssignmentStatus.IN_TRANSIT
    )
    for _ in range(10):
        tracking = advance_tracking(db, batch.id)

    assert tracking.status == DeliveryTrackingStatus.ARRIVED
    assert tracking.route_progress == 100
    assert tracking.current_latitude == campus.latitude
    assert tracking.current_longitude == campus.longitude
    assert db.get(FleetVehicle, vehicle.id).is_available is True


def test_fleet_journey_stays_consistent_across_operations_restaurant_and_student_apis(
    client, db: Session
) -> None:
    campus, restaurant, student, ops, restaurant_user = create_environment(db)
    batch, order = create_ready_batch(db, campus, restaurant, student)

    assignment_response, _ = assign_test_vehicle(client, db, batch, ops)
    assert assignment_response.json()["partner_id"] is None

    operations_detail = client.get(
        f"/api/v1/operations/batches/{batch.id}",
        headers=auth_headers(ops),
    )
    restaurant_detail = client.get(
        f"/api/v1/restaurant/batches/{batch.id}",
        headers=auth_headers(restaurant_user),
    )
    student_order = client.get(
        f"/api/v1/orders/{order.id}",
        headers=auth_headers(student),
    )
    assert operations_detail.status_code == 200, operations_detail.text
    assert restaurant_detail.status_code == 200, restaurant_detail.text
    assert student_order.status_code == 200, student_order.text
    assert operations_detail.json()["route_milestone"] == "AT_RESTAURANT"
    assert restaurant_detail.json()["route_milestone"] == "AT_RESTAURANT"
    assert student_order.json()["route_milestone"] == "AT_RESTAURANT"
    assert operations_detail.json()["vehicle_name"] == restaurant_detail.json()["vehicle_name"]

    dispatch = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert dispatch.status_code == 200, dispatch.text
    in_transit = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "IN_TRANSIT"},
        headers=auth_headers(ops),
    )
    assert in_transit.status_code == 200, in_transit.text
    for _ in range(10):
        tracking = advance_tracking(db, batch.id)
    assert tracking.status == DeliveryTrackingStatus.ARRIVED
    arrival = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert arrival.status_code == 200, arrival.text

    operations_arrival = client.get(
        f"/api/v1/operations/batches/{batch.id}",
        headers=auth_headers(ops),
    ).json()
    restaurant_arrival = client.get(
        f"/api/v1/restaurant/batches/{batch.id}",
        headers=auth_headers(restaurant_user),
    ).json()
    student_arrival = client.get(
        f"/api/v1/orders/{order.id}",
        headers=auth_headers(student),
    ).json()
    assert operations_arrival["route_milestone"] == "AT_CAMPUS"
    assert restaurant_arrival["route_milestone"] == "AT_CAMPUS"
    assert student_arrival["route_milestone"] == "AT_CAMPUS"
    assert operations_arrival["tracking_status"] == "ARRIVED"
    assert restaurant_arrival["tracking_status"] == "ARRIVED"
    assert student_arrival["fleet_status"] == "ARRIVED"

    pickup = client.get(
        f"/api/v1/orders/{order.id}/pickup",
        headers=auth_headers(student),
    )
    assert pickup.status_code == 200, pickup.text
    verification = client.post(
        f"/api/v1/operations/orders/{order.id}/pickup/verify",
        json={"otp_code": pickup.json()["otp_code"]},
        headers=auth_headers(ops),
    )
    assert verification.status_code == 200, verification.text
    assert verification.json()["is_collected"] is True
    db.expire_all()
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.COMPLETED
    assert client.get(
        f"/api/v1/orders/{order.id}",
        headers=auth_headers(student),
    ).json()["status"] == OrderStatus.COLLECTED
