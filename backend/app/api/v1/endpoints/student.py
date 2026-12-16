from datetime import datetime, timezone
from typing import Sequence

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_role
from app.core.exceptions import DomainError
from app.db.session import get_db
from app.models.campus import Campus
from app.models.enums import OrderStatus, PaymentStatus, Role, SlotStatus
from app.models.order import Order, OrderItem
from app.models.pickup import PickupRecord
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot, SlotParticipant
from app.models.user import User
from app.schemas.order import OrderCreateRequest
from app.schemas.student import (
    CampusRead,
    MenuItemRead,
    OrderDetailRead,
    OrderItemRead,
    OrderListRead,
    PaymentConfirmResponse,
    PickupCredentialRead,
    RestaurantRead,
    SlotCreateRequest,
    SlotParticipantRead,
)
from app.schemas.slot import SlotRead
from app.services.order_service import create_order
from app.services.slot_service import create_slot as svc_create_slot, join_slot as svc_join_slot
from app.services.student_service import (
    cancel_order as svc_cancel_order,
    confirm_payment as svc_confirm_payment,
    ensure_pickup_record,
    get_pickup_credential,
    leave_slot as svc_leave_slot,
)

router = APIRouter()

student_user = require_role(Role.STUDENT)


def _campus_read(campus: Campus) -> CampusRead:
    return CampusRead(
        id=campus.id,
        created_at=campus.created_at,
        updated_at=campus.updated_at,
        name=campus.name,
        code=campus.code,
        pickup_point_name=campus.pickup_point_name,
        is_active=campus.is_active,
    )


def _restaurant_read(restaurant: Restaurant) -> RestaurantRead:
    return RestaurantRead(
        id=restaurant.id,
        created_at=restaurant.created_at,
        updated_at=restaurant.updated_at,
        campus_id=restaurant.campus_id,
        name=restaurant.name,
        cuisine_type=restaurant.cuisine_type,
        base_delivery_fee=restaurant.base_delivery_fee,
        is_active=restaurant.is_active,
    )


def _menu_item_read(item: MenuItem) -> MenuItemRead:
    return MenuItemRead(
        id=item.id,
        created_at=item.created_at,
        updated_at=item.updated_at,
        restaurant_id=item.restaurant_id,
        name=item.name,
        description=item.description,
        price=item.price,
        is_available=item.is_available,
    )


def _order_item_read(item: OrderItem) -> OrderItemRead:
    return OrderItemRead(
        id=item.id,
        created_at=item.created_at,
        updated_at=item.updated_at,
        menu_item_id=item.menu_item_id,
        name=item.menu_item.name,
        quantity=item.quantity,
        unit_price=item.unit_price,
        line_total=item.line_total,
    )


@router.get("/campuses", response_model=list[CampusRead])
def list_campuses(
    db: Session = Depends(get_db),
) -> list[CampusRead]:
    campuses = list(
        db.scalars(select(Campus).where(Campus.is_active).order_by(Campus.name))
    )
    return [_campus_read(campus) for campus in campuses]


