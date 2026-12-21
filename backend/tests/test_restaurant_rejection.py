from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.services.payment_service as payment_service
from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.enums import (
    BatchStatus,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    RefundKind,
    Role,
    SlotStatus,
)
from app.models.order import Order, OrderItem
from app.models.payment import PaymentAttempt
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.websocket import manager as websocket_manager


def create_environment(db: Session):
    from app.models.campus import Campus

    campus = Campus(
        name="Campus R",
        code="CAMPUS-R",
        pickup_point_name="Campus R Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()

    restaurant_a = Restaurant(
        campus_id=campus.id,
        name="Reject A",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("30.00"),
        is_active=True,
    )
    restaurant_b = Restaurant(
        campus_id=campus.id,
        name="Reject B",
        cuisine_type="Italian",
        base_delivery_fee=Decimal("20.00"),
        is_active=True,
    )
    db.add_all([restaurant_a, restaurant_b])
    db.flush()

    user_a = User(
        email="reject.a@test.local",
        full_name="Owner A",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
        restaurant_id=restaurant_a.id,
    )
    user_b = User(
        email="reject.b@test.local",
        full_name="Owner B",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
        restaurant_id=restaurant_b.id,
    )
    unlinked = User(
        email="reject.none@test.local",
        full_name="Owner Unlinked",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        campus_id=campus.id,
    )
    student = User(
        email="reject.student@test.local",
        full_name="Student",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([user_a, user_b, unlinked, student])
    db.commit()
    return campus, restaurant_a, restaurant_b, user_a, user_b, unlinked, student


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


def create_slot(db: Session, campus, restaurant: Restaurant, creator: User) -> Slot:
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


def create_order_with_items(
    db: Session,
    slot: Slot,
    student: User,
    restaurant: Restaurant,
    items: list[tuple[MenuItem, int, str | None]],
) -> Order:
    subtotal = sum(
        (item.price * quantity for item, quantity, _ in items), Decimal("0.00")
    )
    order = Order(
        slot_id=slot.id,
        user_id=student.id,
        restaurant_id=restaurant.id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=subtotal,
        delivery_fee=slot_restaurant_fee(restaurant),
        platform_fee=Decimal("0.00"),
        total_amount=subtotal + slot_restaurant_fee(restaurant),
    )
    db.add(order)
    db.flush()
    for item, quantity, instructions in items:
        db.add(
            OrderItem(
                order_id=order.id,
                menu_item_id=item.id,
                menu_item_name=item.name,
                quantity=quantity,
                special_instructions=instructions,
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


def slot_restaurant_fee(restaurant: Restaurant) -> Decimal:
    return restaurant.base_delivery_fee


def create_finalized_order(
    db: Session,
    campus,
    restaurant: Restaurant,
    student: User,
    items: list[tuple[str, str, int, str | None]],
):
    slot = create_slot(db, campus, restaurant, student)
    order_items = []
    for name, price, quantity, instructions in items:
        menu_item = create_menu_item(db, restaurant, name, price)
        order_items.append((menu_item, quantity, instructions))
    order = create_order_with_items(db, slot, student, restaurant, order_items)
    batch = finalize_batch(db, slot_id=slot.id, now=slot.expires_at + timedelta(seconds=1))
    assert batch is not None
    return batch, order


def reject_url(batch_id: int, order_id: int) -> str:
    return f"/api/v1/restaurant/batches/{batch_id}/orders/{order_id}/items/reject"


def payment_summary_url(order_id: int) -> str:
    return f"/api/v1/orders/{order_id}/payments/summary"


def test_reject_items_requires_restaurant_role(client, db: Session) -> None:
    campus, restaurant_a, _, _, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(student), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 403


def test_reject_items_requires_linked_restaurant(client, db: Session) -> None:
    campus, restaurant_a, _, _, _, unlinked, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(unlinked), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 403


def test_reject_items_hidden_across_restaurants(client, db: Session) -> None:
    campus, restaurant_a, _, _, user_b, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(user_b), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 404


def test_reject_items_requires_reason(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )
    item_id = order.items[0].id

    missing = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [item_id]},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    blank = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [item_id], "reason": "   "},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert missing.status_code == 422
    assert blank.status_code == 422


def test_reject_items_rejects_duplicate_item_ids(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )
    item_id = order.items[0].id

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [item_id, item_id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 422


def test_reject_items_rejects_foreign_item_ids(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [("Paneer", "10.00", 1, None), ("Naan", "5.00", 1, None)],
    )
    other_batch, other_order = create_finalized_order(
        db, campus, restaurant_a, student, [("Dosa", "8.00", 1, None)]
    )
    foreign_item_id = other_order.items[0].id

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [foreign_item_id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 409


def test_reject_items_requires_idempotency_key_header(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers=auth_headers(user_a),
    )

    assert response.status_code == 422


def test_partial_rejection_keeps_order_paid_and_other_items_active(
    client, db: Session
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [("Paneer", "10.00", 2, "no onions"), ("Naan", "5.00", 1, None)],
    )
    paneer_item = next(item for item in order.items if item.menu_item_name == "Paneer")
    naan_item = next(item for item in order.items if item.menu_item_name == "Naan")

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [paneer_item.id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 200
    body = response.json()
    rejected = next(item for item in body["orders"][0]["items"] if item["id"] == paneer_item.id)
    active = next(item for item in body["orders"][0]["items"] if item["id"] == naan_item.id)
    assert rejected["rejected_at"] is not None
    assert rejected["rejection_reason"] == "Sold out"
    assert rejected["refund_status"] == "REFUNDED"
    assert rejected["special_instructions"] == "no onions"
    assert active["rejected_at"] is None
    assert active["refund_status"] is None
    assert body["orders"][0]["status"] == OrderStatus.CONFIRMED.value
    assert body["orders"][0]["payment_status"] == PaymentStatus.PAID.value

    refund = db.scalars(
        select(PaymentAttempt)
        .where(
            PaymentAttempt.order_id == order.id,
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
        )
        .order_by(PaymentAttempt.created_at.desc())
        .limit(1)
    ).first()
    assert refund is not None
    assert refund.refund_kind == RefundKind.ITEM_PARTIAL.value
    assert refund.status == PaymentAttemptStatus.SUCCEEDED

    preparation = {item["menu_item_id"]: item for item in body["preparation_items"]}
    assert paneer_item.menu_item_id not in preparation
    assert preparation[naan_item.menu_item_id]["quantity"] == 1
    student_order = client.get(
        f"/api/v1/orders/{order.id}", headers=auth_headers(student)
    )
    assert student_order.status_code == 200
    student_items = {item["id"]: item for item in student_order.json()["items"]}
    assert student_items[paneer_item.id]["refund_status"] == "REFUNDED"
    assert student_items[naan_item.id]["refund_status"] is None


def test_payment_summary_reports_original_charge_and_zero_refunds(client, db: Session) -> None:
    campus, restaurant_a, _, _, _, _, student = create_environment(db)
    _, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    response = client.get(
        payment_summary_url(order.id), headers=auth_headers(student)
    )

    assert response.status_code == 200
    assert response.json() == {
        "order_id": order.id,
        "original_payment_amount": str(order.total_amount),
        "successful_refund_total": "0.00",
        "net_paid_amount": str(order.total_amount),
    }


def test_payment_summary_excludes_failed_refund_and_sums_successful_partials(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [
            ("Paneer", "10.00", 1, None),
            ("Naan", "5.00", 1, None),
            ("Dosa", "8.00", 1, None),
        ],
    )
    paneer, naan, _ = sorted(order.items, key=lambda item: item.id)
    monkeypatch.setattr(payment_service, "simulate_payment_outcome", lambda _: False)
    failed = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [paneer.id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    assert failed.status_code == 200

    unchanged = client.get(
        payment_summary_url(order.id), headers=auth_headers(student)
    )
    assert unchanged.status_code == 200
    assert unchanged.json()["successful_refund_total"] == "0.00"
    assert Decimal(unchanged.json()["net_paid_amount"]) == order.total_amount

    monkeypatch.setattr(payment_service, "simulate_payment_outcome", lambda _: True)
    retried = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [paneer.id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    second_partial = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [naan.id], "reason": "Unavailable"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    assert retried.status_code == second_partial.status_code == 200

    attempts = db.scalars(
        select(PaymentAttempt).where(
            PaymentAttempt.order_id == order.id,
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
        )
    ).all()
    successful_refunds = sum(
        (attempt.amount for attempt in attempts if attempt.status == PaymentAttemptStatus.SUCCEEDED),
        Decimal("0.00"),
    )
    summary = client.get(
        payment_summary_url(order.id), headers=auth_headers(student)
    )

    assert summary.status_code == 200
    body = summary.json()
    assert Decimal(body["original_payment_amount"]) == order.total_amount
    assert Decimal(body["successful_refund_total"]) == successful_refunds
    assert Decimal(body["net_paid_amount"]) == order.total_amount - successful_refunds
    assert Decimal(body["net_paid_amount"]) >= Decimal("0.00")


def test_payment_summary_reports_full_refund_as_zero_net_paid(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [("Paneer", "10.00", 1, None), ("Naan", "5.00", 1, None)],
    )
    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [item.id for item in order.items], "reason": "Kitchen closed"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    summary = client.get(
        payment_summary_url(order.id), headers=auth_headers(student)
    )

    assert response.status_code == summary.status_code == 200
    body = summary.json()
    assert Decimal(body["original_payment_amount"]) == order.total_amount
    assert Decimal(body["successful_refund_total"]) == order.total_amount
    assert Decimal(body["net_paid_amount"]) == Decimal("0.00")


def test_payment_summary_is_owner_scoped(client, db: Session) -> None:
    campus, restaurant_a, _, _, _, _, student = create_environment(db)
    _, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )
    other_student = User(
        email="other.student@test.local",
        full_name="Other Student",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(other_student)
    db.commit()

    response = client.get(
        payment_summary_url(order.id), headers=auth_headers(other_student)
    )

    assert response.status_code == 404


def test_rejection_replay_with_same_key_is_idempotent(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )
    item_id = order.items[0].id
    key = str(uuid4())
    payload = {"item_ids": [item_id], "reason": "Sold out"}

    first = client.post(
        reject_url(batch.id, order.id),
        json=payload,
        headers={**auth_headers(user_a), "Idempotency-Key": key},
    )
    second = client.post(
        reject_url(batch.id, order.id),
        json=payload,
        headers={**auth_headers(user_a), "Idempotency-Key": key},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    refunds = db.scalars(
        select(PaymentAttempt).where(
            PaymentAttempt.order_id == order.id,
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
        )
    ).all()
    assert len(refunds) == 1


def test_failed_refund_commits_rejection_and_is_retryable(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [("Paneer", "10.00", 1, None), ("Naan", "5.00", 1, None)],
    )
    paneer_item = next(item for item in order.items if item.menu_item_name == "Paneer")

    monkeypatch.setattr(payment_service, "simulate_payment_outcome", lambda _: False)
    failed = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [paneer_item.id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert failed.status_code == 200
    body = failed.json()
    rejected = next(item for item in body["orders"][0]["items"] if item["id"] == paneer_item.id)
    assert rejected["rejected_at"] is not None
    assert rejected["refund_status"] == "FAILED"
    assert body["orders"][0]["payment_status"] == PaymentStatus.PAID.value
    assert body["orders"][0]["status"] == OrderStatus.CONFIRMED.value
    failed_order = client.get(
        f"/api/v1/orders/{order.id}", headers=auth_headers(student)
    )
    assert failed_order.status_code == 200
    assert failed_order.json()["items"][0]["refund_status"] == "FAILED"

    monkeypatch.setattr(payment_service, "simulate_payment_outcome", lambda _: True)
    retried = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [paneer_item.id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert retried.status_code == 200
    body = retried.json()
    rejected = next(item for item in body["orders"][0]["items"] if item["id"] == paneer_item.id)
    assert rejected["refund_status"] == "REFUNDED"
    assert body["orders"][0]["payment_status"] == PaymentStatus.PAID.value
    retried_order = client.get(
        f"/api/v1/orders/{order.id}", headers=auth_headers(student)
    )
    assert retried_order.status_code == 200
    assert retried_order.json()["items"][0]["refund_status"] == "REFUNDED"


def test_rejecting_all_items_refunds_balance_and_cancels_order(
    client, db: Session
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [("Paneer", "10.00", 1, None), ("Naan", "5.00", 1, None)],
    )
    item_ids = [item.id for item in order.items]
    expected_total = order.total_amount

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": item_ids, "reason": "Kitchen closing"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["orders"] == []
    student_order = client.get(
        f"/api/v1/orders/{order.id}", headers=auth_headers(student)
    )
    assert student_order.status_code == 200
    assert all(
        item["refund_status"] == "REFUNDED"
        for item in student_order.json()["items"]
    )
    full = db.scalars(
        select(PaymentAttempt)
        .where(
            PaymentAttempt.order_id == order.id,
            PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
        )
        .order_by(PaymentAttempt.created_at.desc())
        .limit(1)
    ).first()
    assert full is not None
    assert full.refund_kind == RefundKind.FULL.value
    assert full.amount == expected_total
    queue = client.get("/api/v1/restaurant/batches", headers=auth_headers(user_a))
    overview = client.get("/api/v1/restaurant/overview", headers=auth_headers(user_a))
    detail = client.get(
        f"/api/v1/restaurant/batches/{batch.id}", headers=auth_headers(user_a)
    )
    assert queue.status_code == overview.status_code == detail.status_code == 200
    assert queue.json()["items"][0]["item_count"] == 0
    assert overview.json()["pending_decisions"] == 0
    assert detail.json()["orders"] == []
    assert detail.json()["preparation_items"] == []

    accept_url = f"/api/v1/restaurant/batches/{batch.id}/accept"
    first_accept = client.post(accept_url, headers=auth_headers(user_a))
    second_accept = client.post(accept_url, headers=auth_headers(user_a))
    assert first_accept.status_code == second_accept.status_code == 409
    assert "No fulfillable paid items remain" in first_accept.json()["detail"]
    db.refresh(batch)
    assert batch.status == BatchStatus.SUBMITTED

    batch.status = BatchStatus.ACCEPTED
    db.commit()
    preparation = client.patch(
        f"/api/v1/restaurant/batches/{batch.id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(user_a),
    )
    assert preparation.status_code == 409
    db.refresh(batch)
    assert batch.status == BatchStatus.ACCEPTED

    batch.status = BatchStatus.PREPARING
    db.commit()
    ready = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/ready", headers=auth_headers(user_a)
    )
    assert ready.status_code == 409
    db.refresh(batch)
    assert batch.status == BatchStatus.PREPARING


def test_mixed_batch_remains_actionable_for_orders_with_active_items(
    client, db: Session
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    other_student = User(
        email="reject.student2@test.local",
        full_name="Student Two",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(other_student)
    db.commit()
    slot = create_slot(db, campus, restaurant_a, student)
    rejected_menu_item = create_menu_item(db, restaurant_a, "Paneer", "10.00")
    active_menu_item = create_menu_item(db, restaurant_a, "Naan", "5.00")
    rejected_order = create_order_with_items(
        db, slot, student, restaurant_a, [(rejected_menu_item, 1, None)]
    )
    active_order = create_order_with_items(
        db, slot, other_student, restaurant_a, [(active_menu_item, 2, None)]
    )
    batch = finalize_batch(db, slot_id=slot.id, now=slot.expires_at + timedelta(seconds=1))
    assert batch is not None

    rejected = client.post(
        reject_url(batch.id, rejected_order.id),
        json={"item_ids": [rejected_order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    assert rejected.status_code == 200
    queue = client.get("/api/v1/restaurant/batches", headers=auth_headers(user_a))
    overview = client.get("/api/v1/restaurant/overview", headers=auth_headers(user_a))
    assert queue.json()["items"][0]["item_count"] == 2
    assert overview.json()["pending_decisions"] == 1

    accepted = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a)
    )
    prepared = client.patch(
        f"/api/v1/restaurant/batches/{batch.id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(user_a),
    )

    assert accepted.status_code == prepared.status_code == 200
    assert [order["id"] for order in prepared.json()["orders"]] == [active_order.id]
    db.refresh(rejected_order)
    db.refresh(active_order)
    assert rejected_order.status == OrderStatus.CANCELLED
    assert active_order.status == OrderStatus.PREPARING


def test_all_rejected_items_with_failed_refund_are_not_fulfillable(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )
    monkeypatch.setattr(payment_service, "simulate_payment_outcome", lambda _: False)
    failed_refund = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert failed_refund.status_code == 200
    assert failed_refund.json()["orders"][0]["payment_status"] == PaymentStatus.PAID.value
    assert failed_refund.json()["preparation_items"] == []
    queue = client.get("/api/v1/restaurant/batches", headers=auth_headers(user_a))
    assert queue.json()["items"][0]["order_count"] == 1
    assert queue.json()["items"][0]["item_count"] == 0
    blocked = client.post(
        f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a)
    )
    assert blocked.status_code == 409
    assert "No fulfillable paid items remain" in blocked.json()["detail"]


def test_already_refunded_items_cannot_be_rejected_again(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )
    item_id = order.items[0].id

    first = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [item_id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )
    assert first.status_code == 200

    again = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [item_id], "reason": "Sold out again"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert again.status_code == 409


def test_rejection_blocked_once_batch_is_ready(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    client.post(f"/api/v1/restaurant/batches/{batch.id}/accept", headers=auth_headers(user_a))
    client.patch(
        f"/api/v1/restaurant/batches/{batch.id}/preparation",
        json={"status": "PREPARING"},
        headers=auth_headers(user_a),
    )
    client.post(f"/api/v1/restaurant/batches/{batch.id}/ready", headers=auth_headers(user_a))

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 409


def test_partial_rejection_event_is_published_after_commit(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db,
        campus,
        restaurant_a,
        student,
        [("Paneer", "10.00", 1, None), ("Naan", "5.00", 1, None)],
    )
    paneer_item = next(item for item in order.items if item.menu_item_name == "Paneer")

    published = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [paneer_item.id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 200
    assert len(published) == 1
    rooms, message = published[0]
    assert rooms == [("order", str(order.id))]
    assert message["event_type"] == "order.item_rejected"
    assert message["entity_id"] == str(order.id)
    payload = message["payload"]
    assert payload["order_id"] == order.id
    assert payload["batch_id"] == batch.id
    assert payload["rejected_item_ids"] == [paneer_item.id]
    assert payload["refund_status"] == "SUCCEEDED"
    assert payload["refund_kind"] == "ITEM_PARTIAL"
    assert payload["order_status"] == OrderStatus.CONFIRMED.value
    assert payload["payment_status"] == PaymentStatus.PAID.value
    assert "amount" not in payload


def test_rejection_event_is_not_published_on_validation_failure(
    client, db: Session, monkeypatch
) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    published = []

    async def fake_broadcast(rooms, message):
        published.append((rooms, message))

    monkeypatch.setattr(websocket_manager.manager, "broadcast_rooms", fake_broadcast)

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": ""},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 422
    assert published == []
    db.expire_all()
    item = db.get(OrderItem, order.items[0].id)
    assert item.rejected_at is None


def test_rejection_does_not_touch_batch_ready_state(client, db: Session) -> None:
    campus, restaurant_a, _, user_a, _, _, student = create_environment(db)
    batch, order = create_finalized_order(
        db, campus, restaurant_a, student, [("Paneer", "10.00", 1, None)]
    )

    response = client.post(
        reject_url(batch.id, order.id),
        json={"item_ids": [order.items[0].id], "reason": "Sold out"},
        headers={**auth_headers(user_a), "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 200
    db.expire_all()
    assert db.get(DeliveryBatch, batch.id).status == BatchStatus.SUBMITTED
