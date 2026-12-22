from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.campus import Campus
from app.models.enums import (
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    RefundKind,
    Role,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.restaurant import Restaurant
from app.models.slot import Slot, SlotParticipant
from app.models.student_reward import StudentRewardLedger
from app.models.user import User
from app.services.batch_service import finalize_batch


def _create_finalizable_slot(
    db: Session,
    *,
    paid_participant_count: int,
) -> tuple[Slot, list[User], User]:
    campus = Campus(
        name="Rewards Campus",
        code="REWARDS",
        pickup_point_name="Rewards Gate",
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name="Rewards Kitchen",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("10.00"),
        is_active=True,
    )
    db.add(restaurant)
    db.flush()

    users = [
        User(
            email=f"reward-{index}@example.test",
            full_name=f"Reward Student {index}",
            hashed_password="unused",
            role=Role.STUDENT,
            campus_id=campus.id,
        )
        for index in range(paid_participant_count + 1)
    ]
    db.add_all(users)
    db.commit()

    started_at = datetime.now(UTC) - timedelta(minutes=45)
    from app.services.slot_service import create_slot

    slot = create_slot(
        db,
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=users[0].id,
        starts_at=started_at,
        duration_minutes=45,
    )
    db.add_all(
        [
            SlotParticipant(slot_id=slot.id, user_id=user.id, joined_at=started_at)
            for user in users[1:]
        ]
    )

    for user in users[:paid_participant_count]:
        order = Order(
            slot_id=slot.id,
            user_id=user.id,
            restaurant_id=restaurant.id,
            campus_id=campus.id,
            status=OrderStatus.CONFIRMED,
            payment_status=PaymentStatus.PAID,
            items_subtotal=Decimal("100.00"),
            direct_item_tax_total=Decimal("0.00"),
            shared_item_charge_amount=Decimal("0.00"),
            delivery_fee=Decimal("0.00"),
            platform_fee=Decimal("0.00"),
            total_amount=Decimal("100.00"),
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
                request_fingerprint="r" * 64,
                simulation_reference=f"reward-payment-{order.id}",
                completed_at=started_at,
            )
        )
    db.commit()
    return slot, users[:paid_participant_count], users[-1]


def test_rewards_endpoint_requires_student_authentication(client) -> None:
    response = client.get("/api/v1/rewards/me")

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("participant_count", "coins_per_student"),
    [(1, 5), (3, 5), (4, 10), (6, 10), (7, 15)],
)
def test_slot_finalization_awards_tiered_rewards_once(
    client,
    db: Session,
    participant_count: int,
    coins_per_student: int,
) -> None:
    slot, eligible_students, unqualified_student = _create_finalizable_slot(
        db,
        paid_participant_count=participant_count,
    )

    batch = finalize_batch(
        db,
        slot_id=slot.id,
        now=slot.expires_at + timedelta(seconds=1),
    )

    assert batch is not None
    entries = list(
        db.scalars(select(StudentRewardLedger).where(StudentRewardLedger.slot_id == slot.id)).all()
    )
    assert len(entries) == participant_count
    assert {entry.coins for entry in entries} == {coins_per_student}
    assert {entry.participant_count for entry in entries} == {participant_count}

    # Reprocessing a closed slot must not duplicate its ledger credits.
    finalize_batch(db, slot_id=slot.id, now=slot.expires_at + timedelta(minutes=1))
    assert (
        db.scalar(select(StudentRewardLedger.id).where(StudentRewardLedger.slot_id == slot.id))
        is not None
    )
    assert (
        len(
            db.scalars(
                select(StudentRewardLedger).where(StudentRewardLedger.slot_id == slot.id)
            ).all()
        )
        == participant_count
    )

    own_rewards = client.get(
        "/api/v1/rewards/me",
        headers={"Authorization": f"Bearer {create_access_token(str(eligible_students[0].id))}"},
    )
    assert own_rewards.status_code == 200
    assert own_rewards.json()["balance_coins"] == coins_per_student
    assert own_rewards.json()["entries"][0]["participant_count"] == participant_count

    no_rewards = client.get(
        "/api/v1/rewards/me",
        headers={"Authorization": f"Bearer {create_access_token(str(unqualified_student.id))}"},
    )
    assert no_rewards.status_code == 200
    assert no_rewards.json() == {"balance_coins": 0, "entries": []}


def test_fully_refunded_order_does_not_earn_slot_rewards(db: Session) -> None:
    slot, eligible_students, _ = _create_finalizable_slot(db, paid_participant_count=1)
    order = db.scalar(select(Order).where(Order.user_id == eligible_students[0].id))
    assert order is not None
    payment = db.scalar(
        select(PaymentAttempt).where(
            PaymentAttempt.order_id == order.id,
            PaymentAttempt.attempt_type == PaymentAttemptType.PAYMENT,
        )
    )
    assert payment is not None
    db.add(
        PaymentAttempt(
            order_id=order.id,
            original_payment_attempt_id=payment.id,
            attempt_type=PaymentAttemptType.REFUND,
            amount=order.total_amount,
            status=PaymentAttemptStatus.SUCCEEDED,
            idempotency_key=uuid4(),
            request_fingerprint="f" * 64,
            simulation_reference=f"reward-refund-{order.id}",
            refund_kind=RefundKind.FULL.value,
            completed_at=slot.expires_at,
        )
    )
    db.commit()

    batch = finalize_batch(db, slot_id=slot.id, now=slot.expires_at + timedelta(seconds=1))

    assert batch is None
    assert (
        db.scalars(select(StudentRewardLedger).where(StudentRewardLedger.slot_id == slot.id)).all()
        == []
    )
