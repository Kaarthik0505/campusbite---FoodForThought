from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryAssignment
from app.models.enums import AssignmentStatus, BatchStatus, OrderStatus, Role, SlotStatus
from app.models.order import Order, OrderItem
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.order_service import create_order
from app.services.slot_service import create_slot


def create_order_context(
    db: Session,
) -> tuple[Campus, Restaurant, Restaurant, User, User, User, User]:
    campus = Campus(
        name="Orders Campus",
        code="ORDERS",
        pickup_point_name="Orders Gate",
        is_active=True,
    )
    other_campus = Campus(
        name="Other Orders Campus",
        code="ORDERS-OTHER",
        pickup_point_name="Other Gate",
        is_active=True,
    )
    db.add_all([campus, other_campus])
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name="Orders Restaurant",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("17.50"),
        is_active=True,
    )
    other_restaurant = Restaurant(
        campus_id=campus.id,
        name="Other Orders Restaurant",
        cuisine_type="Italian",
        base_delivery_fee=Decimal("12.00"),
        is_active=True,
    )
    db.add_all([restaurant, other_restaurant])
    db.flush()
    student = User(
        email="orders.student@test.local",
        full_name="Orders Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    other_student = User(
        email="orders.other@test.local",
        full_name="Other Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    south_student = User(
        email="orders.south@test.local",
        full_name="South Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=other_campus.id,
    )
    restaurant_user = User(
        email="orders.restaurant@test.local",
        full_name="Orders Restaurant User",
        hashed_password="unused",
        role=Role.RESTAURANT,
        restaurant_id=restaurant.id,
    )
    db.add_all([student, other_student, south_student, restaurant_user])
    db.commit()
    return (
        campus,
        restaurant,
        other_restaurant,
        student,
        other_student,
        south_student,
        restaurant_user,
    )


def create_open_slot(db: Session, campus: Campus, restaurant: Restaurant, student: User) -> Slot:
    return create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        starts_at=datetime.now(UTC) + timedelta(minutes=5),
        duration_minutes=45,
    )


def create_menu_item(
    db: Session,
    restaurant: Restaurant,
    *,
    name: str = "Paneer bowl",
    price: Decimal = Decimal("12.40"),
    is_available: bool = True,
    load_units: int = 1,
) -> MenuItem:
    item = MenuItem(
        restaurant_id=restaurant.id,
        name=name,
        description="A menu item",
        price=price,
        is_available=is_available,
        load_units=load_units,
    )
    db.add(item)
    db.commit()
    return item


def auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


def test_create_order_prices_on_server_and_preserves_item_snapshots(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    campus, restaurant, _, student, _, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant, load_units=4)
    monkeypatch.setattr(
        "app.services.order_service.get_settings",
        lambda: SimpleNamespace(platform_fee=Decimal("2.35")),
    )

    response = client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json={
            "slot_id": slot.id,
            "items": [
                {
                    "menu_item_id": item.id,
                    "quantity": 3,
                    "special_instructions": "No onions",
                }
            ],
            "user_id": 999999,
            "items_subtotal": "0.01",
        },
    )

    assert response.status_code == 201
    order_data = response.json()
    assert order_data["user_id"] == student.id
    assert order_data["campus_id"] == campus.id
    assert order_data["restaurant_id"] == restaurant.id
    assert order_data["batch_id"] is None
    assert order_data["batch_status"] is None
    assert order_data["delivery_status"] is None
    assert order_data["pickup_point_name"] == campus.pickup_point_name
    assert Decimal(order_data["items_subtotal"]) == Decimal("37.20")
    assert Decimal(order_data["delivery_fee"]) == Decimal("17.50")
    assert Decimal(order_data["platform_fee"]) == Decimal("2.35")
    assert Decimal(order_data["total_amount"]) == Decimal("57.05")
    assert order_data["items"][0]["menu_item_name"] == "Paneer bowl"
    assert order_data["items"][0]["special_instructions"] == "No onions"
    assert Decimal(order_data["items"][0]["unit_price"]) == Decimal("12.40")
    assert Decimal(order_data["items"][0]["line_total"]) == Decimal("37.20")
    saved_item = db.scalar(
        select(OrderItem).where(OrderItem.order_id == order_data["id"])
    )
    assert saved_item.load_units_snapshot == 4

    item.name = "Renamed paneer bowl"
    item.price = Decimal("99.99")
    item.load_units = 7
    db.commit()
    db.refresh(saved_item)
    assert saved_item.load_units_snapshot == 4
    detail = client.get(
        f"/api/v1/orders/{order_data['id']}",
        headers=auth_headers(student),
    )

    assert detail.status_code == 200
    assert detail.json()["items"][0]["menu_item_name"] == "Paneer bowl"
    assert detail.json()["items"][0]["special_instructions"] == "No onions"
    assert Decimal(detail.json()["items"][0]["unit_price"]) == Decimal("12.40")
    assert Decimal(detail.json()["total_amount"]) == Decimal("57.05")


