from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.batch import DeliveryBatch
from app.models.enums import OrderStatus, PaymentStatus
from app.models.order import Order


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
    crediting_enabled: bool = False


class RewardCreditPort(Protocol):
    """Future versioned integration boundary for CampusBite Coins crediting."""

    def credit_batch_rewards(
        self,
        db: Session,
        *,
        eligibility: BatchRewardEligibility,
    ) -> None:
        """Credit uniform approved rewards for each eligible order in the batch."""
        ...


class DisabledRewardCreditAdapter:
    """No-op adapter used while reward tiers, values, and timing are pending approval."""

    def credit_batch_rewards(
        self,
        db: Session,
        *,
        eligibility: BatchRewardEligibility,
    ) -> None:
        return None


def calculate_batch_reward_eligibility(
    db: Session,
    *,
    batch_id: int,
) -> BatchRewardEligibility:
    """Calculate reward eligibility from a finalized batch's immutable persisted membership."""
    batch = db.get(DeliveryBatch, batch_id)
    if batch is None:
        raise DomainError(f"Delivery batch {batch_id} not found", status_code=404)

    orders = db.scalars(
        select(Order)
        .where(
            Order.batch_id == batch.id,
            Order.status == OrderStatus.CONFIRMED,
            Order.payment_status == PaymentStatus.PAID,
        )
        .order_by(Order.id)
    ).all()

    eligible_members = tuple(
        EligibleOrderMember(order_id=order.id, user_id=order.student_id)
        for order in orders
    )

    return BatchRewardEligibility(
        batch_id=batch.id,
        slot_id=batch.slot_id,
        eligible_order_count=len(eligible_members),
        eligible_members=eligible_members,
        crediting_enabled=False,
    )
