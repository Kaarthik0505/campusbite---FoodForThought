import hashlib
import importlib.util
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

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
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.restaurant import MenuItem, Restaurant
from app.models.user import User
from app.services.order_service import create_order
from app.services.payment_service import cancel_order, initiate_payment
from app.services.slot_service import create_slot


def _migration(filename: str, module_name: str):
    migration_path = Path(__file__).parents[1] / "alembic" / "versions" / filename
    spec = importlib.util.spec_from_file_location(module_name, migration_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load migration at {migration_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_payment_migration_chain(db: Session, direction: str) -> None:
    e4 = _migration(
        "e4b8c6d1a930_add_payment_attempt_history.py",
        "e4_payment_attempt_migration",
    )
    f5 = _migration(
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
    )
    g6 = _migration(
        "g6c1d2e3f4a5b_protect_cross_column_idempotency_keys.py",
        "g6_cross_column_idempotency_migration",
    )
    connection = db.connection()
    with Operations.context(MigrationContext.configure(connection)):
        if direction == "downgrade":
            g6.downgrade()
            f5.downgrade()
            e4.downgrade()
        else:
            e4.upgrade()
            f5.upgrade()
            g6.upgrade()


def _run_revision(db: Session, filename: str, module_name: str, operation: str) -> None:
    migration = _migration(filename, module_name)
    with Operations.context(MigrationContext.configure(db.connection())):
        getattr(migration, operation)()


def _run_item_refund_migration(db: Session, operation: str) -> None:
    _run_revision(
        db,
        "i8f4c2b9d1a0_add_item_refund_accounting.py",
        "i8_item_refund_migration",
        operation,
    )


def _insert_legacy_attempt(
    db: Session,
    *,
    order: Order,
    attempt_type: str,
    status: str,
    idempotency_key: UUID,
    created_at: datetime,
) -> UUID:
    attempt_id = uuid4()
    original_payment_attempt_id = None
    refund_kind = None
    if attempt_type == PaymentAttemptType.REFUND.value:
        original_payment_attempt_id = db.scalar(
            text(
                "SELECT id FROM payment_attempts WHERE order_id = :order_id "
                "AND attempt_type = 'PAYMENT' AND status = 'SUCCEEDED' "
                "ORDER BY created_at, id LIMIT 1"
            ),
            {"order_id": order.id},
        )
        if original_payment_attempt_id is None:
            raise RuntimeError("Legacy refund test requires a successful payment attempt")
        refund_kind = RefundKind.FULL.value
    db.execute(
        text(
            """
            INSERT INTO payment_attempts
                (id, order_id, original_payment_attempt_id, refund_kind,
                 attempt_type, amount, status, idempotency_key,
                 simulation_reference, completed_at, created_at, updated_at)
            VALUES
                (:id, :order_id, :original_payment_attempt_id, :refund_kind,
                 :attempt_type, :amount, :status, :idempotency_key,
                 :simulation_reference, :completed_at, :created_at, :updated_at)
            """
        ),
        {
            "id": attempt_id,
            "order_id": order.id,
            "original_payment_attempt_id": original_payment_attempt_id,
            "refund_kind": refund_kind,
            "attempt_type": attempt_type,
            "amount": order.total_amount,
            "status": status,
            "idempotency_key": idempotency_key,
            "simulation_reference": f"sim_{uuid4().hex}",
            "completed_at": created_at,
            "created_at": created_at,
            "updated_at": created_at,
        },
    )
    return attempt_id


def _install_immutability_trigger(db: Session) -> None:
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


def _seed_order(db: Session) -> Order:
    campus = Campus(
        name="Migration Test Campus",
        code=f"MIG-{uuid4().hex[:8]}",
        pickup_point_name="Migration Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name=f"Migration Restaurant {uuid4().hex[:6]}",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("10.00"),
        is_active=True,
    )
    student = User(
        email=f"{uuid4().hex}@migration.test",
        full_name="Migration Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([restaurant, student])
    db.commit()
    slot = create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        starts_at=datetime.now(UTC) + timedelta(minutes=5),
        duration_minutes=45,
    )
    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name="Migration meal",
        description="A test meal",
        price=Decimal("20.00"),
        is_available=True,
    )
    db.add(menu_item)
    db.commit()
    order: Order = create_order(
        db,
        slot_id=slot.id,
        user_id=student.id,
        items=[(menu_item.id, 1)],
    )
    return order


def _seed_attempt_history(
    db: Session,
    attempt_type: PaymentAttemptType,
    status: PaymentAttemptStatus,
) -> list[PaymentAttempt]:
    order = _seed_order(db)
    now = datetime.now(UTC)
    payment = PaymentAttempt(
        order_id=order.id,
        attempt_type=PaymentAttemptType.PAYMENT,
        amount=order.total_amount,
        status=(
            PaymentAttemptStatus.SUCCEEDED
            if attempt_type == PaymentAttemptType.REFUND
            else status
        ),
        idempotency_key=uuid4(),
        request_fingerprint="a" * 64,
        simulation_reference=f"sim_{uuid4().hex}",
        completed_at=now,
        created_at=now,
        updated_at=now,
    )
    attempts = [payment]
    if attempt_type == PaymentAttemptType.REFUND:
        db.add(payment)
        db.flush()
        order.payment_status = PaymentStatus.REFUNDED
        order.status = OrderStatus.CANCELLED
        attempts.append(
            PaymentAttempt(
                order_id=order.id,
                original_payment_attempt_id=payment.id,
                attempt_type=PaymentAttemptType.REFUND,
                amount=order.total_amount,
                status=PaymentAttemptStatus.SUCCEEDED,
                idempotency_key=uuid4(),
                request_fingerprint="b" * 64,
                refund_kind=RefundKind.FULL.value,
                simulation_reference=f"sim_{uuid4().hex}",
                completed_at=now,
                created_at=now + timedelta(seconds=1),
                updated_at=now + timedelta(seconds=1),
            )
        )
    elif status == PaymentAttemptStatus.SUCCEEDED:
        order.payment_status = PaymentStatus.PAID
        order.status = OrderStatus.CONFIRMED
    db.add_all(attempts)
    db.commit()
    return attempts


def test_f5_migration_backfills_existing_attempt_fingerprint(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Payment migration operations require PostgreSQL")
    _install_immutability_trigger(db)
    order = _seed_order(db)
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()

    idempotency_key = uuid4()
    now = datetime.now(UTC)
    attempt_id = _insert_legacy_attempt(
        db,
        order=order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.commit()

    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "upgrade",
    )
    db.commit()

    fingerprint_input = {
        "version": 1,
        "user_id": order.user_id,
        "order_id": order.id,
        "attempt_type": "PAYMENT",
        "amount": format(order.total_amount.quantize(Decimal("0.01")), ".2f"),
    }
    expected_fingerprint = hashlib.sha256(
        json.dumps(
            fingerprint_input,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    migrated = db.execute(
        text(
            "SELECT request_fingerprint, status, amount, idempotency_key, "
            "legacy_idempotency_key "
            "FROM payment_attempts WHERE id = :attempt_id"
        ),
        {"attempt_id": attempt_id},
    ).one()
    assert migrated.request_fingerprint == expected_fingerprint
    assert migrated.status == "FAILED"
    assert migrated.amount == order.total_amount
    assert migrated.idempotency_key is None
    assert migrated.legacy_idempotency_key == idempotency_key
    assert db.execute(
        text(
            "SELECT COUNT(*) FROM pg_trigger "
            "WHERE tgname = 'trg_payment_attempts_immutable' "
            "AND tgrelid = 'payment_attempts'::regclass AND NOT tgisinternal"
        )
    ).scalar_one() == 1


def test_f5_migration_preserves_and_replays_duplicate_keys_across_orders(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Payment migration operations require PostgreSQL")
    _install_immutability_trigger(db)
    first_order = _seed_order(db)
    second_order = _seed_order(db)
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()

    legacy_key = uuid4()
    first_attempt_id = _insert_legacy_attempt(
        db,
        order=first_order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC),
    )
    second_attempt_id = _insert_legacy_attempt(
        db,
        order=second_order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC) + timedelta(seconds=1),
    )
    db.commit()
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "upgrade",
    )
    db.commit()

    migrated_rows = list(
        db.execute(
            text(
                "SELECT id, legacy_idempotency_key, idempotency_key "
                "FROM payment_attempts WHERE legacy_idempotency_key = :legacy_key "
                "ORDER BY order_id"
            ),
            {"legacy_key": legacy_key},
        ).all()
    )
    assert [row.id for row in migrated_rows] == [first_attempt_id, second_attempt_id]
    assert all(row.idempotency_key is None for row in migrated_rows)

    first_replay = initiate_payment(
        db,
        order_id=first_order.id,
        user_id=first_order.user_id,
        idempotency_key=legacy_key,
        simulator=lambda _: True,
    )
    second_replay = initiate_payment(
        db,
        order_id=second_order.id,
        user_id=second_order.user_id,
        idempotency_key=legacy_key,
        simulator=lambda _: True,
    )
    assert first_replay.attempt is not None
    assert second_replay.attempt is not None
    assert first_replay.attempt.id == first_attempt_id
    assert second_replay.attempt.id == second_attempt_id
    assert first_replay.attempt.status == PaymentAttemptStatus.FAILED
    assert second_replay.attempt.status == PaymentAttemptStatus.FAILED

    before_downgrade = list(
        db.execute(
            text(
                "SELECT id, order_id, attempt_type::text AS attempt_type, "
                "status::text AS status, amount, legacy_idempotency_key, "
                "simulation_reference, completed_at, created_at, updated_at "
                "FROM payment_attempts ORDER BY id"
            )
        ).all()
    )
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()
    after_downgrade = list(
        db.execute(
            text(
                "SELECT id, order_id, attempt_type::text AS attempt_type, "
                "status::text AS status, amount, idempotency_key, "
                "simulation_reference, completed_at, created_at, updated_at "
                "FROM payment_attempts ORDER BY id"
            )
        ).all()
    )
    assert len(after_downgrade) == len(before_downgrade) == 2
    for before, after in zip(before_downgrade, after_downgrade, strict=True):
        assert after.idempotency_key == before.legacy_idempotency_key == legacy_key
        assert (
            after.id,
            after.order_id,
            after.attempt_type,
            after.status,
            after.amount,
            after.simulation_reference,
            after.completed_at,
            after.created_at,
            after.updated_at,
        ) == (
            before.id,
            before.order_id,
            before.attempt_type,
            before.status,
            before.amount,
            before.simulation_reference,
            before.completed_at,
            before.created_at,
            before.updated_at,
        )


def test_f5_migration_preserves_and_replays_duplicate_keys_across_attempt_types(
    db: Session,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Payment migration operations require PostgreSQL")
    _install_immutability_trigger(db)
    order = _seed_order(db)
    order.status = OrderStatus.CANCELLED
    order.payment_status = PaymentStatus.REFUNDED
    db.commit()
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()

    legacy_key = uuid4()
    payment_attempt_id = _insert_legacy_attempt(
        db,
        order=order,
        attempt_type="PAYMENT",
        status="SUCCEEDED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC),
    )
    refund_attempt_id = _insert_legacy_attempt(
        db,
        order=order,
        attempt_type="REFUND",
        status="SUCCEEDED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC) + timedelta(seconds=1),
    )
    db.commit()
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "upgrade",
    )
    db.commit()

    payment_replay = initiate_payment(
        db,
        order_id=order.id,
        user_id=order.user_id,
        idempotency_key=legacy_key,
        simulator=lambda _: True,
    )
    refund_replay = cancel_order(
        db,
        order_id=order.id,
        user_id=order.user_id,
        idempotency_key=legacy_key,
        simulator=lambda _: True,
    )
    assert payment_replay.attempt is not None
    assert refund_replay.attempt is not None
    assert payment_replay.attempt.id == payment_attempt_id
    assert refund_replay.attempt.id == refund_attempt_id
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()
    restored_attempts = list(
        db.execute(
            text(
                "SELECT id, attempt_type::text AS attempt_type, status::text AS status, "
                "amount, idempotency_key FROM payment_attempts "
                "WHERE id IN (:payment_id, :refund_id) ORDER BY attempt_type"
            ),
            {"payment_id": payment_attempt_id, "refund_id": refund_attempt_id},
        ).all()
    )
    assert len(restored_attempts) == 2
    assert {row.id for row in restored_attempts} == {payment_attempt_id, refund_attempt_id}
    assert all(row.idempotency_key == legacy_key for row in restored_attempts)


def test_g6_database_cross_column_key_protection(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Cross-column idempotency protection requires PostgreSQL")
    _install_immutability_trigger(db)
    first_order = _seed_order(db)
    second_order = _seed_order(db)

    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()
    legacy_key = uuid4()
    first_attempt_id = _insert_legacy_attempt(
        db,
        order=first_order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC),
    )
    second_attempt_id = _insert_legacy_attempt(
        db,
        order=second_order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC) + timedelta(seconds=1),
    )
    db.commit()
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "upgrade",
    )
    _run_revision(
        db,
        "g6c1d2e3f4a5b_protect_cross_column_idempotency_keys.py",
        "g6_cross_column_idempotency_migration",
        "upgrade",
    )
    db.commit()

    assert db.execute(
        text(
            "SELECT COUNT(*) FROM pg_trigger "
            "WHERE tgname = 'trg_payment_attempt_cross_column_key' "
            "AND tgrelid = 'payment_attempts'::regclass AND NOT tgisinternal"
        )
    ).scalar_one() == 1

    now = datetime.now(UTC)
    current_key_attempt = text(
        """
        INSERT INTO payment_attempts
            (id, order_id, attempt_type, amount, status, idempotency_key,
             legacy_idempotency_key, request_fingerprint, simulation_reference,
             completed_at, created_at, updated_at)
        VALUES
            (:id, :order_id, 'PAYMENT', :amount, 'FAILED', :idempotency_key,
             NULL, :fingerprint, :simulation_reference, :completed_at,
             :created_at, :updated_at)
        """
    )
    with pytest.raises(DBAPIError, match="reserved by payment attempt history"):
        db.execute(
            current_key_attempt,
            {
                "id": uuid4(),
                "order_id": first_order.id,
                "amount": first_order.total_amount,
                "idempotency_key": legacy_key,
                "fingerprint": "c" * 64,
                "simulation_reference": f"sim_{uuid4().hex}",
                "completed_at": now,
                "created_at": now,
                "updated_at": now,
            },
        )
    db.rollback()

    duplicate_legacy_count = db.scalar(
        text(
            "SELECT COUNT(*) FROM payment_attempts "
            "WHERE legacy_idempotency_key = :legacy_key"
        ),
        {"legacy_key": legacy_key},
    )
    assert duplicate_legacy_count == 2
    assert {
        db.scalar(
            text("SELECT id FROM payment_attempts WHERE id = :attempt_id"),
            {"attempt_id": first_attempt_id},
        ),
        db.scalar(
            text("SELECT id FROM payment_attempts WHERE id = :attempt_id"),
            {"attempt_id": second_attempt_id},
        ),
    } == {first_attempt_id, second_attempt_id}

    _run_revision(
        db,
        "g6c1d2e3f4a5b_protect_cross_column_idempotency_keys.py",
        "g6_cross_column_idempotency_migration",
        "downgrade",
    )
    db.commit()
    assert db.execute(
        text(
            "SELECT COUNT(*) FROM pg_trigger "
            "WHERE tgname = 'trg_payment_attempt_cross_column_key' "
            "AND tgrelid = 'payment_attempts'::regclass AND NOT tgisinternal"
        )
    ).scalar_one() == 0


