from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.models.enums import OrderStatus, PaymentStatus, Role
from app.models.order import Order, OrderItem
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import SlotParticipant
from app.models.user import User
from app.services.slot_service import ensure_slot_accepts_members


def create_order(
    db: Session,
    *,
    slot_id: int,
    user_id: int,
    items: Sequence[tuple[int, int]],
) -> Order:
    try:
        slot = ensure_slot_accepts_members(db, slot_id)
        user = db.get(User, user_id)
        if user is None:
            raise DomainError("User not found", status_code=404)
        if user.role != Role.STUDENT or user.campus_id != slot.campus_id:
            raise DomainError("Student and slot must belong to the same campus", status_code=403)
        restaurant = db.get(Restaurant, slot.restaurant_id)
        if restaurant is None or not restaurant.is_active:
            raise DomainError("Slot restaurant is unavailable", status_code=409)
        participant = db.scalar(
            select(SlotParticipant.id).where(
                SlotParticipant.slot_id == slot.id,
                SlotParticipant.user_id == user.id,
                SlotParticipant.left_at.is_(None),
            )
        )
        if participant is None:
            raise DomainError("Student must join the slot before ordering", status_code=409)
        if not items:
            raise DomainError("An order must contain at least one menu item")

        menu_item_ids = [menu_item_id for menu_item_id, _ in items]
        if len(menu_item_ids) != len(set(menu_item_ids)):
            raise DomainError("Each menu item may appear only once in an order")
        if any(quantity <= 0 for _, quantity in items):
            raise DomainError("Item quantities must be positive")

        menu_items = {
            menu_item.id: menu_item
            for menu_item in db.scalars(
                select(MenuItem).where(MenuItem.id.in_(menu_item_ids)).with_for_update()
            )
        }
        if len(menu_items) != len(menu_item_ids):
            raise DomainError("One or more menu items do not exist", status_code=404)
        if any(
            not menu_item.is_available or menu_item.restaurant_id != slot.restaurant_id
            for menu_item in menu_items.values()
        ):
            raise DomainError(
                "All menu items must be available from the slot restaurant",
                status_code=409,
            )

        order_items = []
        subtotal = Decimal("0.00")
        for menu_item_id, quantity in items:
            menu_item = menu_items[menu_item_id]
            line_total = (menu_item.price * quantity).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            subtotal += line_total
            order_items.append(
                OrderItem(
                    menu_item_id=menu_item.id,
                    menu_item_name=menu_item.name,
                    quantity=quantity,
                    unit_price=menu_item.price,
                    line_total=line_total,
                )
            )

        delivery_fee = restaurant.base_delivery_fee.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        platform_fee = get_settings().platform_fee.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        order = Order(
            slot_id=slot.id,
            user_id=user.id,
            restaurant_id=slot.restaurant_id,
            campus_id=slot.campus_id,
            status=OrderStatus.PENDING_PAYMENT,
            payment_status=PaymentStatus.PENDING,
            items_subtotal=subtotal,
            delivery_fee=delivery_fee,
            platform_fee=platform_fee,
            total_amount=subtotal + delivery_fee + platform_fee,
            items=order_items,
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        return order
    except Exception:
        db.rollback()
        raise
