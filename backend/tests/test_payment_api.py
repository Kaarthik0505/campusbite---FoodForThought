from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Event
from time import sleep
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import DomainError
from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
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
from app.models.payment import PaymentAttempt, RefundAttemptItem
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.order_service import create_order
from app.services.payment_service import (
    PaymentSimulator,
    RejectedItemsRefundRequest,
    cancel_order,
    initiate_payment,
    refund_rejected_items,
)
from app.services.slot_service import create_slot, join_slot, leave_slot


def payment_context(db: Session) -> tuple[Slot, User, User, MenuItem]:
    campus = Campus(
        name="Payments Campus",
        code=f"PAY-{uuid4().hex[:8]}",
        pickup_point_name="Payments Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name=f"Payments Restaurant {uuid4().hex[:6]}",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("18.25"),
        is_active=True,
    )
    student = User(
        email=f"{uuid4().hex}@payments.test",
        full_name="Payments Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    other_student = User(
        email=f"{uuid4().hex}@payments.test",
        full_name="Other Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([restaurant, student, other_student])
    db.commit()
    slot = create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        starts_at=datetime.now(UTC) + timedelta(minutes=5),
        duration_minutes=45,
    )
    item = MenuItem(
        restaurant_id=restaurant.id,
        name="Payment meal",
        description="A test meal",
        price=Decimal("31.40"),
        is_available=True,
    )
    db.add(item)
    db.commit()
    return slot, student, other_student, item


def create_payment_order(
    db: Session,
    slot: Slot,
    student: User,
    item: MenuItem,
) -> Order:
    return create_order(
        db,
        slot_id=slot.id,
        user_id=student.id,
        items=[(item.id, 2)],
    )


def finalized_item_refund_context(
    db: Session,
    *,
    item_prices: tuple[Decimal, ...],
    item_taxes: tuple[Decimal, ...] | None = None,
    shared_charge: Decimal = Decimal("0.00"),
) -> tuple[Order, PaymentAttempt, User, tuple[OrderItem, ...]]:
    slot, student, _, first_menu_item = payment_context(db)
    taxes = item_taxes or tuple(Decimal("0.00") for _ in item_prices)
    if len(item_prices) < 2 or len(taxes) != len(item_prices):
        raise ValueError("Refund test orders require matching multiple item prices and taxes")
    menu_items = [first_menu_item]
    first_menu_item.price = item_prices[0]
    for index, price in enumerate(item_prices[1:], start=1):
        menu_item = MenuItem(
            restaurant_id=slot.restaurant_id,
            name=f"Refund item {index}",
            description="Refund test item",
            price=price,
            is_available=True,
        )
        db.add(menu_item)
        menu_items.append(menu_item)
    db.commit()
    order = create_order(
        db,
        slot_id=slot.id,
        user_id=student.id,
        items=[(menu_item.id, 1) for menu_item in menu_items],
    )
    order_items = tuple(sorted(order.items, key=lambda row: row.id))
    for order_item, tax in zip(order_items, taxes, strict=True):
        order_item.direct_tax_amount = tax
    order.direct_item_tax_total = sum(taxes, Decimal("0.00"))
    order.shared_item_charge_amount = shared_charge
    order.total_amount = (
        order.items_subtotal
        + order.direct_item_tax_total
        + order.shared_item_charge_amount
        + order.delivery_fee
        + order.platform_fee
    )
    restaurant_user = User(
        email=f"{uuid4().hex}@restaurant.test",
        full_name="Refund Restaurant",
        hashed_password="unused",
        role=Role.RESTAURANT,
        restaurant_id=slot.restaurant_id,
    )
    db.add(restaurant_user)
    db.commit()

    payment = initiate_payment(
        db,
        order_id=order.id,
        user_id=student.id,
        idempotency_key=uuid4(),
        simulator=lambda _: True,
    ).attempt
    assert payment is not None
    batch = finalize_batch(
        db,
        slot_id=slot.id,
        now=slot.expires_at + timedelta(seconds=1),
    )
    assert batch is not None
    db.refresh(order)
    return order, payment, restaurant_user, order_items


