# CampusBite WebSocket contract

Transport path: `ws://localhost:8000/api/v1/ws` in local development. Use `wss://` behind TLS in
deployed environments. This shared infrastructure is implemented. Slot creation/join/leave, expiry, and reminder events
are connected; other payload shapes below remain event-specific contract guidance, not proof that
a REST workflow exists.
For business ownership and state meanings, the
[Phase 3 Business Rules](../../docs/phase-3/BUSINESS_RULES.md) and
[shared implementation contract](../../docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md) are authoritative.

## Authentication and lifecycle

1. Authenticate with the existing REST login and keep its JWT out of the WebSocket URL.
2. Request `POST /api/v1/auth/ws-ticket` with the JWT bearer header.
3. Connect to `/api/v1/ws?ticket=<opaque-ticket>`.
4. Tickets are single-use, expire after 30 seconds, and are held in process memory.
5. On success, server sends `{ "type": "connected" }`. Invalid/expired tickets close with `4401`;
   a valid account lacking required role association closes with `4403`.

The ticket store and connection manager are in-memory and support the current single-backend
instance only. Do not deploy multiple workers/replicas expecting shared ticket consumption or
cross-process broadcasts. Phase 2 intentionally adds no Redis, Kafka, or other broker.
After authentication, the server attaches the socket to an internal private user room. This room
is not an accepted client subscription scope; a client cannot name or subscribe to another user's
private room. Slot reminders use this route.

## Subscription messages

Subscribe after connection:

```json
{ "action": "subscribe", "scope": "campus", "entity_id": 12 }
```

Scopes are `role`, `campus`, `restaurant`, `slot`, `batch`, and `order`. Role scope has no
`entity_id`; all other scopes require a positive integer. Use `unsubscribe` with the same scope and
entity to leave a room. Server acknowledgements are `subscribed`, `unsubscribed`,
`subscription_rejected`, or `{ "type": "error", "detail": "Invalid subscription message" }`.
Malformed input does not crash the socket. Unsupported or unauthorized subscriptions are rejected
without joining the room.

### Authorization

- `STUDENT`: role room is partitioned by the student's campus; campus must be their campus;
  restaurant may only be in that campus; slot and batch must be for that campus; order must belong
  to the student.
- `RESTAURANT`: role room is partitioned by the user's assigned restaurant; campus must be that
  restaurant's campus; restaurant, slot, and batch must belong to that restaurant. Orders must
  belong to the assigned restaurant.
- `OPERATIONS`: may subscribe to existing campus, restaurant, slot, batch, and order entities;
  role room is operations-only.

Every entity subscription is looked up against PostgreSQL. Publishers must route events to scoped
rooms, not broadcast private order/payment payloads to broad role or campus rooms. Events should
contain only the fields needed by authorized consumers; never place passwords, JWTs, OTP/QR
credentials, or simulated payment secrets in general events.
Slot events use the owning campus and slot rooms only. Do not route them through restaurant rooms:
restaurants are platform-wide, but each slot remains campus-scoped.

## Envelope

Every domain event uses this Pydantic envelope:

```json
{
  "event_id": "uuid",
  "event_type": "slot.created",
  "occurred_at": "2026-01-01T12:00:00Z",
  "entity_id": "123",
  "payload": {}
}
```

`event_id` is stable for retries of one persisted event; `event_type` is one of the values below;
`occurred_at` is UTC ISO-8601; `entity_id` is the canonical string identifier; `payload` is an
event-specific JSON object. Receivers should tolerate unknown payload fields and ignore duplicate
`event_id` values. Broadcast is best-effort: a send failure removes that socket without interrupting
other recipients. Slot reminder and expiry events use a PostgreSQL outbox written in the same
transaction as their state change. Delivery is at-least-once: a failed dispatch remains retryable,
and a crash after send but before acknowledgement may cause the same `event_id` to be sent again.
Other domain events retain their documented post-commit, process-local behavior. Consumers refetch
authoritative API state after reconnect; event-ID deduplication does not provide HTTP mutation
idempotency or exactly-once network delivery.

## Event catalogue and ownership

Member labels identify the planned producer and consumers. Producing workflows and REST endpoints
remain Phase 3 work. Member 1 = student application; Member 2 = restaurant dashboard; Member 3 =
operations dashboard.

