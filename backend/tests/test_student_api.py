from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.campus import Campus
from app.models.enums import OrderStatus, PaymentStatus, Role, SlotStatus
from app.models.order import Order, OrderItem
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.order_service import create_order as svc_create_order
from app.services.student_service import ensure_pickup_record
from app.services.slot_service import join_slot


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


def create_slot(
    db: Session, campus: Campus, restaurant: Restaurant, creator: User
) -> Slot:
    now = datetime.now(timezone.utc)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        duration_minutes=45,
        starts_at=now + timedelta(minutes=1),
        expires_at=now + timedelta(minutes=46),
        status=SlotStatus.OPEN,
    )
    db.add(slot)
    db.commit()
    return slot


def create_environment(db: Session):
    campus = Campus(
        name="Campus A",
        code="CAMPUS-A",
        pickup_point_name="Campus A Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()

    campus_b = Campus(
        name="Campus B",
        code="CAMPUS-B",
        pickup_point_name="Campus B Gate",
        is_active=True,
    )
    db.add(campus_b)
    db.flush()

    restaurant_a = Restaurant(
        campus_id=campus.id,
        name="Restaurant A",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    restaurant_b = Restaurant(
        campus_id=campus_b.id,
        name="Restaurant B",
        cuisine_type="Italian",
        base_delivery_fee=Decimal("40.00"),
        is_active=True,
    )
    db.add_all([restaurant_a, restaurant_b])
    db.flush()

    student = User(
        email="student@test.local",
        full_name="Student One",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    student_campus_a = User(
        email="student.a2@test.local",
        full_name="Student A2",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    student_campus_b = User(
        email="student.b@test.local",
        full_name="Student B",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus_b.id,
    )
    restaurant_user = User(
        email="owner.a@test.local",
        full_name="Owner A",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
        restaurant_id=restaurant_a.id,
    )
    db.add_all([student, student_campus_a, student_campus_b, restaurant_user])
    db.flush()
    return (
        campus,
        campus_b,
        restaurant_a,
        restaurant_b,
        student,
        student_campus_a,
        student_campus_b,
        restaurant_user,
    )


def test_list_campuses_returns_active_only(client, db: Session) -> None:
    campus, campus_b, _, _, student, _, _, _ = create_environment(db)
    inactive = Campus(
        name="Inactive",
        code="INACTIVE",
        pickup_point_name="Nowhere",
        is_active=False,
    )
    db.add(inactive)
    db.commit()

    response = client.get("/api/v1/student/campuses")
    assert response.status_code == 200
    codes = {c["code"] for c in response.json()}
    assert codes == {"CAMPUS-A", "CAMPUS-B"}


def test_list_restaurants_is_campus_scoped(client, db: Session) -> None:
    campus, _, restaurant_a, restaurant_b, student, _, student_campus_b, _ = (
        create_environment(db)
    )

    response = client.get(
        "/api/v1/student/restaurants", headers=auth_headers(student)
    )
    assert response.status_code == 200
    ids = {r["id"] for r in response.json()}
    assert ids == {restaurant_a.id}

    response_b = client.get(
        "/api/v1/student/restaurants", headers=auth_headers(student_campus_b)
    )
    assert response_b.status_code == 200
    ids_b = {r["id"] for r in response_b.json()}
    assert ids_b == {restaurant_b.id}


def test_list_restaurants_requires_student_role(client, db: Session) -> None:
    campus, _, restaurant_a, _, _, _, _, restaurant_user = create_environment(db)
    response = client.get(
        "/api/v1/student/restaurants", headers=auth_headers(restaurant_user)
    )
    assert response.status_code == 403


def test_get_restaurant_same_campus(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    response = client.get(
        f"/api/v1/student/restaurants/{restaurant_a.id}",
        headers=auth_headers(student),
    )
    assert response.status_code == 200
    assert response.json()["id"] == restaurant_a.id


def test_get_restaurant_other_campus_returns_404(client, db: Session) -> None:
    campus, campus_b, restaurant_a, restaurant_b, student, _, _, _ = create_environment(
        db
    )
    response = client.get(
        f"/api/v1/student/restaurants/{restaurant_b.id}",
        headers=auth_headers(student),
    )
    assert response.status_code == 404


def test_get_menu(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")
    unavailable = create_menu_item(db, restaurant_a, "Hidden", "5.00")
    unavailable.is_available = False
    db.commit()

    response = client.get(
        f"/api/v1/student/restaurants/{restaurant_a.id}/menu",
        headers=auth_headers(student),
    )
    assert response.status_code == 200
    ids = {i["id"] for i in response.json()}
    assert ids == {item.id}


def test_create_and_get_slot(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    now = datetime.now(timezone.utc)
    payload = {
        "restaurant_id": restaurant_a.id,
        "duration_minutes": 45,
        "starts_at": (now + timedelta(minutes=5)).isoformat(),
    }
    response = client.post(
        "/api/v1/student/slots", json=payload, headers=auth_headers(student)
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["restaurant_id"] == restaurant_a.id
    assert body["campus_id"] == campus.id
    assert body["creator_id"] == student.id
    assert body["status"] == "OPEN"
    assert body["duration_minutes"] == 45

    slot_id = body["id"]
    response = client.get(
        f"/api/v1/student/slots/{slot_id}", headers=auth_headers(student)
    )
    assert response.status_code == 200
    assert response.json()["id"] == slot_id


def test_create_slot_derives_campus_from_user(client, db: Session) -> None:
    campus, campus_b, _, restaurant_b, student, _, _, _ = create_environment(db)
    now = datetime.now(timezone.utc)
    payload = {
        "restaurant_id": restaurant_b.id,
        "duration_minutes": 45,
        "starts_at": (now + timedelta(minutes=5)).isoformat(),
    }
    response = client.post(
        "/api/v1/student/slots", json=payload, headers=auth_headers(student)
    )
    assert response.status_code == 400, response.text


def test_slot_participants_join_and_leave(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, student_campus_a, _, _ = create_environment(
        db
    )
    slot = create_slot(db, campus, restaurant_a, student)

    response = client.post(
        f"/api/v1/student/slots/{slot.id}/participants",
        headers=auth_headers(student_campus_a),
    )
    assert response.status_code == 201, response.text

    response = client.get(
        f"/api/v1/student/slots/{slot.id}/participants",
        headers=auth_headers(student),
    )
    assert response.status_code == 200
    participant_ids = {p["user_id"] for p in response.json()}
    assert student_campus_a.id in participant_ids

    response = client.delete(
        f"/api/v1/student/slots/{slot.id}/participants/me",
        headers=auth_headers(student_campus_a),
    )
    assert response.status_code == 204

    response = client.get(
        f"/api/v1/student/slots/{slot.id}/participants",
        headers=auth_headers(student),
    )
    participant_ids = {p["user_id"] for p in response.json()}
    assert student_campus_a.id not in participant_ids


def test_create_order(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    payload = {
        "slot_id": slot.id,
        "items": [{"menu_item_id": item.id, "quantity": 2}],
    }
    response = client.post(
        "/api/v1/student/orders", json=payload, headers=auth_headers(student)
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "PENDING_PAYMENT"
    assert body["payment_status"] == "PENDING"
    assert body["items_subtotal"] == "20.00"
    assert len(body["items"]) == 1
    assert body["items"][0]["menu_item_id"] == item.id
    assert body["items"][0]["quantity"] == 2


def test_list_my_orders(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    svc_create_order(db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)])

    response = client.get(
        "/api/v1/student/orders/me", headers=auth_headers(student)
    )
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_my_order_detail(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )

    response = client.get(
        f"/api/v1/student/orders/{order.id}", headers=auth_headers(student)
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == order.id
    assert len(body["items"]) == 1
    assert body["items"][0]["name"] == "Paneer Tikka"


def test_get_other_students_order_returns_404(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, student_campus_a, _, _ = create_environment(
        db
    )
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )

    response = client.get(
        f"/api/v1/student/orders/{order.id}", headers=auth_headers(student_campus_a)
    )
    assert response.status_code == 404


def test_confirm_payment(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )

    response = client.post(
        f"/api/v1/student/orders/{order.id}/payment/confirm",
        headers=auth_headers(student),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["payment_status"] == "PAID"
    assert body["status"] == "CONFIRMED"


def test_cancel_order(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )

    response = client.post(
        f"/api/v1/student/orders/{order.id}/cancel", headers=auth_headers(student)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "CANCELLED"


def test_pickup_credential_unavailable_before_arrival(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )
    ensure_pickup_record(db, order_id=order.id)

    response = client.get(
        f"/api/v1/student/orders/{order.id}/pickup", headers=auth_headers(student)
    )
    assert response.status_code == 409, response.text


def test_pickup_credential_available_after_arrival(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, _, _, _ = create_environment(db)
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )
    ensure_pickup_record(db, order_id=order.id)
    order.status = OrderStatus.ARRIVED
    db.add(order)
    db.commit()

    response = client.get(
        f"/api/v1/student/orders/{order.id}/pickup", headers=auth_headers(student)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["order_id"] == order.id
    assert body["otp_code"]
    assert body["qr_token"]


def test_pickup_credential_other_student_404(client, db: Session) -> None:
    campus, _, restaurant_a, _, student, student_campus_a, _, _ = create_environment(
        db
    )
    slot = create_slot(db, campus, restaurant_a, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant_a, "Paneer Tikka", "10.00")

    order = svc_create_order(
        db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)]
    )
    ensure_pickup_record(db, order_id=order.id)
    order.status = OrderStatus.ARRIVED
    db.add(order)
    db.commit()

    response = client.get(
        f"/api/v1/student/orders/{order.id}/pickup", headers=auth_headers(student_campus_a)
    )
    assert response.status_code == 404


def test_unauthenticated_requests_rejected(client, db: Session) -> None:
    create_environment(db)
    response = client.get("/api/v1/student/restaurants")
    assert response.status_code == 401
    response = client.post("/api/v1/student/orders", json={})
    assert response.status_code == 401
