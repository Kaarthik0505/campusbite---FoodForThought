import importlib.util
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from threading import Barrier, BrokenBarrierError, Event
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.enums import (
    AssignmentStatus,
    BatchStatus,
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    FleetRouteMilestone,
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    Role,
)
from app.models.delivery import (
    DeliveryAssignment,
    DeliveryTracking,
    FleetClassConfig,
    FleetVehicle,
)
from app.models.order import Order, OrderItem
from app.models.pickup import PickupRecord
from app.models.payment import PaymentAttempt
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot, SlotEventOutbox, SlotParticipant
from app.models.user import User
from app.services.batch_service import finalize_batch
from app.models.enums import VehicleType
from app.services.fleet_service import assign_fleet_vehicle
from app.services.operations_service import (
    create_or_update_assignment,
    dispatch_batch,
    update_assignment_status,
)
from app.services.pickup_service import verify_pickup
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


def test_postgres_rejects_duplicate_delivery_assignment(db: Session) -> None:
    slot, _, _ = create_slot_with_users(db)
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=BatchStatus.READY,
        total_delivery_charge=Decimal("10.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.commit()
    db.add(
        DeliveryAssignment(
            batch_id=batch.id,
            partner_name="Campus Driver",
            partner_phone="+10000000000",
            status=AssignmentStatus.ASSIGNED,
            assigned_at=datetime.now(timezone.utc),
        )
    )
    db.commit()

    db.add(
        DeliveryAssignment(
            batch_id=batch.id,
            partner_name="Second Driver",
            partner_phone="+10000000001",
            status=AssignmentStatus.ASSIGNED,
            assigned_at=datetime.now(timezone.utc),
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_postgres_concurrent_assignment_allows_one_winner(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent row locking semantics require PostgreSQL")

    slot, _, _ = create_slot_with_users(db)
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=BatchStatus.READY,
        total_delivery_charge=Decimal("10.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.commit()

    session_factory = sessionmaker(bind=db.get_bind())
    barrier = Barrier(2)
    outcomes: list[str] = []

    def try_assign(partner_number: int) -> None:
        worker_db = session_factory()
        try:
            barrier.wait(timeout=5)
            create_or_update_assignment(
                worker_db,
                batch_id=batch.id,
                partner_name=f"Campus Driver {partner_number}",
                partner_phone=f"+1000000000{partner_number}",
            )
            outcomes.append("assigned")
        except (DomainError, BrokenBarrierError):
            outcomes.append("rejected")
        finally:
            worker_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(try_assign, number) for number in (1, 2)]
        for future in futures:
            future.result(timeout=10)

    db.expire_all()
    refreshed_batch = db.get(DeliveryBatch, batch.id)
    assignments = list(
        db.scalars(
            select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
        )
    )
    assert sorted(outcomes) == ["assigned", "rejected"]
    assert refreshed_batch is not None
    assert refreshed_batch.status == BatchStatus.ASSIGNED
    assert len(assignments) == 1


def test_postgres_concurrent_fleet_assignment_reserves_vehicle_once(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent row locking semantics require PostgreSQL")

    slot, student, _ = create_slot_with_users(db)
    second_slot = create_slot(
        db,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        creator_id=student.id,
        starts_at=datetime.now(UTC) + timedelta(days=1),
        duration_minutes=45,
    )
    batches = []
    for batch_slot in (slot, second_slot):
        batch = DeliveryBatch(
            slot_id=batch_slot.id,
            campus_id=batch_slot.campus_id,
            restaurant_id=batch_slot.restaurant_id,
            status=BatchStatus.READY,
            total_delivery_charge=Decimal("10.00"),
            finalized_at=datetime.now(UTC),
        )
        db.add(batch)
        db.flush()
        order = Order(
            batch_id=batch.id,
            slot_id=batch_slot.id,
            user_id=student.id,
            campus_id=batch_slot.campus_id,
            restaurant_id=batch_slot.restaurant_id,
            status=OrderStatus.READY,
            payment_status=PaymentStatus.PAID,
            items_subtotal=Decimal("10.00"),
            delivery_fee=Decimal("0.00"),
            platform_fee=Decimal("0.00"),
            total_amount=Decimal("10.00"),
        )
        db.add(order)
        db.flush()
        menu_item = MenuItem(
            restaurant_id=batch_slot.restaurant_id,
            name=f"Concurrency item {batch.id}",
            description="Test item",
            price=Decimal("10.00"),
            is_available=True,
            load_units=1,
        )
        db.add(menu_item)
        db.flush()
        db.add(
            OrderItem(
                order_id=order.id,
                menu_item_id=menu_item.id,
                menu_item_name=menu_item.name,
                quantity=1,
                load_units_snapshot=1,
                unit_price=Decimal("10.00"),
                line_total=Decimal("10.00"),
            )
        )
        batches.append(batch)
    config = FleetClassConfig(
        vehicle_type=VehicleType.TWO_WHEELER,
        maximum_fleet_count=1,
        minimum_vehicle_capacity=1,
        maximum_vehicle_capacity=10,
    )
    vehicle = FleetVehicle(
        code=f"FLEET-CONCURRENT-{uuid4().hex[:8]}",
        name="Concurrent assignment vehicle",
        vehicle_type=VehicleType.TWO_WHEELER,
        campus_id=slot.campus_id,
        min_item_capacity=1,
        max_item_capacity=10,
        is_active=True,
        is_operational=True,
        is_available=True,
    )
    db.add_all([config, vehicle])
    db.commit()

    session_factory = sessionmaker(bind=db.get_bind())
    barrier = Barrier(2)
    outcomes: list[str] = []

    def try_assign(batch_id: int) -> None:
        worker_db = session_factory()
        try:
            barrier.wait(timeout=5)
            assign_fleet_vehicle(
                worker_db,
                batch_id=batch_id,
                vehicle_id=vehicle.id,
            )
            outcomes.append("assigned")
        except (DomainError, BrokenBarrierError):
            outcomes.append("rejected")
        finally:
            worker_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(try_assign, batch.id) for batch in batches]
        for future in futures:
            future.result(timeout=10)

    db.expire_all()
    assert sorted(outcomes) == ["assigned", "rejected"]
    assert db.get(FleetVehicle, vehicle.id).is_available is False
    assignments = list(
        db.scalars(
            select(DeliveryAssignment).where(
                DeliveryAssignment.batch_id.in_([batch.id for batch in batches])
            )
        )
    )
    assert len(assignments) == 1


def test_postgres_concurrent_in_transit_transition_allows_one_winner(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent row locking semantics require PostgreSQL")

    slot, _, _ = create_slot_with_users(db)
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=BatchStatus.READY,
        total_delivery_charge=Decimal("10.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.commit()
    create_or_update_assignment(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )
    db.add(
        DeliveryTracking(
            batch_id=batch.id,
            status=DeliveryTrackingStatus.AWAITING_PICKUP,
            allocation_status=FleetAllocationStatus.ALLOCATED,
            route_milestone=FleetRouteMilestone.AT_RESTAURANT,
            route_progress=50,
            route_waypoints=[
                {"latitude": 0.0, "longitude": 0.0},
                {"latitude": 0.5, "longitude": 0.5},
                {"latitude": 1.0, "longitude": 1.0},
            ],
        )
    )
    db.commit()
    dispatch_batch(db, batch_id=batch.id)

    session_factory = sessionmaker(bind=db.get_bind())
    barrier = Barrier(2)
    outcomes: list[str] = []

    def mark_in_transit() -> None:
        worker_db = session_factory()
        try:
            barrier.wait(timeout=5)
            update_assignment_status(
                worker_db,
                batch_id=batch.id,
                status=AssignmentStatus.IN_TRANSIT,
            )
            outcomes.append("changed")
        except (DomainError, BrokenBarrierError):
            outcomes.append("rejected")
        finally:
            worker_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(mark_in_transit) for _ in range(2)]
        for future in futures:
            future.result(timeout=10)

    db.expire_all()
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert sorted(outcomes) == ["changed", "rejected"]
    assert assignment is not None
    assert assignment.status == AssignmentStatus.IN_TRANSIT


def test_postgres_concurrent_pickup_verification_allows_one_winner(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent row locking semantics require PostgreSQL")

    slot, first_student, _ = create_slot_with_users(db)
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=BatchStatus.ARRIVED,
        total_delivery_charge=Decimal("10.00"),
        finalized_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.flush()
    assignment = DeliveryAssignment(
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
        status=AssignmentStatus.ARRIVED,
        assigned_at=datetime.now(timezone.utc),
        dispatched_at=datetime.now(timezone.utc),
        arrived_at=datetime.now(timezone.utc),
    )
    db.add(assignment)
    order = Order(
        batch_id=batch.id,
        slot_id=slot.id,
        user_id=first_student.id,
        campus_id=slot.campus_id,
        restaurant_id=slot.restaurant_id,
        status=OrderStatus.ARRIVED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(order)
    db.flush()
    record = PickupRecord(
        order_id=order.id,
        otp_code="111111",
        qr_token="qr-concurrent",
        is_collected=False,
    )
    db.add(record)
    db.commit()

    session_factory = sessionmaker(bind=db.get_bind())
    barrier = Barrier(2)
    outcomes: list[str] = []

    def verify_with_otp() -> None:
        worker_db = session_factory()
        try:
            barrier.wait(timeout=5)
            verify_pickup(worker_db, order_id=order.id, otp_code="111111")
            outcomes.append("otp")
        except (DomainError, BrokenBarrierError):
            outcomes.append("otp-rejected")
        finally:
            worker_db.close()

    def verify_with_qr() -> None:
        worker_db = session_factory()
        try:
            barrier.wait(timeout=5)
            verify_pickup(worker_db, order_id=order.id, qr_token="qr-concurrent")
            outcomes.append("qr")
        except (DomainError, BrokenBarrierError):
            outcomes.append("qr-rejected")
        finally:
            worker_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(verify_with_otp), pool.submit(verify_with_qr)]
        for future in futures:
            future.result(timeout=10)

    db.expire_all()
    refreshed_record = db.scalar(
        select(PickupRecord).where(PickupRecord.order_id == order.id)
    )
    refreshed_order = db.get(Order, order.id)
    assert refreshed_record is not None
    assert refreshed_record.is_collected is True
    assert refreshed_record.collected_at is not None
    assert refreshed_order is not None
    assert refreshed_order.status == OrderStatus.COLLECTED
    assert sorted(outcomes) in (
        ["otp", "qr-rejected"],
        ["otp-rejected", "qr"],
    )