def rejected_items_request(
    *,
    order: Order,
    payment: PaymentAttempt,
    restaurant_user: User,
    item_ids: tuple[int, ...],
    all_rejected_item_ids: tuple[int, ...] | None = None,
    key: UUID | None = None,
) -> RejectedItemsRefundRequest:
    return RejectedItemsRefundRequest(
        order_id=order.id,
        original_payment_attempt_id=payment.id,
        restaurant_user_id=restaurant_user.id,
        rejected_item_ids=item_ids,
        all_rejected_item_ids=all_rejected_item_ids or item_ids,
        idempotency_key=key or uuid4(),
    )


def payment_headers(student: User, key: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {create_access_token(str(student.id))}"}
    if key is not None:
        headers["Idempotency-Key"] = key
    return headers


def attempt_count(db: Session, order_id: int) -> int:
    return db.scalar(
        select(func.count(PaymentAttempt.id)).where(PaymentAttempt.order_id == order_id)
    ) or 0


def test_item_refund_uses_order_snapshots_and_is_idempotent(db: Session) -> None:
    order, payment, restaurant_user, items = finalized_item_refund_context(
        db,
        item_prices=(Decimal("20.00"), Decimal("10.00")),
        item_taxes=(Decimal("0.50"), Decimal("0.25")),
        shared_charge=Decimal("3.00"),
    )
    key = uuid4()
    request = rejected_items_request(
        order=order,
        payment=payment,
        restaurant_user=restaurant_user,
        item_ids=(items[0].id,),
        key=key,
    )

    action = refund_rejected_items(
        db,
        request=request,
        simulator=lambda _: True,
    )
    replay = refund_rejected_items(
        db,
        request=request,
        simulator=lambda _: False,
    )

    assert action.attempt.id == replay.attempt.id
    assert action.refund_kind == RefundKind.ITEM_PARTIAL
    assert action.attempt.original_payment_attempt_id == payment.id
    assert action.attempt.amount == Decimal("22.50")
    assert action.allocations == replay.allocations
    assert action.allocations[0].item_refund_amount == Decimal("20.50")
    assert action.allocations[0].shared_charge_refund_amount == Decimal("2.00")
    assert action.remaining_refundable_amount == Decimal("29.50")
    assert action.order.payment_status == PaymentStatus.PAID
    assert action.order.status == OrderStatus.CONFIRMED
    assert action.order.delivery_fee == Decimal("18.25")
    assert action.order.platform_fee == Decimal("0.00")
    assert attempt_count(db, order.id) == 2
    assert db.scalar(
        select(func.count(RefundAttemptItem.order_item_id)).where(
            RefundAttemptItem.refund_attempt_id == action.attempt.id
        )
    ) == 1


def test_multiple_partial_refunds_allocate_shared_charge_in_stable_paise(
    db: Session,
) -> None:
    order, payment, restaurant_user, items = finalized_item_refund_context(
        db,
        item_prices=(Decimal("0.01"), Decimal("0.01"), Decimal("0.01")),
        shared_charge=Decimal("0.02"),
    )

    first = refund_rejected_items(
        db,
        request=rejected_items_request(
            order=order,
            payment=payment,
            restaurant_user=restaurant_user,
            item_ids=(items[0].id,),
        ),
        simulator=lambda _: True,
    )
    second = refund_rejected_items(
        db,
        request=rejected_items_request(
            order=order,
            payment=payment,
            restaurant_user=restaurant_user,
            item_ids=(items[1].id,),
            all_rejected_item_ids=(items[0].id, items[1].id),
        ),
        simulator=lambda _: True,
    )

    assert first.refund_kind == second.refund_kind == RefundKind.ITEM_PARTIAL
    assert first.allocations[0].shared_charge_refund_amount == Decimal("0.01")
    assert second.allocations[0].order_item_id == items[1].id
    assert second.allocations[0].shared_charge_refund_amount == Decimal("0.01")
    assert first.attempt.amount + second.attempt.amount == Decimal("0.04")
    assert first.attempt.original_payment_attempt_id == payment.id
    assert second.attempt.original_payment_attempt_id == payment.id
    assert first.order.payment_status == second.order.payment_status == PaymentStatus.PAID
    assert attempt_count(db, order.id) == 3


def test_all_items_rejected_refunds_remaining_original_payment_and_cancels(
    db: Session,
) -> None:
    order, payment, restaurant_user, items = finalized_item_refund_context(
        db,
        item_prices=(Decimal("20.00"), Decimal("10.00")),
        shared_charge=Decimal("3.00"),
    )
    first = refund_rejected_items(
        db,
        request=rejected_items_request(
            order=order,
            payment=payment,
            restaurant_user=restaurant_user,
            item_ids=(items[0].id,),
        ),
        simulator=lambda _: True,
    )
    final = refund_rejected_items(
        db,
        request=rejected_items_request(
            order=order,
            payment=payment,
            restaurant_user=restaurant_user,
            item_ids=(items[1].id,),
            all_rejected_item_ids=(items[0].id, items[1].id),
        ),
        simulator=lambda _: True,
    )

    assert final.refund_kind == RefundKind.FULL
    assert first.attempt.amount + final.attempt.amount == payment.amount
    assert final.attempt.original_payment_attempt_id == payment.id
    assert final.order.payment_status == PaymentStatus.REFUNDED
    assert final.order.status == OrderStatus.CANCELLED
    assert final.remaining_refundable_amount == Decimal("0.00")


def test_failed_item_refund_is_retryable_with_a_new_key(db: Session) -> None:
    order, payment, restaurant_user, items = finalized_item_refund_context(
        db,
        item_prices=(Decimal("12.00"), Decimal("8.00")),
    )
    request = rejected_items_request(
        order=order,
        payment=payment,
        restaurant_user=restaurant_user,
        item_ids=(items[0].id,),
    )
    failed = refund_rejected_items(db, request=request, simulator=lambda _: False)
    retried = refund_rejected_items(
        db,
        request=rejected_items_request(
            order=order,
            payment=payment,
            restaurant_user=restaurant_user,
            item_ids=(items[0].id,),
        ),
        simulator=lambda _: True,
    )

    assert failed.attempt.status == PaymentAttemptStatus.FAILED
    assert failed.order.payment_status == PaymentStatus.PAID
    assert failed.order.status == OrderStatus.CONFIRMED
    assert retried.attempt.status == PaymentAttemptStatus.SUCCEEDED
    assert retried.attempt.id != failed.attempt.id
    assert retried.attempt.original_payment_attempt_id == payment.id
    assert attempt_count(db, order.id) == 3


def test_item_refund_cannot_exceed_original_successful_payment(db: Session) -> None:
    order, payment, restaurant_user, items = finalized_item_refund_context(
        db,
        item_prices=(Decimal("1.00"), Decimal("1.00")),
    )
    db.add(
        PaymentAttempt(
            order_id=order.id,
            original_payment_attempt_id=payment.id,
            attempt_type=PaymentAttemptType.REFUND,
            amount=payment.amount - Decimal("0.01"),
            status=PaymentAttemptStatus.SUCCEEDED,
            idempotency_key=uuid4(),
            request_fingerprint="c" * 64,
            refund_kind=RefundKind.ITEM_PARTIAL.value,
            simulation_reference=f"sim_{uuid4().hex}",
            completed_at=datetime.now(UTC),
        )
    )
    db.commit()

    with pytest.raises(DomainError, match="Cumulative refunds"):
        refund_rejected_items(
            db,
            request=rejected_items_request(
                order=order,
                payment=payment,
                restaurant_user=restaurant_user,
                item_ids=(items[0].id,),
            ),
            simulator=lambda _: True,
        )
    assert attempt_count(db, order.id) == 2


def test_postgres_concurrent_item_refunds_preserve_cumulative_cap(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent refund behavior requires PostgreSQL")
    order, payment, restaurant_user, items = finalized_item_refund_context(
        db,
        item_prices=(Decimal("10.00"), Decimal("10.00")),
        shared_charge=Decimal("0.01"),
    )
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    refund_started = Event()
    continue_refund = Event()
    second_started = Event()

    def slow_success(_: PaymentAttemptType) -> bool:
        refund_started.set()
        if not continue_refund.wait(timeout=5):
            raise TimeoutError("Concurrent item refund test timed out")
        return True

    def refund(item: OrderItem, simulator: PaymentSimulator) -> UUID:
        with session_factory() as session:
            action = refund_rejected_items(
                session,
                request=rejected_items_request(
                    order=order,
                    payment=payment,
                    restaurant_user=restaurant_user,
                    item_ids=(item.id,),
                ),
                simulator=simulator,
            )
            return action.attempt.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(refund, items[0], slow_success)
        assert refund_started.wait(timeout=5)

        def second_refund() -> UUID:
            second_started.set()
            return refund(items[1], lambda _: True)

        second = pool.submit(second_refund)
        assert second_started.wait(timeout=5)
        sleep(0.15)
        assert not second.done()
        continue_refund.set()
        first_id = first.result(timeout=5)
        second_id = second.result(timeout=5)

    db.expire_all()
    refunds = list(
        db.scalars(
            select(PaymentAttempt).where(
                PaymentAttempt.order_id == order.id,
                PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
                PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
            )
        ).all()
    )
    assert {attempt.id for attempt in refunds} == {first_id, second_id}
    assert sum((attempt.amount for attempt in refunds), Decimal("0.00")) <= payment.amount
    assert all(attempt.original_payment_attempt_id == payment.id for attempt in refunds)
    assert db.get(Order, order.id).payment_status == PaymentStatus.PAID


def test_successful_payment_uses_persisted_amount_and_is_idempotent(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    key = str(uuid4())
    monkeypatch.setattr("app.services.payment_service.simulate_payment_outcome", lambda _: True)

    response = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, key),
    )
    repeated = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, key),
    )

    assert response.status_code == 200
    assert repeated.status_code == 200
    result = response.json()
    assert result["attempt"]["status"] == "SUCCEEDED"
    assert Decimal(result["attempt"]["amount"]) == order.total_amount
    assert result["order"]["payment_status"] == "PAID"
    assert result["order"]["status"] == "CONFIRMED"
    assert repeated.json()["attempt"]["id"] == result["attempt"]["id"]
    assert attempt_count(db, order.id) == 1


