# Phase 3 WebSocket event ownership

The event envelope, event constants, ticket authentication, room manager, and subscription
authorization are implemented in Phase 2. **No feature workflow currently publishes these domain
events.** The ownership and trigger descriptions below are proposed Phase 3 assignments.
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
   `payload`. Use one of the existing 16 `EventType` values.
3. Route to the narrowest authorized rooms. Current scopes are `role`, `campus`, `restaurant`,
   `slot`, `batch`, and `order`; authorization is checked when a client subscribes.
4. A valid subscription does not decide which events to send. The publisher must choose correct
   recipient rooms and omit fields the recipients do not need.
5. Do not include passwords, JWTs, OTP/QR credentials, or simulated payment secrets in event
   payloads. Do not include student contact details in participant-count events.
6. The manager is in-memory and best-effort for one backend instance. A failed socket is removed;
   events are not persisted or replayed. Clients refetch API state after reconnect.
7. Clients should ignore duplicate `event_id` values, tolerate unknown payload fields, and refetch
   authoritative state after reconnect. The current frontend hook validates the envelope but does
   not keep a durable deduplication store; exactly-once delivery is not provided.

## Event ownership table

| Event | Publisher and proposed trigger | Intended consumers / room scope | UI update and authorization |
|---|---|---|---|
| `slot.created` | Member 1 after a student-created slot commits | Members 1 and 2; campus and assigned restaurant/slot rooms as appropriate | Add/refetch slot; server subscription rules enforce campus/restaurant ownership |
| `slot.updated` | Member 1 after an agreed slot field/status change commits | Members 1 and 2; campus, restaurant, and slot rooms | Refresh slot summary; do not expose unrelated-campus slots |
| `slot.participant_joined` | Member 1 after an active participant row commits | Members 1 and 2; slot/campus/restaurant scopes | Refresh participant count; never publish student contact details |
| `slot.participant_left` | Member 1 after `left_at` commits | Members 1 and 2; slot/campus/restaurant scopes | Refresh participant count; do not infer unsupported cancellation/refund effects |
| `slot.locked` | Member 1 after the slot-close transaction commits | Members 1 and 2; slot, campus, and restaurant scopes | Stop accepting members; only the correct campus/restaurant may subscribe |
| `slot.expired` | Member 1/shared expiry mechanism after an `EXPIRED` status commits | Members 1 and 2; slot/campus/restaurant scopes | Mark slot expired and refetch; no expiry worker exists yet |
| `batch.created` | Member 1 through the shared slot-close/finalization service, after paid eligible orders and permanent membership are committed and the batch is available as `SUBMITTED` | Member 2 consumes for its restaurant queue; Members 1/3 may consume only as needed; batch plus authorized campus/restaurant scopes | `payload`: `slot_id`, `campus_id`, `restaurant_id`, `eligible_order_count`; envelope `entity_id` is the batch ID. Refetch authoritative state; never include private order/payment details |
| `batch.updated` | The member changing the batch (Member 1 for finalization/submission, Member 2 for restaurant states, Member 3 for delivery states) after commit | Members 1, 2, and 3 as allowed by batch/campus/restaurant rooms | Refresh batch/order state; payload carries only agreed changed fields |
| `restaurant.batch_accepted` | Member 2 after the assigned restaurant acknowledges a submitted batch and commits | Members 1 and 3; authorized batch/campus rooms | Show acknowledgement; this is not discretionary approval and no rejection event/action exists |
| `restaurant.preparation_updated` | Member 2 after agreed preparation status commits | Members 1 and 3; authorized batch/campus rooms | Refresh preparation state; use only existing agreed status values |
| `batch.ready` | Member 2 after ready transition commits | Members 1 and 3; authorized batch/campus/restaurant rooms | Food is packed and ready for delivery-partner collection at the restaurant; Member 3 may assign. This is not campus arrival |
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
- A student can subscribe to their own order; a restaurant can subscribe to orders of its restaurant;
  operations can subscribe to existing orders. Therefore, a pickup notification may be visible to
  authorized order readers, but it must never contain the credential itself.
- `slot.*` events should use a slot/campus/restaurant scope. `batch.*` events should use batch and
  only the campus/restaurant rooms required by consumers.
- Member 1 owns `batch.created`; Member 2 consumes it to refresh the submitted queue. Emit only
  after membership persistence and commit, and only when the submitted batch is retrievable.
- There is no `slot.reminder` event in the existing event set. The reminder required in the final
  5–10 minutes needs a separately agreed delivery channel; do not claim a WebSocket reminder event
  exists or add an event constant without shared contract review.
- The frontend uses event notifications to trigger refetch. It must not treat a socket message as
  proof that an API mutation succeeded.
- Do not publish from inside a transaction before commit. If an event must be guaranteed after a
  process crash, that would need a transactional outbox design and a separate architecture decision;
  Phase 2 does not provide one.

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
- How slot closure/reminder scheduling is implemented; the business timing/cutoff is finalized but
  exact reminder timing/channel remain pending.
- How to make UI mutations safe if a client retries after a timeout; there is no request idempotency
  storage today. The unique batch-per-slot constraint protects duplicate finalization, but does not
  provide general API idempotency.
- How to guarantee event delivery across a backend process crash; no message broker/outbox is part
  of Phase 2.