def test_postgres_concurrent_legacy_replays_resolve_original_attempts(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Concurrent legacy replay requires PostgreSQL")
    _install_immutability_trigger(db)
    first_order = _seed_order(db)
    second_order = _seed_order(db)
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "downgrade",
    )
    db.commit()
    legacy_key = uuid4()
    first_attempt_id = _insert_legacy_attempt(
        db,
        order=first_order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC),
    )
    second_attempt_id = _insert_legacy_attempt(
        db,
        order=second_order,
        attempt_type="PAYMENT",
        status="FAILED",
        idempotency_key=legacy_key,
        created_at=datetime.now(UTC) + timedelta(seconds=1),
    )
    db.commit()
    _run_revision(
        db,
        "f5a1d9e7c432_bind_payment_idempotency.py",
        "f5_payment_idempotency_migration",
        "upgrade",
    )
    _run_revision(
        db,
        "g6c1d2e3f4a5b_protect_cross_column_idempotency_keys.py",
        "g6_cross_column_idempotency_migration",
        "upgrade",
    )
    db.commit()

    session_factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

    def replay(order: Order) -> UUID:
        with session_factory() as session:
            action = initiate_payment(
                session,
                order_id=order.id,
                user_id=order.user_id,
                idempotency_key=legacy_key,
                simulator=lambda _: True,
            )
            assert action.attempt is not None
            return action.attempt.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(replay, first_order)
        second_future = pool.submit(replay, second_order)
        first_id = first_future.result(timeout=5)
        second_id = second_future.result(timeout=5)

    assert first_id == first_attempt_id
    assert second_id == second_attempt_id
    assert db.scalar(
        text(
            "SELECT COUNT(*) FROM payment_attempts "
            "WHERE idempotency_key IS NOT NULL "
            "AND legacy_idempotency_key IS NULL"
        )
    ) == 0
    assert db.scalar(
        text("SELECT COUNT(*) FROM payment_attempts")
    ) == 2