def test_failed_payment_is_retained_and_retry_uses_new_attempt(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    outcomes = iter([False, True])
    monkeypatch.setattr(
        "app.services.payment_service.simulate_payment_outcome",
        lambda _: next(outcomes),
    )

    failed = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, str(uuid4())),
    )
    retried = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, str(uuid4())),
    )

    assert failed.status_code == retried.status_code == 200
    assert failed.json()["attempt"]["status"] == "FAILED"
    assert failed.json()["order"]["payment_status"] == "PENDING"
    assert failed.json()["order"]["status"] == "PENDING_PAYMENT"
    assert retried.json()["attempt"]["status"] == "SUCCEEDED"
    assert retried.json()["order"]["payment_status"] == "PAID"
    history = client.get(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student),
    )
    assert [attempt["status"] for attempt in history.json()] == ["FAILED", "SUCCEEDED"]
    assert attempt_count(db, order.id) == 2


def test_same_key_with_changed_persisted_amount_conflicts(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    monkeypatch.setattr("app.services.payment_service.simulate_payment_outcome", lambda _: False)
    key = str(uuid4())

    original = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, key),
    )
    order.platform_fee += Decimal("1.00")
    order.total_amount += Decimal("1.00")
    db.commit()
    changed = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, key),
    )

    assert original.status_code == 200
    assert changed.status_code == 409
    assert "different request" in changed.json()["detail"]
    assert attempt_count(db, order.id) == 1


