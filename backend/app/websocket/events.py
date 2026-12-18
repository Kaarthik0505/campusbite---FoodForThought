from datetime import datetime, timezone

from app.models.batch import DeliveryBatch
from app.schemas.websocket import EventEnvelope, EventType
from app.websocket.manager import manager


async def publish_batch_event(
    batch: DeliveryBatch,
    event_type: EventType,
    payload: dict[str, object],
) -> None:
    envelope = EventEnvelope(
        event_type=event_type,
        occurred_at=datetime.now(timezone.utc),
        entity_id=str(batch.id),
        payload=payload,
    )
    rooms = [
        ("batch", str(batch.id)),
        ("restaurant", str(batch.restaurant_id)),
        ("campus", str(batch.campus_id)),
    ]
    await manager.broadcast_rooms(rooms, envelope.model_dump(mode="json"))


def batch_event_payload(batch: DeliveryBatch) -> dict[str, object]:
    return {
        "batch_id": batch.id,
        "slot_id": batch.slot_id,
        "restaurant_id": batch.restaurant_id,
        "campus_id": batch.campus_id,
        "status": batch.status.value,
    }