def test_empty_payment_attempt_table_can_be_downgraded_and_reupgraded(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Payment migration operations require PostgreSQL")
    _install_immutability_trigger(db)

    _run_item_refund_migration(db, "downgrade")
    _run_payment_migration_chain(db, "downgrade")
    db.commit()
    assert db.execute(text("SELECT to_regclass('payment_attempts')")).scalar_one() is None

    _run_payment_migration_chain(db, "upgrade")
    _run_item_refund_migration(db, "upgrade")
    db.commit()
    assert (
        db.execute(text("SELECT to_regclass('payment_attempts')")).scalar_one()
        == "payment_attempts"
    )


def test_item_refund_migration_backfills_original_payment_association(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Item refund migration operations require PostgreSQL")
    _install_immutability_trigger(db)
    order = _seed_order(db)
    _run_item_refund_migration(db, "downgrade")
    payment_id = uuid4()
    refund_id = uuid4()
    now = datetime.now(UTC)
    common = {
        "order_id": order.id,
        "amount": order.total_amount,
        "simulation_reference": f"sim_{uuid4().hex}",
        "completed_at": now,
        "created_at": now,
        "updated_at": now,
    }
    db.execute(
        text(
            """
            INSERT INTO payment_attempts
                (id, order_id, attempt_type, amount, status, idempotency_key,
                 request_fingerprint, simulation_reference, completed_at, created_at, updated_at)
            VALUES
                (:id, :order_id, 'PAYMENT', :amount, 'SUCCEEDED', :idempotency_key,
                 :request_fingerprint, :simulation_reference, :completed_at,
                 :created_at, :updated_at)
            """
        ),
        {
            **common,
            "id": payment_id,
            "idempotency_key": uuid4(),
            "request_fingerprint": "a" * 64,
            "simulation_reference": f"sim_{uuid4().hex}",
        },
    )
    db.execute(
        text(
            """
            INSERT INTO payment_attempts
                (id, order_id, attempt_type, amount, status, idempotency_key,
                 request_fingerprint, simulation_reference, completed_at, created_at, updated_at)
            VALUES
                (:id, :order_id, 'REFUND', :amount, 'SUCCEEDED', :idempotency_key,
                 :request_fingerprint, :simulation_reference, :completed_at,
                 :created_at, :updated_at)
            """
        ),
        {
            **common,
            "id": refund_id,
            "idempotency_key": uuid4(),
            "request_fingerprint": "b" * 64,
            "simulation_reference": f"sim_{uuid4().hex}",
        },
    )
    db.commit()

    _run_item_refund_migration(db, "upgrade")
    db.commit()
    migrated_refund = db.execute(
        text(
            "SELECT original_payment_attempt_id, refund_kind FROM payment_attempts "
            "WHERE id = :refund_id"
        ),
        {"refund_id": refund_id},
    ).one()
    assert migrated_refund.original_payment_attempt_id == payment_id
    assert migrated_refund.refund_kind == RefundKind.FULL.value
    assert db.execute(
        text(
            "SELECT COUNT(*) FROM pg_trigger WHERE tgname = 'trg_payment_attempts_immutable' "
            "AND tgrelid = 'payment_attempts'::regclass AND NOT tgisinternal"
        )
    ).scalar_one() == 1
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(
            text("UPDATE payment_attempts SET refund_kind = 'ITEM_PARTIAL' WHERE id = :id"),
            {"id": refund_id},
        )
    db.rollback()


def test_item_refund_migration_refuses_unassociated_historical_refund(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Item refund migration operations require PostgreSQL")
    order = _seed_order(db)
    _run_item_refund_migration(db, "downgrade")
    now = datetime.now(UTC)
    db.execute(
        text(
            """
            INSERT INTO payment_attempts
                (id, order_id, attempt_type, amount, status, idempotency_key,
                 request_fingerprint, simulation_reference, completed_at, created_at, updated_at)
            VALUES
                (:id, :order_id, 'REFUND', :amount, 'FAILED', :idempotency_key,
                 :request_fingerprint, :simulation_reference, :completed_at,
                 :created_at, :updated_at)
            """
        ),
        {
            "id": uuid4(),
            "order_id": order.id,
            "amount": order.total_amount,
            "idempotency_key": uuid4(),
            "request_fingerprint": "c" * 64,
            "simulation_reference": f"sim_{uuid4().hex}",
            "completed_at": now,
            "created_at": now,
            "updated_at": now,
        },
    )
    db.commit()

    with pytest.raises(RuntimeError, match="no successful payment"):
        _run_item_refund_migration(db, "upgrade")
    db.rollback()
    assert db.scalar(
        text("SELECT COUNT(*) FROM payment_attempts WHERE attempt_type = 'REFUND'")
    ) == 1


@pytest.mark.parametrize(
    ("attempt_type", "status"),
    [
        (PaymentAttemptType.PAYMENT, PaymentAttemptStatus.FAILED),
        (PaymentAttemptType.PAYMENT, PaymentAttemptStatus.SUCCEEDED),
        (PaymentAttemptType.REFUND, PaymentAttemptStatus.SUCCEEDED),
    ],
)
def test_payment_attempt_history_blocks_e4_downgrade_without_data_loss(
    db: Session,
    attempt_type: PaymentAttemptType,
    status: PaymentAttemptStatus,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("Payment migration operations require PostgreSQL")
    _install_immutability_trigger(db)
    attempts = _seed_attempt_history(db, attempt_type, status)
    before = [
        (
            row.id,
            row.order_id,
            row.attempt_type,
            row.status,
            row.amount,
            row.idempotency_key,
            row.legacy_idempotency_key,
            row.request_fingerprint,
            row.simulation_reference,
            row.completed_at,
            row.created_at,
            row.updated_at,
        )
        for row in attempts
    ]

    with pytest.raises(RuntimeError, match="payment/refund history"):
        _run_payment_migration_chain(db, "downgrade")
    db.rollback()

    after = list(
        db.scalars(
            select(PaymentAttempt).order_by(PaymentAttempt.created_at, PaymentAttempt.id)
        ).all()
    )
    assert [
        (
            row.id,
            row.order_id,
            row.attempt_type,
            row.status,
            row.amount,
            row.idempotency_key,
            row.legacy_idempotency_key,
            row.request_fingerprint,
            row.simulation_reference,
            row.completed_at,
            row.created_at,
            row.updated_at,
        )
        for row in after
    ] == before
    assert db.execute(
        text(
            "SELECT COUNT(*) FROM pg_trigger "
            "WHERE tgname = 'trg_payment_attempts_immutable' "
            "AND tgrelid = 'payment_attempts'::regclass AND NOT tgisinternal"
        )
    ).scalar_one() == 1
    assert db.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'payment_attempts' "
            "AND column_name = 'request_fingerprint'"
        )
    ).scalar_one() == 1


def test_batch_membership_migration_downgrade_guard_preserves_history(db: Session) -> None:
    order = _seed_order(db)
    batch = DeliveryBatch(
        slot_id=order.slot_id,
        campus_id=order.campus_id,
        restaurant_id=order.restaurant_id,
        status=BatchStatus.CREATED,
        total_delivery_charge=Decimal("10.00"),
    )
    db.add(batch)
    db.flush()
    order.batch_id = batch.id
    db.commit()

    with pytest.raises(RuntimeError, match="finalized order membership exists"):
        _run_revision(
            db,
            "h7b3c9d1e4f6_finalize_slot_batches.py",
            "h7_batch_membership_migration",
            "downgrade",
        )

    db.rollback()
    assert db.scalar(select(Order.batch_id).where(Order.id == order.id)) == batch.id
    assert db.execute(text("SELECT batch_id FROM slot_event_outbox LIMIT 0")).all() == []
