from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.enums import (
    OrderStatus,
    PaymentAttemptStatus,
    PaymentAttemptType,
    PaymentStatus,
    RefundKind,
)
from app.models.order import Order
from app.models.payment import PaymentAttempt
from app.models.student_reward import StudentRewardLedger


@dataclass(frozen=True)
class EligibleOrderMember:
    """An individual finalized order eligible for uniform batch rewards."""

    order_id: int
    user_id: int


@dataclass(frozen=True)
class BatchRewardEligibility:
    """Eligibility summary derived from a finalized batch's persisted membership."""

    batch_id: int
    slot_id: int
    eligible_order_count: int
    eligible_members: tuple[EligibleOrderMember, ...]


def coins_for_participant_count(participant_count: int) -> int:
    if participant_count < 1:
        raise ValueError("Participant count must be positive")
    if participant_count <= 3:
        return 5
    if participant_count <= 6:
        return 10
    return 15


def calculate_batch_reward_eligibility(
    db: Session,
    *,
    batch_id: int,
) -> BatchRewardEligibility:
    """Calculate reward eligibility from a finalized batch's immutable persisted membership."""
    batch = db.get(DeliveryBatch, batch_id)
    if batch is None:
        raise DomainError(f"Delivery batch {batch_id} not found", status_code=404)

    refunded_order = exists().where(
        PaymentAttempt.order_id == Order.id,
        PaymentAttempt.attempt_type == PaymentAttemptType.REFUND,
        PaymentAttempt.status == PaymentAttemptStatus.SUCCEEDED,
        PaymentAttempt.refund_kind == RefundKind.FULL.value,
    )
    orders = db.scalars(
        select(Order)
        .where(
            Order.batch_id == batch.id,
            Order.status == OrderStatus.CONFIRMED,
            Order.payment_status == PaymentStatus.PAID,
            ~refunded_order,
        )
        .order_by(Order.id)
    ).all()

    eligible_members = tuple(
        EligibleOrderMember(order_id=order.id, user_id=order.user_id) for order in orders
    )

    return BatchRewardEligibility(
        batch_id=batch.id,
        slot_id=batch.slot_id,
        eligible_order_count=len(eligible_members),
        eligible_members=eligible_members,
    )


def credit_batch_rewards(db: Session, *, eligibility: BatchRewardEligibility) -> None:
    if not eligibility.eligible_members:
        return
    coins = coins_for_participant_count(eligibility.eligible_order_count)

    for member in eligibility.eligible_members:
        existing = db.scalar(
            select(StudentRewardLedger.id).where(
                StudentRewardLedger.slot_id == eligibility.slot_id,
                StudentRewardLedger.user_id == member.user_id,
            )
        )
        if existing is not None:
            continue
        db.add(
            StudentRewardLedger(
                user_id=member.user_id,
                slot_id=eligibility.slot_id,
                participant_count=eligibility.eligible_order_count,
                coins=coins,
            )
        )
    db.flush()
