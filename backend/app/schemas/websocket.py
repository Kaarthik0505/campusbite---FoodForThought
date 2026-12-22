from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EventType(StrEnum):
    SLOT_CREATED = "slot.created"
    SLOT_UPDATED = "slot.updated"
    SLOT_PARTICIPANT_JOINED = "slot.participant_joined"
    SLOT_PARTICIPANT_LEFT = "slot.participant_left"
    SLOT_REMINDER = "slot.reminder"
    SLOT_LOCKED = "slot.locked"
    SLOT_EXPIRED = "slot.expired"
    BATCH_CREATED = "batch.created"
    BATCH_UPDATED = "batch.updated"
    RESTAURANT_BATCH_ACCEPTED = "restaurant.batch_accepted"
    RESTAURANT_PREPARATION_UPDATED = "restaurant.preparation_updated"
    BATCH_READY = "batch.ready"
    DELIVERY_ASSIGNED = "delivery.assigned"
    DELIVERY_DISPATCHED = "delivery.dispatched"
    DELIVERY_ARRIVED = "delivery.arrived"
    PICKUP_AVAILABLE = "pickup.available"
    PICKUP_COMPLETED = "pickup.completed"
    ORDER_ITEM_REJECTED = "order.item_rejected"
    FLEET_ALLOCATED = "fleet.allocated"
    FLEET_PROGRESS = "fleet.progress"


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID = Field(default_factory=uuid4)
    event_type: EventType
    occurred_at: datetime
    entity_id: str
    payload: dict[str, object]


class SubscriptionAction(StrEnum):
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"


class SubscriptionScope(StrEnum):
    ROLE = "role"
    CAMPUS = "campus"
    RESTAURANT = "restaurant"
    SLOT = "slot"
    BATCH = "batch"
    ORDER = "order"


class SubscriptionMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: SubscriptionAction
    scope: SubscriptionScope
    entity_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_entity_id(self) -> "SubscriptionMessage":
        if self.scope == SubscriptionScope.ROLE and self.entity_id is not None:
            raise ValueError("Role subscriptions must not specify an entity_id")
        if self.scope != SubscriptionScope.ROLE and self.entity_id is None:
            raise ValueError("Entity subscriptions require an entity_id")
        return self