def test_same_key_cannot_be_reused_for_another_order_or_attempt_type(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, _, item = payment_context(db)
    first_order = create_payment_order(db, slot, student, item)
    second_order = create_payment_order(db, slot, student, item)
    monkeypatch.setattr("app.services.payment_service.simulate_payment_outcome", lambda _: False)
    key = str(uuid4())
    first = client.post(
        f"/api/v1/orders/{first_order.id}/payments",
        headers=payment_headers(student, key),
    )

    other_order = client.post(
        f"/api/v1/orders/{second_order.id}/payments",
        headers=payment_headers(student, key),
    )
    other_type = client.post(
        f"/api/v1/orders/{first_order.id}/cancel",
        headers=payment_headers(student, key),
    )

    assert first.status_code == 200
    assert other_order.status_code == other_type.status_code == 409
    assert attempt_count(db, first_order.id) == 1
    assert attempt_count(db, second_order.id) == 0


def test_same_key_is_bound_to_authenticated_user(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, other_student, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    monkeypatch.setattr("app.services.payment_service.simulate_payment_outcome", lambda _: False)
    key = str(uuid4())

    first = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, key),
    )
    reused = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(other_student, key),
    )

    assert first.status_code == 200
    assert reused.status_code == 409
    assert attempt_count(db, order.id) == 1


