# Phase 3 WebSocket event ownership

The event envelope, event constants, ticket authentication, room manager, and subscription
authorization are implemented in Phase 2. Slot creation/join/leave, expiry, reminders, and Batch 3C
`batch.created` use the existing transactional outbox. Other ownership and trigger descriptions
remain proposed Phase 3 assignments.
The [Business Rules](BUSINESS_RULES.md) are authoritative for business ownership and lifecycle.
The [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) records the required
`batch.created` contract and distinguishes confirmed behavior from pending retry details.

Reuse `backend/app/websocket/manager.py`, `backend/app/schemas/websocket.py`, and
`frontend/services/websocket/client.ts`. Do not create another WebSocket protocol, ticket store, or
manager.

## Required publishing rules

1. Publish only after the database transaction has committed successfully. If commit fails, publish
   nothing.
2. Use the existing `EventEnvelope`: `event_id`, `event_type`, `occurred_at`, `entity_id`, and
   `payload`. Use a defined `EventType` value.
3. Route to the narrowest authorized rooms. Current scopes are `role`, `campus`, `restaurant`,
   `slot`, `batch`, and `order`; authorization is checked when a client subscribes.
4. A valid subscription does not decide which events to send. The publisher must choose correct
   recipient rooms and omit fields the recipients do not need.
5. Do not include passwords, JWTs, OTP/QR credentials, or simulated payment secrets in event
   payloads. Do not include student contact details in participant-count events.
6. The manager is in-memory and best-effort for one backend instance. Slot expiry, reminders, and
   `batch.created` use the PostgreSQL transactional outbox; other events are not persisted or
   replayed. Clients refetch API state after reconnect.
7. Clients should ignore duplicate `event_id` values, tolerate unknown payload fields, and refetch
   authoritative state after reconnect. The frontend hook deduplicates recently observed event IDs
   during the current authenticated session; exactly-once delivery is not provided.

## Event ownership table

| Event | Publisher and proposed trigger | Intended consumers / room scope | UI update and authorization |
|---|---|---|---|
| `slot.created` | Member 1 after a student-created slot commits | Members 1 and 2; the slot and owning campus rooms | Add/refetch slot; server subscription rules enforce campus ownership |
| `slot.updated` | Member 1 after an agreed slot field/status change commits | Members 1 and 2; slot and campus rooms | Refresh slot summary; do not expose unrelated-campus slots |
| `slot.participant_joined` | Member 1 after an active participant row commits | Members 1 and 2; slot and campus scopes | Refresh participant count; never publish student contact details |
| `slot.participant_left` | Member 1 after `left_at` commits | Members 1 and 2; slot and campus scopes | Refresh participant count; do not infer unsupported cancellation/refund effects |
| `slot.locked` | Member 1 after the slot-close transaction commits | Members 1 and 2; slot and campus scopes | Stop accepting members; only the owning campus may subscribe |
| `slot.expired` | Managed expiry scheduler after status and outbox commit | Members 1 and 2; slot and campus scopes | Mark slot expired and refetch; stable outbox event ID supports retry deduplication |
| `slot.reminder` | Managed scheduler during the final 10-minute window, after reminder and outbox commit | Only the intended active participant, through the server-attached private user room | Notify that participant and refetch; the private room is not client-subscribable and the payload omits participant identity/contact data |
| `batch.created` | Member 1 inserts the event into the transactional outbox with paid eligible orders, permanent membership, and `SUBMITTED`; dispatcher sends only after commit | Member 2 consumes for its restaurant queue; Members 1/3 may consume only as needed; authorized batch, restaurant, and campus scopes | `payload`: `slot_id`, `campus_id`, `restaurant_id`, `eligible_order_count`; envelope `entity_id` is the batch ID. Refetch authoritative state; never include private order/payment details |
| `batch.updated` | The member changing the batch (Member 1 for finalization/submission, Member 2 for restaurant states, Member 3 for delivery states) after commit | Members 1, 2, and 3 as allowed by batch/campus/restaurant rooms | Refresh batch/order state; payload carries only agreed changed fields |
| `restaurant.batch_accepted` | Member 2 after the assigned restaurant acknowledges a submitted batch and commits | Members 1 and 3; authorized batch/campus rooms | Show acknowledgement; this is not discretionary approval and no rejection event/action exists |
| `restaurant.preparation_updated` | Member 2 after agreed preparation status commits | Members 1 and 3; authorized batch/campus rooms | Refresh preparation state; use only existing agreed status values |
| `batch.ready` | Member 2 after ready transition commits | Members 1 and 3; authorized batch/campus/restaurant rooms | Food is packed and ready for delivery-partner collection at the restaurant; Member 3 may assign. This is not campus arrival |
| `fleet.allocated` | Member 3 after explicit vehicle-assignment transaction commits | Members 1, 2, and 3; authorized batch/campus/restaurant/operations rooms | Refresh the assigned vehicle, capacity use, and route milestone; omit student contents and partner contact details |
| `fleet.progress` | Member 3 after each simulated route-progress transaction commits | Members 1, 2, and 3; authorized batch/campus/restaurant/operations rooms | Refetch persisted route milestone, progress, and tracking status; the event carries no coordinates and does not imply live GPS |
| `delivery.assigned` | Member 3 after simulated assignment commits | Members 1, 2, and 3; authorized batch/campus/restaurant rooms | Show assignment status/time; omit partner phone/name unless contract says a given role needs it |
| `delivery.dispatched` | Member 3 after dispatch and related status updates commit | Members 1, 2, and 3; authorized batch/campus/restaurant rooms | Start delivery tracking display; use persisted timestamps and states |
| `delivery.arrived` | Member 3 after arrival and relevant order/batch updates commit | Members 1 and 2, plus operations as needed; authorized campus/batch/restaurant rooms | Show central pickup point and arrival; never send pickup credentials |
| `pickup.available` | Member 3/shared pickup workflow after arrival and credential record creation | Member 1 for the specific order; order room notification only | Prompt owner to fetch credential through the owner-only API; event contains no OTP/QR |
| `pickup.completed` | Member 3 after `verify_pickup` commits collection | Members 1, 2, and 3 as authorized by order/batch scope | Refresh this order's collected state; do not expose credential or unrelated order details |