@router.get("/restaurants", response_model=list[RestaurantRead])
def list_restaurants(
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> list[RestaurantRead]:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    restaurants = list(
        db.scalars(
            select(Restaurant)
            .where(
                Restaurant.campus_id == user.campus_id,
                Restaurant.is_active,
            )
            .order_by(Restaurant.name)
        )
    )
    return [_restaurant_read(restaurant) for restaurant in restaurants]


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantRead)
def get_restaurant(
    restaurant_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> RestaurantRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None or not restaurant.is_active:
        raise DomainError("Restaurant not found", status_code=404)
    if restaurant.campus_id != user.campus_id:
        raise DomainError("Restaurant not found", status_code=404)
    return _restaurant_read(restaurant)


@router.get(
    "/restaurants/{restaurant_id}/menu", response_model=list[MenuItemRead]
)
def get_menu(
    restaurant_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> list[MenuItemRead]:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None or not restaurant.is_active:
        raise DomainError("Restaurant not found", status_code=404)
    if restaurant.campus_id != user.campus_id:
        raise DomainError("Restaurant not found", status_code=404)
    items = list(
        db.scalars(
            select(MenuItem)
            .where(MenuItem.restaurant_id == restaurant_id, MenuItem.is_available)
            .order_by(MenuItem.name)
        )
    )
    return [_menu_item_read(item) for item in items]


@router.get("/slots", response_model=list[SlotRead])
def list_slots(
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> list[SlotRead]:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    slots = list(
        db.scalars(
            select(Slot)
            .where(Slot.campus_id == user.campus_id)
            .order_by(Slot.starts_at.desc(), Slot.id.desc())
        )
    )
    return [SlotRead.model_validate(slot) for slot in slots]


@router.post(
    "/slots", response_model=SlotRead, status_code=status.HTTP_201_CREATED
)
def create_student_slot(
    body: SlotCreateRequest,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> SlotRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    slot = svc_create_slot(
        db,
        campus_id=user.campus_id,
        restaurant_id=body.restaurant_id,
        creator_id=user.id,
        starts_at=body.starts_at,
        duration_minutes=body.duration_minutes,
    )
    return SlotRead.model_validate(slot)


@router.get("/slots/{slot_id}", response_model=SlotRead)
def get_slot(
    slot_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> SlotRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    slot = db.get(Slot, slot_id)
    if slot is None:
        raise DomainError("Slot not found", status_code=404)
    if slot.campus_id != user.campus_id:
        raise DomainError("Slot not found", status_code=404)
    return SlotRead.model_validate(slot)


@router.get(
    "/slots/{slot_id}/participants", response_model=list[SlotParticipantRead]
)
def list_slot_participants(
    slot_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> list[SlotParticipantRead]:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    slot = db.get(Slot, slot_id)
    if slot is None:
        raise DomainError("Slot not found", status_code=404)
    if slot.campus_id != user.campus_id:
        raise DomainError("Slot not found", status_code=404)
    participants = list(
        db.scalars(
            select(SlotParticipant)
            .where(
                SlotParticipant.slot_id == slot_id,
                SlotParticipant.left_at.is_(None),
            )
            .order_by(SlotParticipant.joined_at, SlotParticipant.id)
        )
    )
    return [
        SlotParticipantRead(
            id=p.id,
            created_at=p.created_at,
            updated_at=p.updated_at,
            slot_id=p.slot_id,
            user_id=p.user_id,
            joined_at=p.joined_at,
            left_at=p.left_at,
        )
        for p in participants
    ]


@router.post(
    "/slots/{slot_id}/participants",
    response_model=SlotParticipantRead,
    status_code=status.HTTP_201_CREATED,
)
def join_student_slot(
    slot_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> SlotParticipantRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    participant = svc_join_slot(db, slot_id=slot_id, user_id=user.id)
    return SlotParticipantRead(
        id=participant.id,
        created_at=participant.created_at,
        updated_at=participant.updated_at,
        slot_id=participant.slot_id,
        user_id=participant.user_id,
        joined_at=participant.joined_at,
        left_at=participant.left_at,
    )


@router.delete("/slots/{slot_id}/participants/me", status_code=status.HTTP_204_NO_CONTENT)
def leave_student_slot(
    slot_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> None:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    svc_leave_slot(db, slot_id=slot_id, user_id=user.id)


@router.post(
    "/orders", response_model=OrderDetailRead, status_code=status.HTTP_201_CREATED
)
def create_student_order(
    body: OrderCreateRequest,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> OrderDetailRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    items: Sequence[tuple[int, int]] = [
        (item.menu_item_id, item.quantity) for item in body.items
    ]
    order = create_order(db, slot_id=body.slot_id, user_id=user.id, items=items)
    ensure_pickup_record(db, order_id=order.id)
    db.commit()
    db.refresh(order)
    return _order_detail_read(db, order.id)


@router.get("/orders/me", response_model=list[OrderListRead])
def list_my_orders(
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> list[OrderListRead]:
    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc(), Order.id.desc())
        )
    )
    return [
        OrderListRead(
            id=o.id,
            created_at=o.created_at,
            updated_at=o.updated_at,
            slot_id=o.slot_id,
            restaurant_id=o.restaurant_id,
            campus_id=o.campus_id,
            status=o.status,
            payment_status=o.payment_status,
            items_subtotal=o.items_subtotal,
            delivery_share=o.delivery_share,
            total_amount=o.total_amount,
        )
        for o in orders
    ]


@router.get("/orders/{order_id}", response_model=OrderDetailRead)
def get_my_order(
    order_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> OrderDetailRead:
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.user_id != user.id:
        raise DomainError("Order not found", status_code=404)
    return _order_detail_read(db, order_id)


@router.post(
    "/orders/{order_id}/payment/confirm",
    response_model=PaymentConfirmResponse,
)
def confirm_student_payment(
    order_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> PaymentConfirmResponse:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    order = svc_confirm_payment(db, order_id=order_id, user_id=user.id)
    return PaymentConfirmResponse(
        id=order.id,
        created_at=order.created_at,
        updated_at=order.updated_at,
        slot_id=order.slot_id,
        restaurant_id=order.restaurant_id,
        campus_id=order.campus_id,
        status=order.status,
        payment_status=order.payment_status,
        items_subtotal=order.items_subtotal,
        delivery_share=order.delivery_share,
        total_amount=order.total_amount,
    )


@router.post("/orders/{order_id}/cancel", response_model=OrderDetailRead)
def cancel_student_order(
    order_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> OrderDetailRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    order = svc_cancel_order(db, order_id=order_id, user_id=user.id)
    return _order_detail_read(db, order.id)


@router.get("/orders/{order_id}/pickup", response_model=PickupCredentialRead)
def get_order_pickup_credential(
    order_id: int,
    user: User = Depends(student_user),
    db: Session = Depends(get_db),
) -> PickupCredentialRead:
    if user.campus_id is None:
        raise DomainError("Student account is not linked to a campus", status_code=403)
    record = get_pickup_credential(db, order_id=order_id, user_id=user.id)
    if record is None:
        raise DomainError("Pickup credential not found", status_code=404)
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("Order not found", status_code=404)
    if order.status != OrderStatus.ARRIVED:
        raise DomainError("Pickup credential is not available until the order has arrived", status_code=409)
    return PickupCredentialRead(
        order_id=record.order_id,
        otp_code=record.otp_code,
        qr_token=record.qr_token,
    )


def _order_detail_read(db: Session, order_id: int) -> OrderDetailRead:
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("Order not found", status_code=404)
    item_reads = [
        _order_item_read(item) for item in sorted(order.items, key=lambda i: i.id)
    ]
    return OrderDetailRead(
        id=order.id,
        created_at=order.created_at,
        updated_at=order.updated_at,
        slot_id=order.slot_id,
        restaurant_id=order.restaurant_id,
        campus_id=order.campus_id,
        status=order.status,
        payment_status=order.payment_status,
        items_subtotal=order.items_subtotal,
        delivery_share=order.delivery_share,
        total_amount=order.total_amount,
        items=item_reads,
    )