@pytest.mark.parametrize(
    "endpoint,payload",
    [
        ("payments", {"amount": "0.01"}),
        ("payments", {"success": True}),
        ("payments", {"outcome": "SUCCEEDED"}),
        ("cancel", {"amount": "0.01"}),
        ("cancel", {"success": True}),
        ("cancel", {"outcome": "REFUNDED"}),
    ],
)
def test_payment_endpoints_reject_client_controlled_fields(
    client: TestClient,
    db: Session,
    endpoint: str,
    payload: dict[str, object],
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)

    response = client.post(
        f"/api/v1/orders/{order.id}/{endpoint}",
        headers=payment_headers(student, str(uuid4())),
        json=payload,
    )

    assert response.status_code == 422
    assert attempt_count(db, order.id) == 0


def test_payment_and_cancellation_are_owner_scoped(
    client: TestClient,
    db: Session,
) -> None:
    slot, student, other_student, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)

    payment = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(other_student, str(uuid4())),
    )
    cancellation = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        headers=payment_headers(other_student, str(uuid4())),
    )
    history = client.get(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(other_student),
    )

    assert payment.status_code == cancellation.status_code == history.status_code == 404
    assert attempt_count(db, order.id) == 0
    assert db.get(Order, order.id).status == OrderStatus.PENDING_PAYMENT


def test_closed_slot_rejects_payment_attempt(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    monkeypatch.setattr("app.services.payment_service.simulate_payment_outcome", lambda _: False)
    failed = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, str(uuid4())),
    )
    assert failed.status_code == 200
    assert failed.json()["attempt"]["status"] == "FAILED"
    slot.status = SlotStatus.LOCKED
    db.commit()

    response = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, str(uuid4())),
    )
    cancellation = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        headers=payment_headers(student, str(uuid4())),
    )

    assert response.status_code == 409
    assert cancellation.status_code == 409
    assert attempt_count(db, order.id) == 1
    assert db.get(Order, order.id).payment_status == PaymentStatus.PENDING


def test_unpaid_order_cancellation_allows_participant_to_leave(
    client: TestClient,
    db: Session,
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)

    response = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        headers=payment_headers(student, str(uuid4())),
    )

    assert response.status_code == 200
    assert response.json()["order"]["status"] == "CANCELLED"
    assert response.json()["order"]["payment_status"] == "PENDING"
    assert response.json()["refund_attempt"] is None
    assert attempt_count(db, order.id) == 0
    assert leave_slot(db, slot_id=slot.id, user_id=student.id)


def test_paid_order_requires_successful_full_refund_before_cancellation(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    outcomes = iter([True, False, True])
    monkeypatch.setattr(
        "app.services.payment_service.simulate_payment_outcome",
        lambda _: next(outcomes),
    )
    payment = client.post(
        f"/api/v1/orders/{order.id}/payments",
        headers=payment_headers(student, str(uuid4())),
    )
    failed_refund = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        headers=payment_headers(student, str(uuid4())),
    )

    assert payment.json()["attempt"]["status"] == "SUCCEEDED"
    assert failed_refund.json()["refund_attempt"]["status"] == "FAILED"
    assert failed_refund.json()["order"]["status"] == "CONFIRMED"
    assert failed_refund.json()["order"]["payment_status"] == "PAID"
    with pytest.raises(DomainError, match="Cancel your order"):
        leave_slot(db, slot_id=slot.id, user_id=student.id)

    refund_key = str(uuid4())
    refunded = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        headers=payment_headers(student, refund_key),
    )
    replayed = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        headers=payment_headers(student, refund_key),
    )

    assert refunded.json()["refund_attempt"]["status"] == "SUCCEEDED"
    assert Decimal(refunded.json()["refund_attempt"]["amount"]) == order.total_amount
    assert refunded.json()["order"]["status"] == "CANCELLED"
    assert refunded.json()["order"]["payment_status"] == "REFUNDED"
    assert replayed.json()["refund_attempt"]["id"] == refunded.json()["refund_attempt"]["id"]
    assert attempt_count(db, order.id) == 3
    assert leave_slot(db, slot_id=slot.id, user_id=student.id)


