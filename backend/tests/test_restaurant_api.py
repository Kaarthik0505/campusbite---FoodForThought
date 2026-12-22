import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import DomainError
from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryTracking, FleetVehicle
from app.models.enums import (
    BatchStatus,
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    FleetRouteMilestone,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
    SlotStatus,
    VehicleType,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.restaurant_batch_service import accept_batch, mark_preparing, mark_ready
from app.websocket import manager as websocket_manager


def create_environment(db: Session):
    campus = Campus(
        name="Campus A",
        code="CAMPUS-A",
        pickup_point_name="Campus A Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()

    restaurant_a = Restaurant(
        campus_id=campus.id,
        name="Restaurant A",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    restaurant_b = Restaurant(
        campus_id=campus.id,
        name="Restaurant B",
        cuisine_type="Italian",
        base_delivery_fee=Decimal("40.00"),
        is_active=True,
    )
    db.add_all([restaurant_a, restaurant_b])
    db.flush()

    restaurant_user_a = User(
        email="owner.a@test.local",
        full_name="Owner A",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
        restaurant_id=restaurant_a.id,
    )
    restaurant_user_b = User(
        email="owner.b@test.local",
        full_name="Owner B",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
        restaurant_id=restaurant_b.id,
    )
    unlinked_restaurant_user = User(
        email="owner.none@test.local",
        full_name="Owner Unlinked",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
    )
    student = User(
        email="student@test.local",
        full_name="Student One",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([restaurant_user_a, restaurant_user_b, unlinked_restaurant_user, student])
    db.flush()
    return campus, restaurant_a, restaurant_b, restaurant_user_a, restaurant_user_b, unlinked_restaurant_user, student


def auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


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


def create_slot(db: Session, campus: Campus, restaurant: Restaurant, creator: User) -> Slot:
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


def add_payment_attempt(db: Session, order: Order) -> None:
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


def create_order(
    db: Session,
    slot: Slot,
    student: User,
    restaurant: Restaurant,
    items: list[tuple[MenuItem, int]],
    *,
    status: OrderStatus = OrderStatus.CONFIRMED,
    payment_status: PaymentStatus = PaymentStatus.PAID,
) -> Order:
    subtotal = sum(
        (item.price * quantity for item, quantity in items), Decimal("0.00")
    )
    order = Order(
        slot_id=slot.id,
        user_id=student.id,
        restaurant_id=restaurant.id,
        campus_id=slot.campus_id,
        status=status,
        payment_status=payment_status,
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
    if payment_status == PaymentStatus.PAID:
        add_payment_attempt(db, order)
    db.commit()
    return order


def finalize(db: Session, slot: Slot) -> DeliveryBatch:
    batch = finalize_batch(db, slot_id=slot.id, now=slot.expires_at + timedelta(seconds=1))
    assert batch is not None
    return batch


def create_batch(
    db: Session,
    campus: Campus,
    restaurant: Restaurant,
    student: User,
    items: dict[str, int],
) -> tuple[DeliveryBatch, list[Order]]:
    slot = create_slot(db, campus, restaurant, student)
    orders = []
    for name, quantity in items.items():
        menu_item = create_menu_item(db, restaurant, name, "10.00")
        orders.append(create_order(db, slot, student, restaurant, [(menu_item, quantity)]))
    batch = finalize(db, slot)
    return batch, orders


def test_overview_requires_restaurant_role(client, db: Session) -> None:
    env = create_environment(db)
    student = env[6]
    response = client.get("/api/v1/restaurant/overview", headers=auth_headers(student))
    assert response.status_code == 403


def test_overview_requires_linked_restaurant(client, db: Session) -> None:
    env = create_environment(db)
    unlinked = env[5]
    response = client.get("/api/v1/restaurant/overview", headers=auth_headers(unlinked))
    assert response.status_code == 403


def test_overview_returns_status_counts(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 2})

    response = client.get("/api/v1/restaurant/overview", headers=auth_headers(user_a))

    assert response.status_code == 200
    body = response.json()
    assert body["restaurant"]["id"] == restaurant_a.id
    assert body["status_counts"]["SUBMITTED"] == 1
    assert body["pending_decisions"] == 1


def test_batch_queue_is_scoped_to_own_restaurant(client, db: Session) -> None:
    campus, restaurant_a, restaurant_b, user_a, user_b, _, student = create_environment(db)
    create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})
    create_batch(db, campus, restaurant_b, student, {"Margherita": 1})

    response_a = client.get("/api/v1/restaurant/batches", headers=auth_headers(user_a))
    response_b = client.get("/api/v1/restaurant/batches", headers=auth_headers(user_b))

    assert response_a.status_code == 200
    assert response_b.status_code == 200
    batch_ids_a = [item["restaurant_id"] for item in response_a.json()["items"]]
    batch_ids_b = [item["restaurant_id"] for item in response_b.json()["items"]]
    assert set(batch_ids_a) == {restaurant_a.id}
    assert set(batch_ids_b) == {restaurant_b.id}
    assert response_a.json()["items"][0]["order_count"] == 1
    assert response_a.json()["items"][0]["item_count"] == 1


def test_batch_queue_status_filter_and_pagination(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    for _ in range(3):
        create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    filtered = client.get(
        "/api/v1/restaurant/batches?status=SUBMITTED&page=1&page_size=2",
        headers=auth_headers(user_a),
    )
    accepted = client.get(
        "/api/v1/restaurant/batches?status=ACCEPTED",
        headers=auth_headers(user_a),
    )

    assert filtered.status_code == 200
    assert filtered.json()["total"] == 3
    assert len(filtered.json()["items"]) == 2
    assert accepted.json()["total"] == 0
    assert accepted.json()["items"] == []


def test_batch_queue_hides_created_batches(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})
    batch.status = BatchStatus.CREATED
    db.add(batch)
    db.commit()

    unfiltered = client.get("/api/v1/restaurant/batches", headers=auth_headers(user_a))
    created_filter = client.get(
        "/api/v1/restaurant/batches?status=CREATED", headers=auth_headers(user_a)
    )

    assert unfiltered.status_code == 200
    assert unfiltered.json()["total"] == 0
    assert unfiltered.json()["items"] == []
    assert created_filter.status_code == 200
    assert created_filter.json()["total"] == 0


def test_batch_detail_hides_other_restaurants_batch(client, db: Session) -> None:
    campus, restaurant_a, restaurant_b, user_a, user_b, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    response = client.get(
        f"/api/v1/restaurant/batches/{batch.id}", headers=auth_headers(user_b)
    )

    assert response.status_code == 404


def test_batch_detail_aggregates_quantities(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    menu_item = create_menu_item(db, restaurant_a, "Paneer Tikka", "12.50")
    slot = create_slot(db, campus, restaurant_a, student)
    other_student = User(
        email="student2@test.local",
        full_name="Student Two",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(other_student)
    db.commit()
    create_order(db, slot, student, restaurant_a, [(menu_item, 2)])
    create_order(db, slot, other_student, restaurant_a, [(menu_item, 3)])
    batch = finalize(db, slot)

    response = client.get(
        f"/api/v1/restaurant/batches/{batch.id}", headers=auth_headers(user_a)
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["orders"]) == 2
    order = body["orders"][0]
    assert order["direct_item_tax_total"] == "0.00"
    assert order["shared_item_charge_amount"] == "0.00"
    assert order["delivery_fee"] == "0.00"
    assert order["platform_fee"] == "0.00"
    assert body["preparation_items"] == [
        {
            "menu_item_id": menu_item.id,
            "name": "Paneer Tikka",
            "quantity": 5,
        }
    ]
    assert "password" not in response.text.lower()


def test_batch_detail_includes_synchronized_fleet_capacity_and_route(
    client, db: Session
) -> None:
    campus, restaurant, _, user, _, _, student = create_environment(db)
    menu_item = create_menu_item(db, restaurant, "Fleet item", "10.00")
    slot = create_slot(db, campus, restaurant, student)
    create_order(db, slot, student, restaurant, [(menu_item, 2)])
    batch = finalize(db, slot)
    batch.status = BatchStatus.ASSIGNED
    vehicle = FleetVehicle(
        code=f"RESTAURANT-V-{uuid4().hex[:8]}",
        name="Campus two-wheeler",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=campus.id,
        min_item_capacity=1,
        max_item_capacity=8,
        is_active=True,
        is_operational=True,
        is_available=False,
    )
    db.add(vehicle)
    db.flush()
    db.add(
        DeliveryTracking(
            batch_id=batch.id,
            vehicle_id=vehicle.id,
            status=DeliveryTrackingStatus.PARTNER_ASSIGNED,
            allocation_status=FleetAllocationStatus.ALLOCATED,
            item_count=2,
            order_count=1,
            used_capacity=4,
            remaining_capacity=4,
            route_progress=25,
            route_milestone=FleetRouteMilestone.HUB_TO_RESTAURANT,
            route_is_schematic=True,
        )
    )
    db.commit()

    response = client.get(
        f"/api/v1/restaurant/batches/{batch.id}", headers=auth_headers(user)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["vehicle_name"] == "Campus two-wheeler"
    assert body["vehicle_type"] == "TWO_WHEELER"
    assert body["vehicle_capacity"] == "1-8"
    assert body["used_capacity"] == 4
    assert body["remaining_capacity"] == 4
    assert body["route_progress"] == 25
    assert body["route_milestone"] == "HUB_TO_RESTAURANT"
    assert body["route_is_schematic"] is True


def test_batch_detail_uses_permanent_membership_only(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    menu_item = create_menu_item(db, restaurant_a, "Paneer Tikka", "12.50")
    slot = create_slot(db, campus, restaurant_a, student)
    other_student = User(
        email="student2@test.local",
        full_name="Student Two",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(other_student)
    db.commit()
    paid_order = create_order(db, slot, student, restaurant_a, [(menu_item, 2)])
    create_order(
        db,
        slot,
        other_student,
        restaurant_a,
        [(menu_item, 3)],
        status=OrderStatus.PENDING_PAYMENT,
        payment_status=PaymentStatus.PENDING,
    )
    batch = finalize(db, slot)

    response = client.get(
        f"/api/v1/restaurant/batches/{batch.id}", headers=auth_headers(user_a)
    )

    assert response.status_code == 200
    body = response.json()
    assert [order["id"] for order in body["orders"]] == [paid_order.id]
    assert body["preparation_items"] == [
        {
            "menu_item_id": menu_item.id,
            "name": "Paneer Tikka",
            "quantity": 2,
        }
    ]


def test_accept_then_repeat_accept_conflict_and_preparation(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    accepted = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a)
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "ACCEPTED"

    repeat = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a)
    )
    assert repeat.status_code == 409

    prepared = client.patch(
        f"/api/v1/restaurant/batches/{batch.id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(user_a),
    )
    assert prepared.status_code == 200
    assert prepared.json()["status"] == "PREPARING"
    assert all(
        order["status"] == "PREPARING" for order in prepared.json()["orders"]
    )


@pytest.mark.skipif(
    not os.getenv("CAMPUSBITE_TEST_DATABASE_URL"),
    reason="concurrent batch locking requires PostgreSQL",
)
def test_concurrent_acknowledgements_of_empty_batch_remain_blocked(db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, orders = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})
    order = orders[0]
    order.status = OrderStatus.CANCELLED
    order.payment_status = PaymentStatus.REFUNDED
    order.items[0].rejected_at = datetime.now(UTC)
    db.commit()
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

    def try_to_accept() -> int:
        with session_factory() as session:
            restaurant_user = session.get(User, user_a.id)
            assert restaurant_user is not None
            try:
                accept_batch(session, restaurant_user, batch.id)
            except DomainError as error:
                return error.status_code
            return 200

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: try_to_accept(), range(2)))

    assert results == [409, 409]
    db.refresh(batch)
    assert batch.status == BatchStatus.SUBMITTED


@pytest.mark.skipif(
    not os.getenv("CAMPUSBITE_TEST_DATABASE_URL"),
    reason="concurrent batch locking requires PostgreSQL",
)
@pytest.mark.parametrize(
    ("initial_status", "action"),
    [
        (BatchStatus.ACCEPTED, mark_preparing),
        (BatchStatus.PREPARING, mark_ready),
    ],
)
def test_concurrent_empty_batch_preparation_and_ready_remain_blocked(
    db: Session,
    initial_status: BatchStatus,
    action,
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, orders = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})
    order = orders[0]
    batch.status = initial_status
    order.status = OrderStatus.CANCELLED
    order.payment_status = PaymentStatus.REFUNDED
    order.items[0].rejected_at = datetime.now(UTC)
    db.commit()
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

    def try_action() -> int:
        with session_factory() as session:
            restaurant_user = session.get(User, user_a.id)
            assert restaurant_user is not None
            try:
                action(session, restaurant_user, batch.id)
            except DomainError as error:
                return error.status_code
            return 200

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: try_action(), range(2)))

    assert results == [409, 409]
    db.refresh(batch)
    assert batch.status == initial_status


