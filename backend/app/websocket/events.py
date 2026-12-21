from datetime import UTC, datetime

from app.models.batch import DeliveryBatch
from app.models.order import Order
from app.schemas.websocket import EventEnvelope, EventType
from app.websocket.manager import RoomKey, manager

OPERATIONS_ROLE_ROOM: RoomKey = ("role", "OPERATIONS")


async def publish_batch_event(
    batch: DeliveryBatch,
    event_type: EventType,
    payload: dict[str, object],
) -> None:
    envelope = EventEnvelope(
        event_type=event_type,
        occurred_at=datetime.now(UTC),
        entity_id=str(batch.id),
        payload=payload,
    )
    rooms = [
        ("batch", str(batch.id)),
        ("restaurant", str(batch.restaurant_id)),
        ("campus", str(batch.campus_id)),
    ]
    await manager.broadcast_rooms(rooms, envelope.model_dump(mode="json"))


async def publish_operations_event(
    batch: DeliveryBatch,
    event_type: EventType,
    payload: dict[str, object],
) -> None:
    envelope = EventEnvelope(
        event_type=event_type,
        occurred_at=datetime.now(UTC),
        entity_id=str(batch.id),
        payload=payload,
    )
    rooms = [
        ("batch", str(batch.id)),
        ("restaurant", str(batch.restaurant_id)),
        ("campus", str(batch.campus_id)),
        OPERATIONS_ROLE_ROOM,
    ]
    await manager.broadcast_rooms(rooms, envelope.model_dump(mode="json"))


async def publish_order_event(
    order: Order,
    event_type: EventType,
    payload: dict[str, object],
) -> None:
    envelope = EventEnvelope(
        event_type=event_type,
        occurred_at=datetime.now(UTC),
        entity_id=str(order.id),
        payload=payload,
    )
    rooms = [
        ("order", str(order.id)),
        ("campus", str(order.campus_id)),
        ("restaurant", str(order.restaurant_id)),
        OPERATIONS_ROLE_ROOM,
    ]
    if order.batch_id is not None:
        rooms.append(("batch", str(order.batch_id)))
    await manager.broadcast_rooms(rooms, envelope.model_dump(mode="json"))


async def publish_order_rejected_event(
    order: Order,
    event_type: EventType,
    payload: dict[str, object],
) -> None:
    envelope = EventEnvelope(
        event_type=event_type,
        occurred_at=datetime.now(UTC),
        entity_id=str(order.id),
        payload=payload,
    )
    await manager.broadcast_rooms([("order", str(order.id))], envelope.model_dump(mode="json"))


def batch_event_payload(batch: DeliveryBatch) -> dict[str, object]:
    return {
        "batch_id": batch.id,
        "slot_id": batch.slot_id,
        "restaurant_id": batch.restaurant_id,
        "campus_id": batch.campus_id,
        "status": batch.status.value,
    }


def delivery_event_payload(
    batch: DeliveryBatch,
    assignment: object | None = None,
) -> dict[str, object]:
    payload = batch_event_payload(batch)
    if assignment is not None:
        payload["partner_name"] = getattr(assignment, "partner_name", None)
        payload["assignment_status"] = getattr(
            getattr(assignment, "status", None), "value", None
        )
    return payload
