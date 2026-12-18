# Phase 3 shared implementation contract

This document records the shared data, transaction, API, event, and reward boundaries that the
three feature owners must preserve. The
[Business Rules](BUSINESS_RULES.md) are authoritative for finalized product behavior. This is an
implementation contract and impact record; implementation status is stated in the current facts
below.

## Current implementation facts

| Area | Existing code | Gap against finalized rules |
|---|---|---|
| Slots | `Slot` stores `OPEN`, duration, start, and expiry; creation defaults to 45 minutes and validates 30–60; students can discover, create, join, and leave campus slots; every managed expiry path uses the shared close/finalize transaction and queues slot events; final-window reminders are persisted once per active participant | API/service consumers and scheduler share the same finalization implementation |
| Orders and payment | Batch 3A implements student order create/list/detail APIs; Batch 3B adds owner-scoped simulated payment/refund endpoints and durable attempt history | Batch 3C finalization verifies `CONFIRMED`/`PAID`, a persisted successful payment attempt, and no cancellation or successful refund |
| Order price | Repository migration `d3c7b9a2e615` adds `delivery_fee` and `platform_fee`, preserves existing totals, snapshots item names, and removes the one-order-per-slot index | Runtime pricing uses item subtotal + full per-order restaurant base delivery fee + configured platform fee; development database was at `b7d5f3a2c841` before Batch 3B and is not assumed migrated |
| Payment attempts | Batch 3B persists append-only `PAYMENT`/`REFUND` attempts with `PENDING`/`SUCCEEDED`/`FAILED` outcomes, globally unique UUID keys for new attempts, server-derived amount fingerprints, safe simulation references, and timestamps | Historical keys that collided across old order/type scopes are retained in `legacy_idempotency_key` and replay only in their original scope; no payment WebSocket event is emitted. Only one successful payment and one successful refund per order; failures remain retryable only while the slot is active |
| Batch membership | `DeliveryBatch` has one unique `slot_id`; `Order.batch_id` is nullable, indexed, and backed by a composite slot/campus/restaurant FK; PostgreSQL prevents assignment except during new-batch creation and blocks later removal/reassignment | Restaurant and operations implementations must consume `Order.batch_id`; do not infer members by slot |
| Finalization | `finalize_batch` locks slot → orders → payment attempts, verifies confirmed/paid state plus successful persisted payment and no successful refund, writes exact immutable membership, submits one batch, and queues outbox events atomically; empty eligible sets expire without a batch | Restaurant/operations feature APIs and consumers remain Member 2/3 work |
| WebSockets | Slot expiry, reminders, and `batch.created` use the PostgreSQL outbox with stable event IDs; batch events route to authorized batch, restaurant, and campus rooms after commit | Other lifecycle events remain with their feature owners and are not implemented here |
| Rewards | No coin model, ledger, service, endpoint, or event exists | Reward tiers, values, redemption, credit timing, persistence, and interface are pending |

The development database revision was `b7d5f3a2c841` before Batch 3B work; this implementation does
not assume the Batch 3A or Batch 3B migrations have been applied there. Feature owners must reuse
the existing auth, service, and WebSocket infrastructure and coordinate changes to shared files.

Restaurant discovery is platform-wide. All participating active restaurants are visible to
authenticated students across campuses. Campus association applies to fulfilment workflows, not
restaurant ownership or discovery.

## 1. Slot closure, payment, and cancellation

### Finalized behavior

- The slot is active while its existing `OPEN` status is valid and `expires_at` has not been reached.
- Any student may create a slot for a restaurant at their campus; students at that campus may join.
  There is no participant cap.
- Each individual order can enter simulated payment immediately after order placement. The amount is
  for that order and includes applicable item, delivery, and platform fees.
- Participation and cancellation are allowed only while the slot is active. An order must be
  cancelled before its participant can leave; paid cancellation requires a full simulated refund.
  No cancellation is allowed after closure.
- The slot closes at its scheduled expiry. A reminder is sent in-app during the final 5–10 minutes.
  The current scheduler uses a configurable 15-second polling interval and a final 10-minute
  window; reminder persistence and its private WebSocket event use the same PostgreSQL transaction.

### Required transaction boundary

The shared close/finalize operation must be the only path that changes an expired open slot into a
closed state. The scheduler, slot list/detail reads, join/order/payment/cancellation paths that
discover expiry must all invoke this operation rather than marking a slot expired independently.
It must lock the slot, then eligible orders, then payment attempts; verify the final persisted
payment/refund history; persist one batch and its exact membership; and insert its outbox event in
the same transaction. A failure must leave no partial batch, membership, slot transition, or event.
Repeated or concurrent calls return the existing batch or the already-closed empty result. Test the
payment/finalization races and concurrent scheduler calls using PostgreSQL.