def test_order_detail_includes_current_batch_and_delivery_tracking(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, _, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)
    created = client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )
    assert created.status_code == 201
    order = db.get(Order, created.json()["id"])
    assert order is not None

    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        status=BatchStatus.DISPATCHED,
    )
    db.add(batch)
    db.flush()
    order.batch_id = batch.id
    order.status = OrderStatus.DISPATCHED
    db.add(DeliveryAssignment(batch_id=batch.id, status=AssignmentStatus.IN_TRANSIT))
    db.commit()

    detail = client.get(
        f"/api/v1/orders/{order.id}",
        headers=auth_headers(student),
    )

    assert detail.status_code == 200
    tracking = detail.json()
    assert tracking["batch_id"] == batch.id
    assert tracking["batch_status"] == BatchStatus.DISPATCHED.value
    assert tracking["delivery_status"] == AssignmentStatus.IN_TRANSIT.value
    assert tracking["pickup_point_name"] == campus.pickup_point_name
    assert "partner_phone" not in tracking

    orders = client.get("/api/v1/orders/me", headers=auth_headers(student))
    assert orders.status_code == 200
    assert orders.json()[0]["batch_id"] == batch.id
    assert orders.json()[0]["delivery_status"] == AssignmentStatus.IN_TRANSIT.value


def test_pickup_credential_is_owner_scoped_arrival_gated_and_removed_after_collection(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, other_student, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)
    created = client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )
    assert created.status_code == 201
    order_id = created.json()["id"]

    before_arrival = client.get(
        f"/api/v1/orders/{order_id}/pickup",
        headers=auth_headers(student),
    )
    assert before_arrival.status_code == 409

    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        status=BatchStatus.ARRIVED,
    )
    db.add(batch)
    db.flush()
    order = db.get(Order, order_id)
    assert order is not None
    order.batch_id = batch.id
    order.status = OrderStatus.ARRIVED
    otp_code = "A1B2C3D4"
    qr_token = "order-scoped-private-token"
    db.add(
        PickupRecord(
            order_id=order_id,
            otp_code=otp_code,
            qr_token=qr_token,
            is_collected=False,
        )
    )
    db.commit()

    credential_response = client.get(
        f"/api/v1/orders/{order_id}/pickup",
        headers=auth_headers(student),
    )
    assert credential_response.status_code == 200
    assert credential_response.headers["cache-control"] == "no-store"
    assert credential_response.json() == {
        "order_id": order_id,
        "otp_code": otp_code,
        "qr_token": qr_token,
    }

    other_student_response = client.get(
        f"/api/v1/orders/{order_id}/pickup",
        headers=auth_headers(other_student),
    )
    assert other_student_response.status_code == 404

    order_response = client.get(
        f"/api/v1/orders/{order_id}",
        headers=auth_headers(student),
    )
    order_list_response = client.get(
        "/api/v1/orders/me",
        headers=auth_headers(student),
    )
    assert order_response.status_code == 200
    assert order_list_response.status_code == 200
    for ordinary_response in (order_response, order_list_response):
        assert otp_code not in ordinary_response.text
        assert qr_token not in ordinary_response.text
        assert "otp_code" not in ordinary_response.text
        assert "qr_token" not in ordinary_response.text

    record = db.scalar(select(PickupRecord).where(PickupRecord.order_id == order_id))
    assert record is not None
    record.is_collected = True
    order.status = OrderStatus.COLLECTED
    db.commit()
    collected_response = client.get(
        f"/api/v1/orders/{order_id}/pickup",
        headers=auth_headers(student),
    )
    assert collected_response.status_code == 409


