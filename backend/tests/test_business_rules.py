from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
    Role,
    SlotStatus,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot, SlotEventOutbox
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.order_service import create_order
from app.services.pickup_service import verify_pickup
from app.services.slot_service import create_slot, join_slot, leave_slot


def create_domain_entities(db: Session):
    campus_a = Campus(
        name="Campus A",
        code="CAMPUS-A",
        pickup_point_name="Campus A Gate",
        is_active=True,
    )
    campus_b = Campus(
        name="Campus B",
        code="CAMPUS-B",
        pickup_point_name="Campus B Gate",
        is_active=True,
    )
    db.add_all([campus_a, campus_b])
    db.flush()

    restaurant_a = Restaurant(
        campus_id=campus_a.id,
        name="Restaurant A",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("50.00"),
        is_active=True,
    )
    restaurant_a2 = Restaurant(
        campus_id=campus_a.id,
        name="Restaurant A2",
        cuisine_type="Italian",
        base_delivery_fee=Decimal("45.00"),
        is_active=True,
    )
    db.add_all([restaurant_a, restaurant_a2])
    db.flush()

    student_a = User(
        email="student.a@test.local",
        full_name="Student A",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus_a.id,
    )
    student_b = User(
        email="student.b@test.local",
        full_name="Student B",
        hashed_password="not-used",
        role=Role.STUDENT,
        campus_id=campus_b.id,
    )
    db.add_all([student_a, student_b])
    db.commit()
    return campus_a, campus_b, restaurant_a, restaurant_a2, student_a, student_b


def create_test_slot(
    db: Session,
    campus: Campus,
    restaurant: Restaurant,
    creator: User,
    *,
    duration_minutes: int = 45,
    starts_at: datetime | None = None,
) -> Slot:
    return create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=creator.id,
        duration_minutes=duration_minutes,
        starts_at=starts_at or datetime.now(UTC) + timedelta(minutes=5),
    )


def add_order(
    db: Session,
    slot: Slot,
    user: User,
    restaurant_id: int,
    *,
    status: OrderStatus = OrderStatus.CONFIRMED,
    payment_status: PaymentStatus = PaymentStatus.PAID,
) -> Order:
    order = Order(
        slot_id=slot.id,
        user_id=user.id,
        restaurant_id=restaurant_id,
        campus_id=slot.campus_id,
        status=status,
        payment_status=payment_status,
        items_subtotal=Decimal("20.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("20.00"),
    )
    db.add(order)
    db.flush()
    if payment_status in (PaymentStatus.PAID, PaymentStatus.REFUNDED):
        completed_at = datetime.now(UTC)
        db.add(
            PaymentAttempt(
                order_id=order.id,
                attempt_type=PaymentAttemptType.PAYMENT,
                amount=order.total_amount,
                status=PaymentAttemptStatus.SUCCEEDED,
                idempotency_key=uuid4(),
                request_fingerprint="0" * 64,
                simulation_reference=f"sim_{uuid4().hex}",
                completed_at=completed_at,
            )
        )
    db.commit()
    return order


@pytest.mark.parametrize("duration", [30, 45, 60])
def test_slot_creation_accepts_valid_durations(db: Session, duration: int) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)

    slot = create_test_slot(db, campus_a, restaurant_a, student_a, duration_minutes=duration)

    assert slot.duration_minutes == duration
    assert slot.expires_at - slot.starts_at == timedelta(minutes=duration)


@pytest.mark.parametrize("duration", [29, 61])
def test_slot_creation_rejects_out_of_range_durations(db: Session, duration: int) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)

    with pytest.raises(DomainError, match="between 30 and 60"):
        create_test_slot(db, campus_a, restaurant_a, student_a, duration_minutes=duration)


def test_student_from_other_campus_cannot_join_slot(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)

    with pytest.raises(DomainError, match="same campus"):
        join_slot(db, slot_id=slot.id, user_id=student_b.id)


def test_orders_from_different_restaurants_cannot_share_batch(db: Session) -> None:
    campus_a, _, restaurant_a, restaurant_a2, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    add_order(db, slot, student_a, restaurant_a.id)

    with pytest.raises(IntegrityError):
        add_order(db, slot, student_b, restaurant_a2.id)
    db.rollback()

    assert db.scalar(select(DeliveryBatch).where(DeliveryBatch.slot_id == slot.id)) is None