The internal service boundary is `finalize_batch(db, *, slot_id, now=None) -> DeliveryBatch |
None`; callers do not pass an amount or member list. The lower-level
`finalize_locked_slot(db, slot, *, now) -> DeliveryBatch | None` requires the caller to hold the
slot lock and transaction and does not commit independently. `None` means the slot closed with no
eligible orders.

Batch 3B preserves each order's payment-attempt and refund history, records failed attempts, allows
retries only while the slot is active, and makes successful payment idempotent. Payment and
cancellation lock in slot → order → attempt order, matching the existing finalizer's slot → order
lock order. The simulator is injectable for tests and has a development-only server setting to
demonstrate failure; no client-supplied payment outcome or external provider is used. The finalized
eligibility rule is not pending: only successfully paid, eligible, non-cancelled orders at slot
closure may be included; pending, failed, unpaid, refunded, and cancelled orders are excluded.

Every new payment/refund attempt uses a globally unique `Idempotency-Key`. Its persisted SHA-256
fingerprint binds authenticated user, order, attempt type, and the server-derived amount formatted
to two decimal places. An exact replay returns the original attempt; key reuse with a changed
fingerprint returns `409 Conflict`. Extra client payment fields are rejected (`422`), not ignored.
PostgreSQL uniqueness handles cross-order key races, while slot → order row locks serialize same
order payment/refund and slot closure. The old schema allowed duplicate keys across order/type
scopes; `f5a1d9e7c432` preserves those attempts and keys in `legacy_idempotency_key`, and the service
recognizes a replay only in the original order/type scope after verifying the fingerprint. Existing
attempts are never updated or deleted by services; the PostgreSQL trigger also blocks direct SQL
mutation. The idempotency migration downgrade restores the old key representation without deleting
attempts. The `e4b8c6d1a930` downgrade aborts before schema changes if history exists;
downgrade/re-upgrade checks belong only in disposable PostgreSQL.

## 2. Individual amount and payment contract

- Keep each order and its payment result attributable to its student/order.
- Never allocate or split a delivery charge across orders.
- The order amount is `items_subtotal + delivery_fee + platform_fee`.
- `delivery_fee` is the restaurant's configured `base_delivery_fee`, charged in full per order.
- `platform_fee` is server-configured and defaults to `Decimal("0.00")`.
- Use `Decimal` and PostgreSQL `Numeric(10, 2)` for every persisted monetary component.
- Do not divide, pool, or discount the delivery fee. The client never calculates authoritative prices.
- `DeliveryBatch.total_delivery_charge` is not authoritative and is not populated for new batches.
  Keep the legacy column nullable to preserve any pre-existing value; derive any future reporting
  aggregate from batch members' individual order fees.
- `PaymentStatus` remains `PENDING`, `PAID`, or `REFUNDED`; it has no `FAILED` value. Do not
  overload an order-level state to represent failure. Attempt status records `FAILED` and preserves
  retry/refund history.

See the implemented payment routes and remaining proposals in [API ownership](API_OWNERSHIP.md) and
[API contract](../../contracts/api/API_CONTRACT.md). Implemented routes are represented in
generated OpenAPI.

## 3. Permanent order-to-batch membership

The finalized batch must store the exact set of eligible individual order IDs in PostgreSQL.
Membership is immutable after finalization; one order cannot belong to multiple batches. Restaurant
and operations reads, item aggregation, delivery, pickup, and reward eligibility must use this
relationship, never `orders.slot_id == batch.slot_id` as a substitute.

The current schema includes nullable, indexed `orders.batch_id`, a composite foreign key matching
batch, slot, campus, and restaurant, and PostgreSQL protection against assigning, removing, or changing
membership after finalization. The order's `batch_id` may be assigned only while its new batch is in
the transaction's `CREATED` state, before that batch becomes `SUBMITTED`. Do not reconstruct
historical membership by assigning every order sharing a slot to an old batch. Order items include
an optional, bounded `special_instructions` snapshot for restaurant detail.

**Ownership:** Member 1 owns selecting and persisting membership in the finalization workflow.
Shared backend/data ownership coordinates the model, migration, constraints, and backfill/release
sequence. Members 2 and 3 consume the relation and must not independently redefine it.

## 4. Batch states and restaurant/operations handoff

Use the agreed lifecycle meanings:

`CREATED` → `SUBMITTED` → `ACCEPTED` → `PREPARING` → `READY` → `ASSIGNED` → `DISPATCHED` →
`ARRIVED` → `COMPLETED`.