def test_accept_requires_submitted_batch(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})
    batch.status = BatchStatus.CREATED
    db.add(batch)
    db.commit()

    response = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a)
    )

    assert response.status_code == 409


def test_reject_endpoint_is_not_exposed(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, orders = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    response = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/reject",
        json={"reason": "Restaurant closed"},
        headers=auth_headers(user_a),
    )

    assert response.status_code == 404
    db.expire_all()
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.SUBMITTED
    for order in orders:
        assert db.get(Order, order.id).status == OrderStatus.CONFIRMED


def test_ready_requires_preparing_and_moves_orders(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    premature = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/ready", headers=auth_headers(user_a)
    )
    assert premature.status_code == 409

    client.post(f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a))
    client.patch(
        f"/api/v1/restaurant/batches/{batch.id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(user_a),
    )
    ready = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/ready", headers=auth_headers(user_a)
    )

    assert ready.status_code == 200
    assert ready.json()["status"] == "READY"
    assert all(order["status"] == "READY" for order in ready.json()["orders"])


def test_restaurant_cannot_act_on_other_restaurants_batch(client, db: Session) -> None:
    campus, restaurant_a, restaurant_b, user_a, user_b, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    for method, url in [
        ("post", f"/api/v1/restaurant/batches/{batch.id}/accept"),
        ("patch", f"/api/v1/restaurant/batches/{batch.id}/preparation"),
        ("post", f"/api/v1/restaurant/batches/{batch.id}/ready"),
    ]:
        kwargs = {"json": {"status": "PREPARING"}} if method == "patch" else {}
        response = getattr(client, method)(url, headers=auth_headers(user_b), **kwargs)
        assert response.status_code == 404


