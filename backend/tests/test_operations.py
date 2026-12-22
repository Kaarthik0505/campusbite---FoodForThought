from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.exceptions import DomainError
from app.core.security import create_access_token
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.delivery import DeliveryAssignment, DeliveryTracking
from app.models.enums import (
    AssignmentStatus,
    BatchStatus,
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    FleetRouteMilestone,
    OrderStatus,
    PaymentStatus,
    Role,
    SlotStatus,
)
from app.models.order import Order
from app.models.pickup import PickupRecord
from app.models.restaurant import Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.services.operations_service import (
    arrival_batch,
    create_or_update_assignment,
    dispatch_batch,
    update_assignment_status,
)
from app.websocket.manager import manager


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


def create_tracking(db, batch, status=DeliveryTrackingStatus.AWAITING_PICKUP):
    tracking = DeliveryTracking(
        batch_id=batch.id,
        status=status,
        allocation_status=FleetAllocationStatus.ALLOCATED,
        route_milestone=FleetRouteMilestone.AT_RESTAURANT,
        route_progress=50,
        route_waypoints=[
            {"latitude": 0.0, "longitude": 0.0},
            {"latitude": 0.5, "longitude": 0.5},
            {"latitude": 1.0, "longitude": 1.0},
        ],
    )
    db.add(tracking)
    db.commit()
    return tracking


def test_operations_routes_require_operations_role(client, db) -> None:
    _, _, _, _, _, _ = create_operations_entities(db)
    student = db.scalar(select(User).where(User.role == Role.STUDENT))
    token = create_access_token(str(student.id))
    response = client.get(
        "/api/v1/operations/overview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/v1/operations/batches/1/allocation/assign", {"vehicle_id": 1}),
        ("/api/v1/operations/batches/1/dispatch", None),
        ("/api/v1/operations/batches/1/arrival", None),
        ("/api/v1/operations/orders/1/pickup/verify", {"otp_code": "123456"}),
    ],
)
def test_student_cannot_use_operations_mutations(client, db, path, payload) -> None:
    _, _, student, _, _, _ = create_operations_entities(db)
    response = client.post(
        path,
        json=payload,
        headers={"Authorization": f"Bearer {create_access_token(str(student.id))}"},
    )
    assert response.status_code == 403


def test_student_cannot_mark_delivery_in_transit(client, db) -> None:
    _, _, student, _, _, _ = create_operations_entities(db)
    response = client.patch(
        "/api/v1/operations/batches/1/assignment/status",
        json={"status": "IN_TRANSIT"},
        headers={"Authorization": f"Bearer {create_access_token(str(student.id))}"},
    )
    assert response.status_code == 403


def test_assignment_dispatch_and_arrival_are_transactional(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)

    assignment = create_or_update_assignment(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )
    assert assignment.status == AssignmentStatus.ASSIGNED
    db.refresh(batch)
    assert batch.status == BatchStatus.ASSIGNED
    tracking = create_tracking(db, batch)

    batch = dispatch_batch(db, batch_id=batch.id)
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment is not None
    assert assignment.status == AssignmentStatus.PICKED_UP
    db.refresh(batch)
    assert batch.status == BatchStatus.DISPATCHED

    tracking.status = DeliveryTrackingStatus.ARRIVED
    db.commit()
    batch = arrival_batch(db, batch_id=batch.id)
    assignment = db.scalar(
        select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
    )
    assert assignment is not None
    assert assignment.status == AssignmentStatus.ARRIVED
    db.refresh(batch)
    assert batch.status == BatchStatus.ARRIVED


def test_assignment_before_ready_is_rejected(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)
    batch.status = BatchStatus.SUBMITTED
    db.commit()

    with pytest.raises(DomainError, match="ready batch"):
        create_or_update_assignment(
            db,
            batch_id=batch.id,
            partner_name="Campus Driver",
            partner_phone="+10000000000",
        )


def test_invalid_delivery_transitions_leave_batch_unchanged(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)

    with pytest.raises(DomainError, match="assigned state"):
        dispatch_batch(db, batch_id=batch.id)
    with pytest.raises(DomainError, match="dispatched state"):
        arrival_batch(db, batch_id=batch.id)

    db.refresh(batch)
    assert batch.status == BatchStatus.READY


def test_delivery_progress_moves_from_picked_up_to_in_transit(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)
    create_or_update_assignment(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )
    create_tracking(db, batch)
    dispatch_batch(db, batch_id=batch.id)

    assignment = update_assignment_status(
        db, batch_id=batch.id, status=AssignmentStatus.IN_TRANSIT
    )
    assert assignment.status == AssignmentStatus.IN_TRANSIT

    with pytest.raises(DomainError, match="Cannot move assignment from IN_TRANSIT"):
        update_assignment_status(
            db, batch_id=batch.id, status=AssignmentStatus.IN_TRANSIT
        )


