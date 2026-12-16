from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryAssignment
from app.models.enums import (
    AssignmentStatus,
    BatchStatus,
    OrderStatus,
    PaymentStatus,
    Role,
    SlotStatus,
)
from app.models.order import Order, OrderItem
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.order_service import create_order as svc_create_order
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


def create_batch_ready(db, campus, restaurant, student):
    slot = create_slot(db, campus, restaurant, student)
    join_slot(db, slot_id=slot.id, user_id=student.id)
    item = create_menu_item(db, restaurant, "Paneer Tikka", "10.00")
    order = svc_create_order(db, slot_id=slot.id, user_id=student.id, items=[(item.id, 2)])
    order.payment_status = PaymentStatus.PAID
    order.status = OrderStatus.CONFIRMED
    db.add(order)
    db.commit()
    batch = finalize_batch(db, slot_id=slot.id, total_delivery_charge=Decimal("10.00"))
    batch.status = BatchStatus.READY
    order.status = OrderStatus.READY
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
    create_batch_ready(db, campus, restaurant, student)

    response = client.get(
        "/api/v1/operations/overview", headers=auth_headers(ops)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["campus_count"] == 1
    assert body["batch_count"] >= 1
    assert body["order_count"] >= 1


def test_operations_batches_list(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_batch_ready(db, campus, restaurant, student)

    response = client.get(
        "/api/v1/operations/batches", headers=auth_headers(ops)
    )
    assert response.status_code == 200, response.text
    bodies = response.json()
    assert any(b["id"] == batch.id for b in bodies)


def test_operations_batch_detail(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_batch_ready(db, campus, restaurant, student)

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


def test_create_assignment(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_batch_ready(db, campus, restaurant, student)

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


def test_dispatch_requires_assignment(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_batch_ready(db, campus, restaurant, student)

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/dispatch",
        headers=auth_headers(ops),
    )
    assert response.status_code == 409, response.text


def test_dispatch_and_arrival_flow(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, _ = create_batch_ready(db, campus, restaurant, student)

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

    response = client.post(
        f"/api/v1/operations/batches/{batch.id}/arrival",
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ARRIVED"


def test_verify_pickup_after_arrival(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_batch_ready(db, campus, restaurant, student)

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
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_collected"] is True


def test_verify_pickup_wrong_credential(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_batch_ready(db, campus, restaurant, student)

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
        json={"otp_code": "WRONG"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 403, response.text


def test_verify_pickup_before_arrival(client, db: Session) -> None:
    campus, restaurant, student, ops, _ = create_environment(db)
    batch, order = create_batch_ready(db, campus, restaurant, student)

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
    batch, _ = create_batch_ready(db, campus, restaurant, student)

    client.post(
        f"/api/v1/operations/batches/{batch.id}/assignment",
        json={"partner_name": "Sim Partner", "partner_phone": "555-0100"},
        headers=auth_headers(ops),
    )

    response = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "PICKED_UP"},
        headers=auth_headers(ops),
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "PICKED_UP"


def test_unauthenticated_operations_rejected(client, db: Session) -> None:
    create_environment(db)
    response = client.get("/api/v1/operations/overview")
    assert response.status_code == 401
    response = client.post("/api/v1/operations/batches/1/dispatch")
    assert response.status_code == 401