def test_accept_publishes_events(client, db: Session, monkeypatch) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant_a, student, {"Paneer Tikka": 1})

    published = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    response = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a)
    )

    assert response.status_code == 200
    event_types = [message["event_type"] for _, message in published]
    assert "restaurant.batch_accepted" in event_types
    assert "batch.updated" in event_types
    rooms = {room for room_list, _ in published for room in room_list}
    assert ("batch", str(batch.id)) in rooms
    assert ("restaurant", str(restaurant_a.id)) in rooms
    assert ("campus", str(campus.id)) in rooms


def test_ready_event_reaches_operations_after_commit(
    client,
    db: Session,
    monkeypatch,
) -> None:
    campus, restaurant, _, restaurant_user, _, _, student = create_environment(db)
    batch, _ = create_batch(db, campus, restaurant, student, {"Paneer Tikka": 1})
    published = []
    committed_statuses = []

    async def fake_broadcast(rooms, message):
        published.append((tuple(rooms), message))
        db.expire_all()
        committed_statuses.append(db.get(DeliveryBatch, batch.id).status)

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    premature = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/ready",
        headers=auth_headers(restaurant_user),
    )
    assert premature.status_code == 409
    assert published == []

    accepted = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept",
        headers=auth_headers(restaurant_user),
    )
    assert accepted.status_code == 200
    preparing = client.patch(
        f"/api/v1/restaurant/batches/{batch.id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(restaurant_user),
    )
    assert preparing.status_code == 200
    published.clear()
    committed_statuses.clear()

    ready = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/ready",
        headers=auth_headers(restaurant_user),
    )

    assert ready.status_code == 200
    ready_event = next(
        message for _, message in published if message["event_type"] == "batch.ready"
    )
    ready_rooms = next(
        rooms for rooms, message in published if message["event_type"] == "batch.ready"
    )
    assert set(ready_rooms) == {
        ("batch", str(batch.id)),
        ("restaurant", str(restaurant.id)),
        ("campus", str(campus.id)),
        ("role", "OPERATIONS"),
    }
    assert ready_event["entity_id"] == str(batch.id)
    assert ready_event["payload"] == {
        "batch_id": batch.id,
        "slot_id": batch.slot_id,
        "restaurant_id": restaurant.id,
        "campus_id": campus.id,
        "status": "READY",
    }
    assert committed_statuses
    assert all(status == BatchStatus.READY for status in committed_statuses)
    assert "otp_code" not in str(ready_event)
    assert "qr_token" not in str(ready_event)
    assert "partner_phone" not in str(ready_event)