def test_create_order_requires_active_slot_participation(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, other_student, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)

    response = client.post(
        "/api/v1/orders",
        headers=auth_headers(other_student),
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )

    assert response.status_code == 409
    assert db.scalar(select(func.count(Order.id))) == 0


def test_create_order_rejects_cross_campus_student(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, _, south_student, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)

    response = client.post(
        "/api/v1/orders",
        headers=auth_headers(south_student),
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )

    assert response.status_code == 403
    assert db.scalar(select(func.count(Order.id))) == 0


def test_create_order_rejects_expired_slot(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, _, _, _ = create_order_context(db)
    slot = create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        starts_at=datetime.now(UTC) - timedelta(minutes=31),
        duration_minutes=30,
    )
    item = create_menu_item(db, restaurant)

    response = client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )

    assert response.status_code == 409
    db.refresh(slot)
    assert slot.status == SlotStatus.EXPIRED
    assert db.scalar(select(func.count(Order.id))) == 0


def test_create_order_rejects_locked_slot(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, _, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    slot.status = SlotStatus.LOCKED
    db.commit()
    item = create_menu_item(db, restaurant)

    response = client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )

    assert response.status_code == 409
    assert db.scalar(select(func.count(Order.id))) == 0


@pytest.mark.parametrize("item_kind", ["unavailable", "different_restaurant"])
def test_create_order_rejects_unavailable_or_mixed_restaurant_items(
    client: TestClient,
    db: Session,
    item_kind: str,
) -> None:
    campus, restaurant, other_restaurant, student, _, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    if item_kind == "unavailable":
        item = create_menu_item(db, restaurant, is_available=False)
        items = [{"menu_item_id": item.id, "quantity": 1}]
    else:
        item = create_menu_item(db, restaurant)
        other_item = create_menu_item(db, other_restaurant, name="Other restaurant item")
        items = [
            {"menu_item_id": item.id, "quantity": 1},
            {"menu_item_id": other_item.id, "quantity": 1},
        ]

    response = client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json={"slot_id": slot.id, "items": items},
    )

    assert response.status_code == 409
    assert db.scalar(select(func.count(Order.id))) == 0
    assert db.scalar(select(func.count(OrderItem.id))) == 0


def test_order_list_and_detail_are_owner_scoped_and_allow_multiple_orders(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, other_student, _, restaurant_user = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)
    payload = {"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]}

    first = client.post("/api/v1/orders", headers=auth_headers(student), json=payload)
    second = client.post("/api/v1/orders", headers=auth_headers(student), json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert len(client.get("/api/v1/orders/me", headers=auth_headers(student)).json()) == 2
    assert client.get(
        f"/api/v1/orders/{first.json()['id']}",
        headers=auth_headers(other_student),
    ).status_code == 404
    assert client.get("/api/v1/orders/me", headers=auth_headers(other_student)).json() == []
    assert client.get(
        "/api/v1/orders/me",
        headers=auth_headers(restaurant_user),
    ).status_code == 403


def test_order_create_requires_authentication_and_validates_quantities(
    client: TestClient,
    db: Session,
) -> None:
    campus, restaurant, _, student, _, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)
    payload = {"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 0}]}

    assert client.post("/api/v1/orders", json=payload).status_code == 401
    assert client.post(
        "/api/v1/orders",
        headers=auth_headers(student),
        json=payload,
    ).status_code == 422
    assert db.scalar(select(func.count(Order.id))) == 0


def test_create_order_rolls_back_when_commit_fails(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    campus, restaurant, _, student, _, _, _ = create_order_context(db)
    slot = create_open_slot(db, campus, restaurant, student)
    item = create_menu_item(db, restaurant)
    original_commit = db.commit

    def fail_commit() -> None:
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated commit failure"):
        create_order(
            db,
            slot_id=slot.id,
            user_id=student.id,
            items=[(item.id, 1)],
        )
    monkeypatch.setattr(db, "commit", original_commit)

    assert db.scalar(select(func.count(Order.id))) == 0
    assert db.scalar(select(func.count(OrderItem.id))) == 0