- Member 1 creates the batch from paid eligible orders at slot closure, persists its permanent
  membership, and makes it available as `SUBMITTED`.
- Persist the agreed lifecycle `CREATED` → `SUBMITTED`; both states must be reached within the
  finalization transaction so the restaurant sees only committed `SUBMITTED` batches.
- Member 2's restaurant query is scoped to the authenticated restaurant and returns the batch's
  persisted members only. Detail is `DeliveryBatch -> Order(batch_id) -> OrderItem`, retaining
  student order boundaries, item/price snapshots, quantities, and special instructions.
  Restaurant acknowledgement is not discretionary approval. No whole-batch reject endpoint/action
  is allowed.
- `READY` means all food is packed and ready for delivery-partner collection **at the restaurant**.
  Member 3 may assign only after that state. `READY` is not campus arrival.
- Member 3 owns simulated assignment, dispatch, arrival, pickup verification, and completion.
- A slot with zero eligible paid orders is closed/expired without creating a batch.

The approved future unavailable-item rule is item-level only: require a reason, refund only the
rejected item's amount and attributable charges, preserve other order items and all original payment
history, and never reject the batch for one unavailable item. This is not implemented in Batch 3C.

The existing `BatchStatus.CANCELLED` enum value is not part of this finalized normal lifecycle.
Do not use it as an invented rejection/refund path. Any decision to remove or use that persisted
value is coordinated schema work.

## 5. `batch.created` event

| Contract element | Agreed boundary |
|---|---|
| Publisher | Member 1, through the shared close/finalize service |
| Trigger | Only after a successful database commit containing the finalized batch, permanent eligible membership, and restaurant-visible `SUBMITTED` state |
| Envelope | Existing Phase 2 `EventEnvelope`: `event_id`, `event_type`, `occurred_at`, `entity_id`, `payload`; `entity_id` is the batch ID |
| Payload | `slot_id`, `campus_id`, `restaurant_id`, `eligible_order_count` |
| Consumer | Member 2 consumes it to refresh the incoming queue; Members 1 and 3 may consume/refetch only as required by their views |
| Privacy | No student identifiers/contact details, order/payment details, credentials, or fee breakdowns |
| Rooms | Publish to the batch room and only the authorized restaurant/campus rooms needed by consumers; subscribe using the existing ticket and server-side authorization |
| Retry/reconnect | The event is persisted in the existing transactional outbox with the batch, membership, and `SUBMITTED` state. The dispatcher claims it after commit and routes to authorized batch, restaurant, and campus rooms. Retries reuse `event_id`; socket delivery remains at-least-once and process-local, so clients refetch authoritative API state and deduplicate observed IDs. |

The event type/envelope and authorized subscription scopes are implemented in Phase 2; Batch 3C
adds its outbox persistence and routing. A committed state change must never emit an event before
commit or after a rolled-back transaction. See [WebSocket ownership](WEBSOCKET_EVENT_OWNERSHIP.md) and the
[WebSocket contract](../../contracts/websocket/WS_CONTRACT.md).

## 6. CampusBite Coins integration boundary

Reward eligibility is based on the number of successfully paid eligible orders in the finalized
batch. Every eligible order receives the same approved coin reward; the reward is not divided from a
pool. Member 1 owns calculating eligibility and integrating the future reward capability.

No values, tiers, redemption behavior, or credit timing are approved. No reward endpoint, event,
model, or service exists. Before crediting is implemented, the team must agree:

- The tier/value configuration and redemption contract.
- When a reward becomes creditable and what happens if finalization succeeds but reward credit fails.
- The persistence/ledger and duplicate-credit protection.
- A versioned future integration interface that accepts the committed batch ID and its finalized
  eligible order/user membership, and returns or records the same approved reward for each eligible
  order without changing batch membership or payment state.

The interface description above is a boundary recommendation, not an implemented API or approved
coin value. Until those decisions are approved, do not create arbitrary tiers or issue coins.

## 7. Feature branch authorization and shared-file rules

The integration branch is `main`; the student finalization implementation is on
`feature/student-batch-finalization`. This does not authorize unilateral shared model, migration,
router, common frontend, OpenAPI, generated-type, or event-contract changes.

Each member owns their route group and feature modules, reuses the Phase 2 API/auth/WebSocket
components, and writes tests for ownership, transitions, errors, and event publication. Coordinate
one author/review sequence for every shared database/API/event change; keep all affected members in
the review. Do not overwrite another feature's files or discard existing work.

See the [three member guides](MEMBER_1_STUDENT_GUIDE.md),
[integration guide](INTEGRATION_AND_TESTING.md), and
[contribution rules](../../CONTRIBUTING.md) for branch and file boundaries.
