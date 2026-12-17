from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.core.exceptions import DomainError
from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryAssignment
from app.models.enums import AssignmentStatus, BatchStatus, Role, SlotStatus
from app.models.restaurant import Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.operations_service import (
    assign_delivery_partner,
    dispatch_batch,
    mark_batch_arrived,
)
import pytest
from sqlalchemy import select


def create_operations_entities(db):
    campus = Campus(
        name="Operations Campus",
        code="OPERATIONS-CAMPUS",
        pickup_point_name="Operations Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name="Operations Restaurant",
        cuisine_type="Test",
        base_delivery_fee=Decimal("10.00"),
        is_active=True,
    )
    student = User(
        email="operations.student@test.local",
        full_name="Operations Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    operations = User(
        email="operations@test.local",
        full_name="Operations User",
        hashed_password="unused",
        role=Role.OPERATIONS,
    )
    db.add_all([restaurant, student, operations])
    db.flush()
    now = datetime.now(timezone.utc)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        status=SlotStatus.OPEN,
        duration_minutes=45,
        starts_at=now,
        expires_at=now + timedelta(minutes=45),
    )
    db.add(slot)
    db.flush()
    batch = DeliveryBatch(
        slot_id=slot.id,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        status=BatchStatus.READY,
        total_delivery_charge=Decimal("10.00"),
        finalized_at=now,
    )
    db.add(batch)
    db.commit()
    return campus, restaurant, student, operations, slot, batch


def test_operations_routes_require_operations_role(client, db) -> None:
    _, _, _, _, _, _ = create_operations_entities(db)
    student = db.scalar(select(User).where(User.role == Role.STUDENT))
    token = create_access_token(str(student.id))
    response = client.get(
        "/api/v1/operations/overview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_assignment_dispatch_and_arrival_are_transactional(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)

    assignment = assign_delivery_partner(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )
    assert assignment.status == AssignmentStatus.ASSIGNED
    db.refresh(batch)
    assert batch.status == BatchStatus.ASSIGNED

    assignment = dispatch_batch(db, batch_id=batch.id)
    assert assignment.status == AssignmentStatus.PICKED_UP
    db.refresh(batch)
    assert batch.status == BatchStatus.DISPATCHED

    assignment = mark_batch_arrived(db, batch_id=batch.id)
    assert assignment.status == AssignmentStatus.ARRIVED
    db.refresh(batch)
    assert batch.status == BatchStatus.ARRIVED


def test_assignment_before_ready_is_rejected(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)
    batch.status = BatchStatus.SUBMITTED
    db.commit()

    with pytest.raises(DomainError, match="READY"):
        assign_delivery_partner(
            db,
            batch_id=batch.id,
            partner_name="Campus Driver",
            partner_phone="+10000000000",
        )
