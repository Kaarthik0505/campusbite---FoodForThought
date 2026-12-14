from collections.abc import Iterable
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def calculate_delivery_shares(
    total_charge: Decimal,
    confirmed_order_ids: Iterable[int],
    cancelled_order_ids: Iterable[int] = (),
) -> dict[int, Decimal]:
    try:
        charge = Decimal(total_charge).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Delivery charge must be a finite decimal amount") from exc
    if not charge.is_finite() or charge < 0 or charge > Decimal("99999999.99"):
        raise ValueError("Delivery charge must be finite, non-negative, and fit Numeric(10, 2)")

    cancelled = set(cancelled_order_ids)
    order_ids = [order_id for order_id in confirmed_order_ids if order_id not in cancelled]
    if len(order_ids) != len(set(order_ids)):
        raise ValueError("Order IDs must be unique")
    if not order_ids:
        return {}

    total_cents = int(charge * 100)
    base_cents, remainder_cents = divmod(total_cents, len(order_ids))
    shares = {
        order_id: (
            Decimal(base_cents + (remainder_cents if index == 0 else 0)) / 100
        ).quantize(CENT)
        for index, order_id in enumerate(order_ids)
    }
    if sum(shares.values(), Decimal("0.00")) != charge:
        raise ArithmeticError("Allocated delivery shares do not equal the batch total")
    return shares