| Event type | Entity | Expected payload (non-secret, minimum guidance) | Producer | Consumers |
|---|---|---|---|---|
| `slot.created` | slot | `campus_id`, `restaurant_id`, `starts_at`, `expires_at`, `duration_minutes` | Member 1 | Members 1, 2 |
| `slot.updated` | slot | changed slot fields and current `status` | Member 1 | Members 1, 2 |
| `slot.participant_joined` | slot | `participant_count`; no student contact details | Member 1 | Members 1, 2 |
| `slot.participant_left` | slot | `participant_count`; no student contact details | Member 1 | Members 1, 2 |
| `slot.locked` | slot | lock timestamp | Member 1 after the slot-close transaction commits | Members 1, 2 |
| `slot.expired` | slot | expiry timestamp and final slot status | Member 1/shared slot service | Members 1, 2 |
| `slot.reminder` | slot | `expires_at`, `reminder_window_minutes`; no participant identity or contact data | Member 1 scheduler | Intended active participant only, through private user room |
| `batch.created` | batch | `slot_id`, `campus_id`, `restaurant_id`, `eligible_order_count` | Member 1 through the shared slot-close/finalization service, after paid eligible membership and `SUBMITTED` state commit | Member 2; Members 1/3 only as needed |
| `batch.updated` | batch | `status`, changed timestamp | Member 1, 2, or 3 after its owned state transition commits | Members 1, 2, 3 |
| `restaurant.batch_accepted` | batch | `restaurant_id`, acknowledged status, timestamp | Member 2 after acknowledging a submitted batch | Members 1, 3 |
| `restaurant.preparation_updated` | batch | preparation status, timestamp | Member 2 | Members 1, 3 |
| `batch.ready` | batch | `restaurant_id`, ready timestamp | Member 2 after marking packed food ready for delivery-partner collection at the restaurant | Members 1, 3 |
| `delivery.assigned` | batch | assignment status and assigned timestamp; partner contact data omitted | Member 3 | Members 1, 2, 3 |
| `delivery.dispatched` | batch | dispatched timestamp and status | Member 3 | Members 1, 2, 3 |
| `delivery.arrived` | batch | arrival timestamp and pickup point id/name | Member 3 | Members 1, 2 |
| `pickup.available` | order | order id and availability timestamp; credential fetched via authorized REST route | Member 3/shared pickup workflow | Member 1 |
| `pickup.completed` | order | order id, collected timestamp, current order status | Member 3 | Members 1, 2, 3 |
| `fleet.allocated` | batch | batch id, vehicle type, used/remaining capacity, route milestone | Member 3 after allocation transaction commits | Member 2 and authorized batch/campus operations consumers; student receives only route milestone/progress via existing order/batch refetch |
| `fleet.progress` | batch | batch id, route milestone, route progress, tracking status | Member 3 after progress commit | Members 1, 2, 3 through authorized rooms; no coordinates, credentials, partner contact or student contents |
| `order.item_rejected` | order | `order_id`, `batch_id`, `restaurant_id`, `campus_id`, `rejected_item_ids`, `order_status`, `payment_status`, `refund_kind`, `refund_status` | Member 2 after the rejection/refund transaction commits | Member 1 student order view; no broad batch, restaurant, campus, or operations broadcast |

The payload table is a versioned contract proposal. For remaining event publishers, owners must
settle nullable fields, exact status enums, whether private events use order rooms only, and the
delivery ordering/idempotency policy. Room subscriptions are authorization scopes; the event
producer must also select the correct recipient rooms for each emitted record.

Item-level rejection and partial-refund notifications use the order-scoped
`order.item_rejected` event. The refund service emits no event and Member 2 publishes only after
the rejection/refund transaction commits. Broadcast only to `("order", order_id)`; the private
order room and the existing owner authorization ensure the event is not exposed to broad batch,
restaurant, campus, or operations subscribers. Payload fields are status/refund metadata only;
do not add payment identifiers, fingerprints, attempt secrets, item reason text, or credentials.

The in-app reminder is emitted as `slot.reminder` during the final 10-minute window. A unique
`slot_reminders` row and its outbox event commit together, one per slot participant. The event is
sent only to the intended active participant's private user room and contains no participant
identity or credential. Expiry status and `slot.expired` outbox event also commit together. The
outbox uses database row locks and expiring claims across scheduler workers; network I/O occurs
after the claim transaction closes. Member 2 must consume `batch.created` to refresh its submitted
queue. Member 3 consumes relevant downstream restaurant/delivery events.

## Reconnection

Frontend clients request a fresh ticket for every connection attempt. The shared hook uses
exponential backoff capped at 30 seconds, replays its active subscriptions, and deduplicates
recently observed event IDs within the current authenticated session. Applications refetch
authoritative resource state after reconnect; WebSocket delivery is not a general durable event log.
Student order tracking subscribes to the student's campus and own order rooms, then to the
permanently assigned batch room once `OrderRead.batch_id` is available. The campus-scoped
`batch.created` notification triggers an owner-scoped order refetch to discover membership; the
client then uses batch lifecycle events only to invalidate that order query. The student list also
subscribes to each of the student's own order and assigned batch rooms. These subscriptions do not
authorize access to other students' order data, and student order responses/events never include
pickup credentials or delivery partner contact details.