def test_delivery_cannot_go_in_transit_before_dispatch(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)
    create_or_update_assignment(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )

    with pytest.raises(DomainError, match="Cannot move assignment from ASSIGNED"):
        update_assignment_status(
            db, batch_id=batch.id, status=AssignmentStatus.IN_TRANSIT
        )

    db.refresh(batch)
    assert batch.status == BatchStatus.ASSIGNED


def test_duplicate_assignment_is_rejected_without_state_change(db) -> None:
    _, _, _, _, _, batch = create_operations_entities(db)
    first = create_or_update_assignment(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )

    with pytest.raises(DomainError, match="ready batch"):
        create_or_update_assignment(
            db,
            batch_id=batch.id,
            partner_name="Second Driver",
            partner_phone="+10000000001",
        )

    db.refresh(batch)
    assert batch.status == BatchStatus.ASSIGNED
    assignments = list(
        db.scalars(
            select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
        )
    )
    assert len(assignments) == 1
    assert assignments[0].id == first.id


def test_in_transit_route_publishes_committed_status_and_exposes_it_in_queue(
    client,
    db,
    monkeypatch,
) -> None:
    _, _, _, operations, _, batch = create_operations_entities(db)
    create_or_update_assignment(
        db,
        batch_id=batch.id,
        partner_name="Campus Driver",
        partner_phone="+10000000000",
    )
    create_tracking(db, batch)
    dispatch_batch(db, batch_id=batch.id)
    events: list[dict[str, object]] = []

    async def capture_broadcast(
        rooms: tuple[tuple[str, str], ...],
        message: dict[str, object],
    ) -> None:
        assert rooms[0] == ("batch", str(batch.id))
        assert message["payload"]["assignment_status"] == "IN_TRANSIT"
        assignment = db.scalar(
            select(DeliveryAssignment).where(DeliveryAssignment.batch_id == batch.id)
        )
        assert assignment is not None
        assert assignment.status == AssignmentStatus.IN_TRANSIT
        events.append(message)

    monkeypatch.setattr(manager, "broadcast_rooms", capture_broadcast)
    token = create_access_token(str(operations.id))
    response = client.patch(
        f"/api/v1/operations/batches/{batch.id}/assignment/status",
        json={"status": "IN_TRANSIT"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "IN_TRANSIT"
    assert len(events) == 1
    detail_response = client.get(
        f"/api/v1/operations/batches/{batch.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail_response.status_code == 200
    assert detail_response.json()["assignment_status"] == "IN_TRANSIT"


def test_pickup_completion_event_is_order_scoped_and_contains_no_credentials(
    client,
    db,
    monkeypatch,
) -> None:
    _, _, student, operations, slot, batch = create_operations_entities(db)
    batch.status = BatchStatus.ARRIVED
    order = Order(
        slot_id=slot.id,
        user_id=student.id,
        restaurant_id=slot.restaurant_id,
        campus_id=slot.campus_id,
        batch_id=batch.id,
        status=OrderStatus.ARRIVED,
        payment_status=PaymentStatus.PAID,
        items_subtotal=Decimal("10.00"),
        delivery_fee=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        total_amount=Decimal("10.00"),
    )
    db.add(order)
    db.flush()
    db.add(
        PickupRecord(
            order_id=order.id,
            otp_code="123456",
            qr_token="private-qr-token",
            is_collected=False,
        )
    )
    db.add(
        DeliveryAssignment(
            batch_id=batch.id,
            partner_name="Campus Driver",
            partner_phone="+10000000000",
            status=AssignmentStatus.ARRIVED,
            assigned_at=datetime.now(timezone.utc),
            dispatched_at=datetime.now(timezone.utc),
            arrived_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    events: list[tuple[tuple[tuple[str, str], ...], dict[str, object]]] = []

    async def capture_broadcast(
        rooms: tuple[tuple[str, str], ...],
        message: dict[str, object],
    ) -> None:
        db.expire_all()
        assert db.get(Order, order.id).status == OrderStatus.COLLECTED
        assert db.get(DeliveryBatch, batch.id).status == BatchStatus.COMPLETED
        events.append((rooms, message))

    monkeypatch.setattr(manager, "broadcast_rooms", capture_broadcast)
    response = client.post(
        f"/api/v1/operations/orders/{order.id}/pickup/verify",
        json={"otp_code": "123456"},
        headers={"Authorization": f"Bearer {create_access_token(str(operations.id))}"},
    )

    assert response.status_code == 200
    assert "123456" not in response.text
    assert "private-qr-token" not in response.text
    pickup_events = [
        (rooms, event)
        for rooms, event in events
        if event["event_type"] == "pickup.completed"
    ]
    assert len(pickup_events) == 1
    rooms, event = pickup_events[0]
    assert rooms == (("order", str(order.id)),)
    assert event["event_type"] == "pickup.completed"
    assert event["entity_id"] == str(order.id)
    assert "123456" not in str(event["payload"])
    assert "private-qr-token" not in str(event["payload"])