def test_expired_slot_rejects_new_participants(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(
        db,
        campus_a,
        restaurant_a,
        student_a,
        duration_minutes=30,
        starts_at=datetime.now(UTC) - timedelta(minutes=31),
    )

    with pytest.raises(DomainError, match="expired"):
        join_slot(db, slot_id=slot.id, user_id=student_b.id)

    with pytest.raises(DomainError, match="expired"):
        create_order(db, slot_id=slot.id, user_id=student_a.id, items=[(1, 1)])


def test_order_creation_keeps_items_individual_and_requires_active_slot(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    menu_item = MenuItem(
        restaurant_id=restaurant_a.id,
        name="Rice bowl",
        description="A single student meal",
        price=Decimal("12.50"),
        is_available=True,
    )
    db.add(menu_item)
    db.commit()

    order = create_order(
        db,
        slot_id=slot.id,
        user_id=student_a.id,
        items=[(menu_item.id, 2)],
    )

    assert order.items_subtotal == Decimal("25.00")
    assert order.delivery_fee == Decimal("50.00")
    assert order.platform_fee == Decimal("0.00")
    assert order.total_amount == Decimal("75.00")
    assert order.status == OrderStatus.PENDING_PAYMENT
    assert len(order.items) == 1
    assert order.items[0].quantity == 2
    assert order.items[0].menu_item_name == "Rice bowl"


def test_finalizer_preserves_per_order_fees_and_submits_batch(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    paid_order = add_order(db, slot, student_a, restaurant_a.id)
    unpaid_order = add_order(
        db,
        slot,
        student_b,
        restaurant_a.id,
        status=OrderStatus.PENDING_PAYMENT,
        payment_status=PaymentStatus.PENDING,
    )

    batch = finalize_batch(
        db,
        slot_id=slot.id,
        now=slot.expires_at + timedelta(seconds=1),
    )

    db.refresh(paid_order)
    db.refresh(unpaid_order)
    assert batch is not None
    assert batch.status == BatchStatus.SUBMITTED
    assert batch.total_delivery_charge is None
    assert batch.finalized_at is not None
    assert paid_order.batch_id == batch.id
    assert unpaid_order.batch_id is None
    assert paid_order.delivery_fee == Decimal("0.00")
    assert unpaid_order.delivery_fee == Decimal("0.00")
    assert unpaid_order.status == OrderStatus.PENDING_PAYMENT


@pytest.mark.parametrize(
    "attempt_status",
    [None, PaymentAttemptStatus.FAILED],
)
def test_finalizer_requires_a_successful_persisted_payment_attempt(
    db: Session,
    attempt_status: PaymentAttemptStatus | None,
) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    order = Order(
        slot_id=slot.id,
        user_id=student_a.id,
        restaurant_id=restaurant_a.id,
        campus_id=campus_a.id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("20.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("20.00"),
    )
    db.add(order)
    db.flush()
    if attempt_status is not None:
        db.add(
            PaymentAttempt(
                order_id=order.id,
                attempt_type=PaymentAttemptType.PAYMENT,
                amount=order.total_amount,
                status=attempt_status,
                idempotency_key=uuid4(),
                request_fingerprint="0" * 64,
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

    db.refresh(order)
    assert batch is None
    assert order.batch_id is None
    assert db.get(Slot, slot.id).status == SlotStatus.EXPIRED
    assert db.scalar(select(DeliveryBatch.id).where(DeliveryBatch.slot_id == slot.id)) is None


def test_finalization_rolls_back_membership_and_events_if_event_queue_fails(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    order = add_order(db, slot, student_a, restaurant_a.id)

    def fail_batch_event(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated outbox failure")

    monkeypatch.setattr(
        "app.services.batch_service._queue_batch_created_event",
        fail_batch_event,
    )
    with pytest.raises(RuntimeError, match="simulated outbox failure"):
        finalize_batch(
            db,
            slot_id=slot.id,
            now=slot.expires_at + timedelta(seconds=1),
        )

    db.expire_all()
    assert db.get(Slot, slot.id).status == SlotStatus.OPEN
    assert db.get(Order, order.id).batch_id is None
    assert db.scalar(select(DeliveryBatch.id).where(DeliveryBatch.slot_id == slot.id)) is None
    assert db.scalar(
        select(SlotEventOutbox.id).where(SlotEventOutbox.slot_id == slot.id)
    ) is None


def test_multiple_orders_are_allowed_for_same_participant_and_slot(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    menu_item = MenuItem(
        restaurant_id=restaurant_a.id,
        name="Rice bowl",
        description="A single student meal",
        price=Decimal("12.50"),
        is_available=True,
    )
    db.add(menu_item)
    db.commit()

    first_order = create_order(
        db, slot_id=slot.id, user_id=student_a.id, items=[(menu_item.id, 1)]
    )
    second_order = create_order(
        db, slot_id=slot.id, user_id=student_a.id, items=[(menu_item.id, 2)]
    )

    assert first_order.id != second_order.id


def test_participant_cannot_leave_with_uncancelled_order(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    add_order(
        db,
        slot,
        student_a,
        restaurant_a.id,
        status=OrderStatus.PENDING_PAYMENT,
        payment_status=PaymentStatus.PENDING,
    )

    with pytest.raises(DomainError, match="Cancel your order"):
        leave_slot(db, slot_id=slot.id, user_id=student_a.id)


def test_participant_can_leave_after_unpaid_order_is_cancelled(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    order = add_order(
        db,
        slot,
        student_a,
        restaurant_a.id,
        status=OrderStatus.CANCELLED,
        payment_status=PaymentStatus.PENDING,
    )

    assert leave_slot(db, slot_id=slot.id, user_id=student_a.id)
    db.refresh(order)
    assert order.status == OrderStatus.CANCELLED


def test_batch_finalization_locks_membership(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    add_order(db, slot, student_a, restaurant_a.id)
    batch = finalize_batch(
        db,
        slot_id=slot.id,
        now=slot.expires_at + timedelta(seconds=1),
    )
    assert batch is not None

    with pytest.raises(DomainError, match="not open"):
        join_slot(db, slot_id=slot.id, user_id=student_b.id)


def test_student_cannot_access_operations_endpoint(client, db: Session) -> None:
    _, _, _, _, student_a, _ = create_domain_entities(db)
    token = create_access_token(str(student_a.id))

    response = client.get(
        "/api/v1/operations/health",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_restaurant_cannot_access_operations_endpoint(client, db: Session) -> None:
    _, _, restaurant_a, _, _, _ = create_domain_entities(db)
    restaurant_user = User(
        email="restaurant.operations.test@campusbite.local",
        full_name="Restaurant Test User",
        hashed_password="not-used",
        role=Role.RESTAURANT,
        restaurant_id=restaurant_a.id,
    )
    db.add(restaurant_user)
    db.commit()

    token = create_access_token(str(restaurant_user.id))
    response = client.get(
        "/api/v1/operations/health",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_operations_health_requires_authentication(client) -> None:
    response = client.get("/api/v1/operations/health")

    assert response.status_code == 401


def test_pickup_credential_cannot_be_used_for_another_order(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    first_order = add_order(
        db, slot, student_a, restaurant_a.id, status=OrderStatus.ARRIVED
    )
    second_order = add_order(
        db, slot, student_b, restaurant_a.id, status=OrderStatus.ARRIVED
    )
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus_a.id,
        restaurant_id=restaurant_a.id,
        status=BatchStatus.CREATED,
        total_delivery_charge=Decimal("50.00"),
        finalized_at=datetime.now(UTC),
    )
    db.add(batch)
    db.flush()
    first_order.batch_id = batch.id
    second_order.batch_id = batch.id
    batch.status = BatchStatus.ARRIVED
    db.add_all(
        [
            PickupRecord(
                order_id=first_order.id,
                otp_code="111111",
                qr_token="qr-first",
                is_collected=False,
            ),
            PickupRecord(
                order_id=second_order.id,
                otp_code="222222",
                qr_token="qr-second",
                is_collected=False,
            ),
        ]
    )
    db.commit()

    with pytest.raises(DomainError, match="does not match"):
        verify_pickup(db, order_id=first_order.id, otp_code="222222")

    first_record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == first_order.id)
    )
    assert first_record is not None
    assert first_record.is_collected is False


@pytest.mark.parametrize(
    ("otp_code", "qr_token", "detail"),
    [
        (None, None, "exactly one"),
        ("111111", "qr-first", "exactly one"),
    ],
)
def test_pickup_requires_exactly_one_credential(
    db: Session,
    otp_code: str | None,
    qr_token: str | None,
    detail: str,
) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    order = add_order(db, slot, student_a, restaurant_a.id, status=OrderStatus.ARRIVED)
    db.add(
        PickupRecord(
            order_id=order.id,
            otp_code="111111",
            qr_token="qr-first",
            is_collected=False,
        )
    )
    db.commit()

    with pytest.raises(DomainError, match=detail):
        verify_pickup(
            db,
            order_id=order.id,
            otp_code=otp_code,
            qr_token=qr_token,
        )


def test_pickup_before_arrival_does_not_mutate_records(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, _ = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    order = add_order(db, slot, student_a, restaurant_a.id, status=OrderStatus.DISPATCHED)
    record = PickupRecord(
        order_id=order.id,
        otp_code="111111",
        qr_token="qr-first",
        is_collected=False,
    )
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus_a.id,
        restaurant_id=restaurant_a.id,
        status=BatchStatus.DISPATCHED,
        total_delivery_charge=Decimal("50.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.flush()
    order.batch_id = batch.id
    db.add(record)
    db.commit()

    with pytest.raises(DomainError, match="has not arrived"):
        verify_pickup(db, order_id=order.id, otp_code="111111")

    db.refresh(order)
    db.refresh(record)
    assert order.status == OrderStatus.DISPATCHED
    assert record.is_collected is False
    assert record.collected_at is None
    assert record.verified_by_id is None


def test_repeated_pickup_is_rejected_without_mutation(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    order = add_order(db, slot, student_a, restaurant_a.id, status=OrderStatus.ARRIVED)
    record = PickupRecord(
        order_id=order.id,
        otp_code="111111",
        qr_token="qr-first",
        is_collected=True,
        collected_at=datetime.now(timezone.utc),
        verified_by_id=student_b.id,
    )
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus_a.id,
        restaurant_id=restaurant_a.id,
        status=BatchStatus.ARRIVED,
        total_delivery_charge=Decimal("50.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.flush()
    order.batch_id = batch.id
    db.add(record)
    db.commit()

    with pytest.raises(DomainError, match="already been collected"):
        verify_pickup(db, order_id=order.id, otp_code="111111")

    db.refresh(order)
    db.refresh(record)
    assert order.status == OrderStatus.ARRIVED
    assert record.is_collected is True
    assert record.collected_at is not None
    assert record.verified_by_id == student_b.id


def test_successful_pickup_marks_only_the_exact_order_collected(db: Session) -> None:
    campus_a, _, restaurant_a, _, student_a, student_b = create_domain_entities(db)
    slot = create_test_slot(db, campus_a, restaurant_a, student_a)
    collected_order = add_order(
        db, slot, student_a, restaurant_a.id, status=OrderStatus.ARRIVED
    )
    other_order = add_order(
        db, slot, student_b, restaurant_a.id, status=OrderStatus.ARRIVED
    )
    collected_record = PickupRecord(
        order_id=collected_order.id,
        otp_code="111111",
        qr_token="qr-first",
        is_collected=False,
    )
    other_record = PickupRecord(
        order_id=other_order.id,
        otp_code="222222",
        qr_token="qr-second",
        is_collected=False,
    )
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus_a.id,
        restaurant_id=restaurant_a.id,
        status=BatchStatus.ARRIVED,
        total_delivery_charge=Decimal("50.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    operations_user = User(
        email="operations.pickup.test@campusbite.local",
        full_name="Operations Pickup Test",
        hashed_password="not-used",
        role=Role.OPERATIONS,
    )
    db.add_all([batch, operations_user])
    db.flush()
    collected_order.batch_id = batch.id
    other_order.batch_id = batch.id
    db.add_all([collected_record, other_record])
    db.commit()

    record = verify_pickup(
        db,
        order_id=collected_order.id,
        qr_token="qr-first",
        verified_by_id=operations_user.id,
    )

    db.refresh(collected_order)
    db.refresh(other_order)
    db.refresh(other_record)
    assert record.is_collected is True
    assert record.verified_by_id == operations_user.id
    assert record.collected_at is not None
    assert collected_order.status == OrderStatus.COLLECTED
    assert other_record.is_collected is False
    assert other_order.status == OrderStatus.ARRIVED
