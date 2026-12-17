from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.campus import Campus
from app.models.enums import Role
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.schemas.websocket import SubscriptionAction, SubscriptionMessage, SubscriptionScope
from app.websocket.manager import RoomKey, manager
from app.websocket.tickets import ticket_store

router = APIRouter()


def _role_room(user: User) -> RoomKey | None:
    if user.role == Role.STUDENT and user.campus_id is not None:
        return ("role", f"STUDENT:campus:{user.campus_id}")
    if user.role == Role.RESTAURANT and user.restaurant_id is not None:
        return ("role", f"RESTAURANT:restaurant:{user.restaurant_id}")
    if user.role == Role.OPERATIONS:
        return ("role", "OPERATIONS")
    return None


def _subscription_room(
    subscription: SubscriptionMessage,
    user: User,
    db: Session,
) -> RoomKey | None:
    if subscription.scope == SubscriptionScope.ROLE:
        return _role_room(user)

    entity_id = subscription.entity_id
    if entity_id is None:
        return None

    if subscription.scope == SubscriptionScope.CAMPUS:
        campus = db.get(Campus, entity_id)
        if campus is None or not campus.is_active:
            return None
        if user.role == Role.OPERATIONS or (
            user.role == Role.STUDENT and user.campus_id == campus.id
        ):
            return ("campus", str(campus.id))
        if user.role == Role.RESTAURANT and user.restaurant_id is not None:
            restaurant = db.get(Restaurant, user.restaurant_id)
            if restaurant is not None and restaurant.campus_id == campus.id:
                return ("campus", str(campus.id))
        return None

    if subscription.scope == SubscriptionScope.RESTAURANT:
        restaurant = db.get(Restaurant, entity_id)
        if restaurant is None or not restaurant.is_active:
            return None
        if user.role == Role.OPERATIONS or (
            user.role == Role.STUDENT and user.campus_id == restaurant.campus_id
        ) or (user.role == Role.RESTAURANT and user.restaurant_id == restaurant.id):
            return ("restaurant", str(restaurant.id))
        return None

    if subscription.scope == SubscriptionScope.SLOT:
        slot = db.get(Slot, entity_id)
        if slot is None:
            return None
        if user.role == Role.OPERATIONS or (
            user.role == Role.STUDENT and user.campus_id == slot.campus_id
        ) or (user.role == Role.RESTAURANT and user.restaurant_id == slot.restaurant_id):
            return ("slot", str(slot.id))
        return None

    if subscription.scope == SubscriptionScope.BATCH:
        batch = db.get(DeliveryBatch, entity_id)
        if batch is None:
            return None
        if user.role == Role.OPERATIONS or (
            user.role == Role.STUDENT and user.campus_id == batch.campus_id
        ) or (
            user.role == Role.RESTAURANT
            and user.restaurant_id == batch.restaurant_id
        ):
            return ("batch", str(batch.id))
        return None

    if subscription.scope == SubscriptionScope.ORDER:
        order = db.get(Order, entity_id)
        if order is None:
            return None
        if user.role == Role.OPERATIONS or (
            user.role == Role.STUDENT and user.id == order.user_id
        ) or (
            user.role == Role.RESTAURANT
            and user.restaurant_id == order.restaurant_id
        ):
            return ("order", str(order.id))
    return None


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    ticket: str = Query(min_length=20, max_length=128),
    db: Session = Depends(get_db),
) -> None:
    user_id = ticket_store.consume(ticket)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        await websocket.close(code=4401, reason="Invalid or expired WebSocket ticket")
        return
    if _role_room(user) is None:
        await websocket.close(code=4403, reason="User role is not configured for subscriptions")
        return

    await manager.connect(websocket)
    manager.subscribe(("user", str(user.id)), websocket)
    try:
        await websocket.send_json({"type": "connected"})
        while True:
            raw_message = await websocket.receive_text()
            try:
                message = SubscriptionMessage.model_validate_json(raw_message)
            except (ValidationError, ValueError):
                await websocket.send_json(
                    {"type": "error", "detail": "Invalid subscription message"}
                )
                continue

            if message.action == SubscriptionAction.UNSUBSCRIBE:
                room = (
                    _role_room(user)
                    if message.scope == SubscriptionScope.ROLE
                    else (message.scope.value, str(message.entity_id))
                )
                if room is not None:
                    manager.unsubscribe(room, websocket)
                await websocket.send_json(
                    {
                        "type": "unsubscribed",
                        "scope": message.scope.value,
                        "entity_id": message.entity_id,
                    }
                )
                continue

            room = _subscription_room(message, user, db)
            if room is None:
                await websocket.send_json(
                    {
                        "type": "subscription_rejected",
                        "scope": message.scope.value,
                        "entity_id": message.entity_id,
                    }
                )
                continue
            manager.subscribe(room, websocket)
            await websocket.send_json(
                {
                    "type": "subscribed",
                    "scope": message.scope.value,
                    "entity_id": message.entity_id,
                }
            )
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
