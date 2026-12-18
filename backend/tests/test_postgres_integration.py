import importlib.util
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.enums import (
    BatchStatus,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot, SlotEventOutbox, SlotParticipant
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.services.slot_service import create_slot, join_slot


def install_batch_membership_triggers(db: Session) -> None:
    migration_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "h7b3c9d1e4f6_finalize_slot_batches.py"
    )
    spec = importlib.util.spec_from_file_location("batch_membership_migration", migration_path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    db.execute(text(migration.MEMBERSHIP_TRIGGER_FUNCTION_DDL))
    db.execute(text(migration.MEMBERSHIP_TRIGGER_DDL))
    db.execute(text(migration.MEMBERSHIP_BATCH_TRIGGER_FUNCTION_DDL))
    db.execute(text(migration.MEMBERSHIP_BATCH_TRIGGER_DDL))
    db.commit()


def create_slot_with_users(db: Session) -> tuple[Slot, User, User]:
    campus = Campus(
        name="Integration Campus",
        code="INTEGRATION",
        pickup_point_name="Integration Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name="Integration Restaurant",
        cuisine_type="Fusion",
        base_delivery_fee=Decimal("25.00"),
        is_active=True,
    )
    first_student = User(
        email="first.integration@test.local",
        full_name="First Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    second_student = User(
        email="second.integration@test.local",
        full_name="Second Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([restaurant, first_student, second_student])
    db.commit()
    slot = create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=first_student.id,
        starts_at=datetime.now(UTC) + timedelta(minutes=5),
        duration_minutes=45,
    )
    return slot, first_student, second_student


def test_partial_index_enforces_active_participant_but_allows_multiple_orders(db: Session) -> None:
    slot, first_student, second_student = create_slot_with_users(db)
    participant = join_slot(db, slot_id=slot.id, user_id=second_student.id)

    db.add(
        SlotParticipant(
            slot_id=slot.id,
            user_id=second_student.id,
            joined_at=datetime.now(UTC),
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    participant.left_at = datetime.now(UTC)
    db.commit()
    rejoined = join_slot(db, slot_id=slot.id, user_id=second_student.id)
    assert rejoined.id != participant.id

    active_order = Order(
        slot_id=slot.id,
        user_id=first_student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        status=OrderStatus.PENDING_PAYMENT,
        payment_status=PaymentStatus.PENDING,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(active_order)
    db.commit()
    duplicate_order = Order(
        slot_id=slot.id,
        user_id=first_student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(duplicate_order)
    db.commit()
    assert duplicate_order.id != active_order.id

    active_order = db.get(Order, active_order.id)
    assert active_order is not None
    active_order.status = OrderStatus.CANCELLED
    db.commit()


def test_postgres_slot_lock_serializes_join_with_batch_finalization(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("SELECT FOR UPDATE semantics require PostgreSQL")

    slot, first_student, second_student = create_slot_with_users(db)
    order = Order(
        slot_id=slot.id,
        user_id=first_student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(order)
    db.flush()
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
    db.execute(select(Slot).where(Slot.id == slot.id).with_for_update()).scalar_one()

    started = Event()
    finished = Event()
    join_result: list[str] = []
    session_factory = Session

    def try_join() -> None:
        worker_db = session_factory(bind=db.get_bind())
        try:
            started.set()
            join_slot(worker_db, slot_id=slot.id, user_id=second_student.id)
            join_result.append("joined")
        except DomainError:
            join_result.append("rejected")
        finally:
            worker_db.close()
            finished.set()

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(try_join)
        assert started.wait(timeout=2)
        time.sleep(0.15)
        assert not finished.is_set()

        batch = finalize_batch(
            db,
            slot_id=slot.id,
            now=slot.expires_at + timedelta(seconds=1),
        )
        assert batch is not None
        assert batch.status == BatchStatus.SUBMITTED

        assert finished.wait(timeout=5)

    assert join_result == ["rejected"]


def test_postgres_concurrent_finalization_creates_one_batch_and_event(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent finalization requires PostgreSQL row locks")

    install_batch_membership_triggers(db)
    slot, first_student, _ = create_slot_with_users(db)
    order = Order(
        slot_id=slot.id,
        user_id=first_student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(order)
    db.flush()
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

    session_factory = Session
    finalized_at = slot.expires_at + timedelta(seconds=1)

    def finalize() -> int:
        with session_factory(bind=db.get_bind()) as session:
            batch = finalize_batch(session, slot_id=slot.id, now=finalized_at)
            assert batch is not None
            return batch.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: finalize(), range(2)))

    db.expire_all()
    assert results[0] == results[1]
    assert db.scalar(
        select(func.count(DeliveryBatch.id)).where(DeliveryBatch.slot_id == slot.id)
    ) == 1
    assert db.get(Order, order.id).batch_id == results[0]
    assert db.scalar(
        select(func.count(SlotEventOutbox.id)).where(
            SlotEventOutbox.event_type == "batch.created",
            SlotEventOutbox.batch_id == results[0],
        )
    ) == 1


def test_postgres_order_membership_cannot_be_removed_or_inserted_directly(
    db: Session,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Membership immutability trigger requires PostgreSQL")

    install_batch_membership_triggers(db)

    slot, first_student, second_student = create_slot_with_users(db)
    member = Order(
        slot_id=slot.id,
        user_id=first_student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=BatchStatus.CREATED,
        total_delivery_charge=None,
    )
    db.add_all([member, batch])
    db.flush()
    member.batch_id = batch.id
    db.commit()

    batch.status = BatchStatus.SUBMITTED
    batch.finalized_at = datetime.now(UTC)
    db.commit()
    with pytest.raises(DBAPIError, match="immutable"):
        db.execute(
            update(Order)
            .where(Order.id == member.id)
            .values(batch_id=None)
        )
        db.commit()
    db.rollback()

    batch = db.get(DeliveryBatch, batch.id)
    assert batch is not None
    batch.status = BatchStatus.CREATED
    with pytest.raises(DBAPIError, match="finalized batch state is immutable"):
        db.commit()
    db.rollback()

    late_order = Order(
        slot_id=slot.id,
        user_id=second_student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        batch_id=batch.id,
        status=OrderStatus.CONFIRMED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(late_order)
    with pytest.raises(DBAPIError, match="only be assigned"):
        db.flush()
    db.rollback()


@pytest.mark.parametrize(
    ("record_type", "mismatched_field"),
    [
        ("order", "campus"),
        ("order", "restaurant"),
        ("batch", "campus"),
        ("batch", "restaurant"),
    ],
)
def test_postgres_rejects_slot_campus_or_restaurant_mismatches(
    db: Session,
    record_type: str,
    mismatched_field: str,
) -> None:
    slot, first_student, _ = create_slot_with_users(db)
    other_campus = Campus(
        name="Other Integration Campus",
        code="OTHER-INTEGRATION",
        pickup_point_name="Other Gate",
        is_active=True,
    )
    db.add(other_campus)
    db.flush()
    other_restaurant = Restaurant(
        campus_id=slot.campus_id,
        name="Other Integration Restaurant",
        cuisine_type="Fusion",
        base_delivery_fee=Decimal("10.00"),
        is_active=True,
    )
    db.add(other_restaurant)
    db.flush()

    campus_id = other_campus.id if mismatched_field == "campus" else slot.campus_id
    restaurant_id = (
        other_restaurant.id if mismatched_field == "restaurant" else slot.restaurant_id
    )
    if record_type == "order":
        record = Order(
            slot_id=slot.id,
            user_id=first_student.id,
            campus_id=campus_id,
            restaurant_id=restaurant_id,
            status=OrderStatus.CONFIRMED,
            payment_status=PaymentStatus.PAID,
            items_subtotal=Decimal("10.00"),
            delivery_fee=Decimal("0.00"),
            platform_fee=Decimal("0.00"),
            total_amount=Decimal("10.00"),
        )
    else:
        record = DeliveryBatch(
            slot_id=slot.id,
            campus_id=campus_id,
            restaurant_id=restaurant_id,
            status=BatchStatus.CREATED,
            total_delivery_charge=Decimal("10.00"),
        )
    db.add(record)

    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_postgres_rejects_negative_menu_item_price(db: Session) -> None:
    slot, _, _ = create_slot_with_users(db)
    db.add(
        MenuItem(
            restaurant_id=slot.restaurant_id,
            name="Negative Price Item",
            price=Decimal("-0.01"),
            is_available=True,
        )
    )

    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_postgres_rejects_negative_restaurant_delivery_fee(db: Session) -> None:
    slot, _, _ = create_slot_with_users(db)
    db.add(
        Restaurant(
            campus_id=slot.campus_id,
            name="Negative Fee Restaurant",
            cuisine_type="Fusion",
            base_delivery_fee=Decimal("-0.01"),
            is_active=True,
        )
    )

    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_postgres_rejects_incorrect_order_total(db: Session) -> None:
    slot, first_student, _ = create_slot_with_users(db)
    db.add(
        Order(
            slot_id=slot.id,
            user_id=first_student.id,
            campus_id=slot.campus_id,
            restaurant_id=slot.restaurant_id,
            status=OrderStatus.CONFIRMED,
            payment_status=PaymentStatus.PAID,
            items_subtotal=Decimal("10.00"),
            delivery_fee=Decimal("1.00"),
            platform_fee=Decimal("0.00"),
            total_amount=Decimal("10.00"),
        )
    )

    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
