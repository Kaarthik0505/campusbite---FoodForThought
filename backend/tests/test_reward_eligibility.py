from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import DomainError
from app.services.reward_eligibility_service import (
    BatchRewardEligibility,
    DisabledRewardCreditAdapter,
    EligibleOrderMember,
    calculate_batch_reward_eligibility,
)


def test_calculate_batch_reward_eligibility_uses_persisted_batch_membership():
    batch = SimpleNamespace(id=42, slot_id=7)
    eligible_orders = [
        SimpleNamespace(id=101, student_id=1001),
        SimpleNamespace(id=102, student_id=1002),
    ]

    db = MagicMock()
    db.get.return_value = batch
    db.scalars.return_value.all.return_value = eligible_orders

    result = calculate_batch_reward_eligibility(db, batch_id=42)

    assert result == BatchRewardEligibility(
        batch_id=42,
        slot_id=7,
        eligible_order_count=2,
        eligible_members=(
            EligibleOrderMember(order_id=101, user_id=1001),
            EligibleOrderMember(order_id=102, user_id=1002),
        ),
        crediting_enabled=False,
    )
    assert result.crediting_enabled is False


def test_calculate_batch_reward_eligibility_handles_empty_eligible_orders():
    batch = SimpleNamespace(id=43, slot_id=8)

    db = MagicMock()
    db.get.return_value = batch
    db.scalars.return_value.all.return_value = []

    result = calculate_batch_reward_eligibility(db, batch_id=43)

    assert result.eligible_order_count == 0
    assert result.eligible_members == ()
    assert result.crediting_enabled is False


def test_calculate_batch_reward_eligibility_raises_for_missing_batch():
    db = MagicMock()
    db.get.return_value = None

    with pytest.raises(DomainError) as exc_info:
        calculate_batch_reward_eligibility(db, batch_id=999)

    assert exc_info.value.status_code == 404


def test_disabled_reward_credit_adapter_is_noop():
    db = MagicMock()
    eligibility = BatchRewardEligibility(
        batch_id=42,
        slot_id=7,
        eligible_order_count=2,
        eligible_members=(
            EligibleOrderMember(order_id=101, user_id=1001),
            EligibleOrderMember(order_id=102, user_id=1002),
        ),
        crediting_enabled=False,
    )

    adapter = DisabledRewardCreditAdapter()
    assert adapter.credit_batch_rewards(db, eligibility=eligibility) is None
    db.add.assert_not_called()
    db.commit.assert_not_called()