Member labels: Member 1 = student application; Member 2 = restaurant dashboard; Member 3 =
operations dashboard. The source [Phase 2 WebSocket contract](../../contracts/websocket/WS_CONTRACT.md)
defines event payload guidance and current subscription access rules. If this table and the source
contract need a different recipient, update the contract with all affected owners before coding.

## Recipient and data-scope notes

- Student role rooms are partitioned by campus. Restaurant role rooms are partitioned by assigned
  restaurant. Operations currently has global entity subscriptions.
- The private `user` room is attached from the authenticated ticket identity at connection time.
  It is not a `SubscriptionScope`; clients cannot choose a recipient user ID.
- A student can subscribe to their own order; a restaurant can subscribe to orders of its restaurant;
  operations can subscribe to existing orders. Therefore, a pickup notification may be visible to
  authorized order readers, but it must never contain the credential itself.
- `slot.*` events use slot/campus scopes only. Do not route them through restaurant rooms:
  participating restaurants are platform-wide while slots remain campus-scoped. `batch.*` events should use batch and
  only the campus/restaurant rooms required by consumers.
- Member 1 owns `batch.created`; Member 2 consumes it to refresh the submitted queue. Emit only
  after membership persistence and commit, and only when the submitted batch is retrievable.
- `batch.created` uses the same durable outbox claim/retry mechanism as slot expiry and reminders.
  Its routing uses the authorized `batch`, `restaurant`, and `campus` rooms, and it is inserted
  atomically with the committed batch membership.
- `slot.reminder` is delivered in-app on the existing WebSocket infrastructure during the final
  10-minute window. A unique reminder row and its outbox event commit together. The outbox retries
  pending events after temporary dispatch failure or process restart; retries retain the same
  `event_id`, and clients deduplicate observed IDs. Network delivery is at-least-once, not exactly
  once.
- Expiration state and its `slot.expired` event are committed atomically. Batch state, permanent
  membership, and `batch.created` are likewise committed atomically. The dispatcher claims
  outbox rows with database locks and performs WebSocket I/O only after its claim transaction ends.
- The frontend uses event notifications to trigger refetch. It must not treat a socket message as
  proof that an API mutation succeeded.
- Student order list/detail views subscribe only to the authenticated student's campus, own order,
  and permanently assigned batch rooms. The list/detail listens for campus-scoped `batch.created`
  only as an invalidation, refetches its owner-scoped order data to discover `batch_id`, and then
  subscribes to that batch for restaurant and delivery lifecycle invalidations. On reconnect, it
  refetches authoritative order, slot, and payment state; no pickup credential or partner contact
  is returned through `OrderRead`.
- Do not publish from inside a transaction before commit. Slot expiry, reminders, and `batch.created`
  use the transactional outbox; other events remain process-local and are not guaranteed across a
  process crash.
- The current `EventType` registry has no item-rejection/partial-refund event, and payment services
  publish no events. Member 2 owns the student notification integration, but must coordinate an
  order-scoped event type, payload, and authorized recipient room with the shared event owners before
  implementing it. Do not put item rejection/payment details in the existing broad batch, restaurant,
  or campus event payloads.

## Testing event ownership

For each mutation test both the persisted state and event behavior:

- No event is sent when validation or commit fails.
- A successful commit emits the expected event type, entity ID, envelope, and permitted scope.
- An unauthorized subscriber cannot join a cross-campus/cross-restaurant resource room.
- A dead socket is removed without interrupting other recipients.
- Client reconnect requests a fresh ticket, replays subscriptions, then refetches authoritative API
  data.
- Payload tests assert that credentials and other secrets are absent.

## Decisions still needed

- Whether events are also sent to role rooms or only to entity-specific rooms.
- Exact event payload schemas and compatibility/versioning policy.
- The business rule requires a reminder during the final 5–10 minutes. The current implementation
  sends an in-app reminder during the final 10-minute window, with a configurable scheduler
  interval that defaults to 15 seconds.
- How to make UI mutations safe if a client retries after a timeout; there is no request idempotency
  storage today. The unique batch-per-slot constraint protects duplicate finalization, but does not
  provide general API idempotency.
- General event replay across a backend process crash remains unavailable outside the slot expiry,
  reminder, and `batch.created` outbox. WebSocket connections remain process-local; no message
  broker is used.