def test_finalizer_excludes_unpaid_and_refunded_orders(db: Session) -> None:
    slot, student, other_student, item = payment_context(db)
    unpaid_order = create_payment_order(db, slot, student, item)
    join_slot(db, slot_id=slot.id, user_id=other_student.id)
    refunded_order = create_payment_order(db, slot, other_student, item)
    refunded_order.status = OrderStatus.CANCELLED
    refunded_order.payment_status = PaymentStatus.REFUNDED
    successful_payment = PaymentAttempt(
        order_id=refunded_order.id,
        attempt_type=PaymentAttemptType.PAYMENT,
        amount=refunded_order.total_amount,
        status=PaymentAttemptStatus.SUCCEEDED,
        idempotency_key=uuid4(),
        request_fingerprint="0" * 64,
        simulation_reference=f"sim_{uuid4().hex}",
        completed_at=datetime.now(UTC),
    )
    db.add(successful_payment)
    db.flush()
    db.add(
        PaymentAttempt(
            order_id=refunded_order.id,
            original_payment_attempt_id=successful_payment.id,
            attempt_type=PaymentAttemptType.REFUND,
            amount=refunded_order.total_amount,
            status=PaymentAttemptStatus.SUCCEEDED,
            idempotency_key=uuid4(),
            request_fingerprint="1" * 64,
            refund_kind=RefundKind.FULL.value,
            simulation_reference=f"sim_{uuid4().hex}",
            completed_at=datetime.now(UTC),
        )
    )
    db.commit()

    batch = finalize_batch(
        db,
        slot_id=slot.id,
        now=slot.expires_at + timedelta(seconds=1),
    )

    db.refresh(unpaid_order)
    db.refresh(refunded_order)
    assert batch is None
    assert unpaid_order.batch_id is None
    assert refunded_order.batch_id is None
    assert db.get(Slot, slot.id).status == SlotStatus.EXPIRED
    assert db.scalar(select(DeliveryBatch.id).where(DeliveryBatch.slot_id == slot.id)) is None


def test_postgres_concurrent_payment_cannot_create_two_successes(
    db: Session,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("SELECT FOR UPDATE semantics require PostgreSQL")
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    simulator_started = Event()
    continue_simulation = Event()
    second_started = Event()

    def slow_success(_: PaymentAttemptType) -> bool:
        simulator_started.set()
        if not continue_simulation.wait(timeout=5):
            raise TimeoutError("Payment concurrency test timed out")
        return True

    def first_payment() -> PaymentAttemptStatus:
        with session_factory() as session:
            action = initiate_payment(
                session,
                order_id=order.id,
                user_id=student.id,
                idempotency_key=uuid4(),
                simulator=slow_success,
            )
            assert action.attempt is not None
            return action.attempt.status

    def second_payment() -> str:
        second_started.set()
        with session_factory() as session:
            try:
                initiate_payment(
                    session,
                    order_id=order.id,
                    user_id=student.id,
                    idempotency_key=uuid4(),
                    simulator=lambda _: True,
                )
            except DomainError as exc:
                return exc.detail
        return "unexpected success"

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(first_payment)
        assert simulator_started.wait(timeout=5)
        second = pool.submit(second_payment)
        assert second_started.wait(timeout=5)
        sleep(0.15)
        assert not second.done()
        continue_simulation.set()
        assert first.result(timeout=5) == PaymentAttemptStatus.SUCCEEDED
        assert second.result(timeout=5) in {
            "Order already has a successful payment",
            "Order is not eligible for payment",
        }

    assert attempt_count(db, order.id) == 1


def test_postgres_concurrent_same_key_payment_returns_one_attempt(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent idempotency behavior requires PostgreSQL")
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    simulator_started = Event()
    continue_simulation = Event()
    second_started = Event()
    key = uuid4()

    def slow_success(_: PaymentAttemptType) -> bool:
        simulator_started.set()
        if not continue_simulation.wait(timeout=5):
            raise TimeoutError("Same-key payment test timed out")
        return True

    def pay(simulator: PaymentSimulator) -> UUID:
        with session_factory() as session:
            action = initiate_payment(
                session,
                order_id=order.id,
                user_id=student.id,
                idempotency_key=key,
                simulator=simulator,
            )
            assert action.attempt is not None
            return action.attempt.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(pay, slow_success)
        assert simulator_started.wait(timeout=5)

        def replay() -> UUID:
            second_started.set()
            return pay(lambda _: True)

        second = pool.submit(replay)
        assert second_started.wait(timeout=5)
        sleep(0.15)
        assert not second.done()
        continue_simulation.set()
        first_id = first.result(timeout=5)
        second_id = second.result(timeout=5)

    assert first_id == second_id
    assert attempt_count(db, order.id) == 1


def test_postgres_concurrent_mismatched_same_key_returns_one_attempt_and_conflict(
    db: Session,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent idempotency behavior requires PostgreSQL")
    slot, student, _, item = payment_context(db)
    first_order = create_payment_order(db, slot, student, item)
    second_order = create_payment_order(db, slot, student, item)
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    key = uuid4()
    first_started = Event()
    continue_first = Event()

    def slow_first(_: PaymentAttemptType) -> bool:
        first_started.set()
        if not continue_first.wait(timeout=5):
            raise TimeoutError("Concurrent mismatched-key test timed out")
        return True

    def pay(order_id: int, simulator: PaymentSimulator) -> tuple[str, UUID | None]:
        with session_factory() as session:
            try:
                action = initiate_payment(
                    session,
                    order_id=order_id,
                    user_id=student.id,
                    idempotency_key=key,
                    simulator=simulator,
                )
                return ("SUCCESS", action.attempt.id if action.attempt is not None else None)
            except DomainError as exc:
                return (str(exc.status_code), None)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(pay, first_order.id, slow_first)
        assert first_started.wait(timeout=5)
        second = pool.submit(pay, second_order.id, lambda _: True)
        continue_first.set()
        results = [first.result(timeout=5), second.result(timeout=5)]

    assert sum(result[0] == "SUCCESS" for result in results) == 1
    assert sum(result[0] == "409" for result in results) == 1
    assert attempt_count(db, first_order.id) + attempt_count(db, second_order.id) == 1


def test_postgres_new_idempotency_keys_are_globally_unique(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Global idempotency-key constraint requires PostgreSQL")
    slot, student, _, item = payment_context(db)
    first_order = create_payment_order(db, slot, student, item)
    second_order = create_payment_order(db, slot, student, item)
    key = uuid4()
    now = datetime.now(UTC)

    db.add(
        PaymentAttempt(
            order_id=first_order.id,
            attempt_type=PaymentAttemptType.PAYMENT,
            amount=first_order.total_amount,
            status=PaymentAttemptStatus.FAILED,
            idempotency_key=key,
            request_fingerprint="a" * 64,
            simulation_reference=f"sim_{uuid4().hex}",
            completed_at=now,
            created_at=now,
            updated_at=now,
        )
    )
    db.commit()
    db.add(
        PaymentAttempt(
            order_id=second_order.id,
            attempt_type=PaymentAttemptType.PAYMENT,
            amount=second_order.total_amount,
            status=PaymentAttemptStatus.FAILED,
            idempotency_key=key,
            request_fingerprint="b" * 64,
            simulation_reference=f"sim_{uuid4().hex}",
            completed_at=now,
            created_at=now,
            updated_at=now,
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    assert db.scalar(
        select(func.count(PaymentAttempt.id)).where(PaymentAttempt.idempotency_key == key)
    ) == 1


def test_postgres_concurrent_refunds_create_one_immutable_refund(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent refund behavior requires PostgreSQL")
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    payment = initiate_payment(
        db,
        order_id=order.id,
        user_id=student.id,
        idempotency_key=uuid4(),
        simulator=lambda _: True,
    )
    assert payment.attempt is not None
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    simulator_started = Event()
    continue_simulation = Event()
    second_started = Event()

    def slow_refund(_: PaymentAttemptType) -> bool:
        simulator_started.set()
        if not continue_simulation.wait(timeout=5):
            raise TimeoutError("Concurrent refund test timed out")
        return True

    def refund(simulator: PaymentSimulator, key: UUID) -> tuple[UUID | None, str]:
        with session_factory() as session:
            action = cancel_order(
                session,
                order_id=order.id,
                user_id=student.id,
                idempotency_key=key,
                simulator=simulator,
            )
            return (
                action.attempt.id if action.attempt is not None else None,
                action.order.payment_status.value,
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(refund, slow_refund, uuid4())
        assert simulator_started.wait(timeout=5)

        def second_refund() -> tuple[UUID | None, str]:
            second_started.set()
            return refund(lambda _: True, uuid4())

        second = pool.submit(second_refund)
        assert second_started.wait(timeout=5)
        sleep(0.15)
        assert not second.done()
        continue_simulation.set()
        first_result = first.result(timeout=5)
        second_result = second.result(timeout=5)

    assert first_result == second_result
    db.expire_all()
    attempts = list(
        db.scalars(
            select(PaymentAttempt)
            .where(PaymentAttempt.order_id == order.id)
            .order_by(PaymentAttempt.created_at, PaymentAttempt.id)
        ).all()
    )
    successful_refunds = [
        attempt
        for attempt in attempts
        if attempt.attempt_type == PaymentAttemptType.REFUND
        and attempt.status == PaymentAttemptStatus.SUCCEEDED
    ]
    assert len(successful_refunds) == 1
    assert successful_refunds[0].amount == payment.attempt.amount
    assert db.get(Order, order.id).status == OrderStatus.CANCELLED
    assert db.get(Order, order.id).payment_status == PaymentStatus.REFUNDED

    db.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION reject_payment_attempt_mutation() RETURNS trigger
            LANGUAGE plpgsql
            AS $$ BEGIN RAISE EXCEPTION 'payment attempt history is append-only'; END; $$
            """
        )
    )
    db.execute(text("DROP TRIGGER IF EXISTS trg_payment_attempts_immutable ON payment_attempts"))
    db.execute(
        text(
            """
            CREATE TRIGGER trg_payment_attempts_immutable
            BEFORE UPDATE OR DELETE ON payment_attempts
            FOR EACH ROW EXECUTE FUNCTION reject_payment_attempt_mutation()
            """
        )
    )
    db.commit()
    immutable_attempt_id = successful_refunds[0].id
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(
            update(PaymentAttempt)
            .where(PaymentAttempt.id == immutable_attempt_id)
            .values(amount=Decimal("0.01"))
        )
    db.rollback()
    db.expire_all()
    persisted_refund = db.get(PaymentAttempt, immutable_attempt_id)
    assert persisted_refund.amount == payment.attempt.amount
    assert attempt_count(db, order.id) == 2


def test_postgres_slot_finalization_serializes_with_payment(
    db: Session,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("SELECT FOR UPDATE semantics require PostgreSQL")
    slot, student, _, item = payment_context(db)
    order = create_payment_order(db, slot, student, item)
    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    simulator_started = Event()
    continue_simulation = Event()

    def slow_success(_: PaymentAttemptType) -> bool:
        simulator_started.set()
        if not continue_simulation.wait(timeout=5):
            raise TimeoutError("Slot-close race test timed out")
        return True

    def pay() -> PaymentAttemptStatus:
        with session_factory() as session:
            action = initiate_payment(
                session,
                order_id=order.id,
                user_id=student.id,
                idempotency_key=uuid4(),
                simulator=slow_success,
            )
            assert action.attempt is not None
            return action.attempt.status

    def finalize() -> int:
        with session_factory() as session:
            batch = finalize_batch(
                session,
                slot_id=slot.id,
                now=slot.expires_at + timedelta(seconds=1),
            )
            assert batch is not None
            return batch.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        payment_future = pool.submit(pay)
        assert simulator_started.wait(timeout=5)
        finalize_future = pool.submit(finalize)
        sleep(0.15)
        assert not finalize_future.done()
        continue_simulation.set()
        assert payment_future.result(timeout=5) == PaymentAttemptStatus.SUCCEEDED
        batch_id = finalize_future.result(timeout=5)

    db.expire_all()
    assert db.get(Slot, slot.id).status == SlotStatus.LOCKED
    assert db.get(Order, order.id).payment_status == PaymentStatus.PAID
    assert db.get(Order, order.id).batch_id == batch_id
    assert db.get(DeliveryBatch, batch_id).status == BatchStatus.SUBMITTED
