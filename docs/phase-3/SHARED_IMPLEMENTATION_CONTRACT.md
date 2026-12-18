# Phase 3 shared implementation contract

This document records the shared data, transaction, API, event, and reward boundaries that the
three feature owners must preserve. The
[Business Rules](BUSINESS_RULES.md) are authoritative for finalized product behavior. This is an
implementation contract and impact record, not a claim that the listed Phase 3 features exist.

## Current implementation facts

| Area | Existing code | Gap against finalized rules |
|---|---|---|
| Slots | `Slot` stores `OPEN`, duration, start, and expiry; creation defaults to 45 minutes and validates 30–60; students can discover, create, join, and leave campus slots; a managed scheduler closes expired slots and queues `slot.expired`; final-window reminders are persisted once per active participant and delivered privately through the WebSocket manager | Batch 3A blocks leaving while an uncancelled order exists; payment/refund cancellation arrives in Batch 3B |
| Orders and payment | Batch 3A implements student order create/list/detail APIs; the service persists individual pending orders with immutable item name/price snapshots and server-calculated fee breakdowns | Batch 3B payment endpoint/service and durable attempt/refund history remain unimplemented |
| Order price | The development database remains at the pre-Batch-3A schema with legacy `delivery_share`; migration `d3c7b9a2e615` adds `delivery_fee` and `platform_fee`, preserves existing totals, snapshots item names, and removes the one-order-per-slot index | Runtime pricing uses item subtotal + full per-order restaurant base delivery fee + configured platform fee; the migration must be applied before using the updated model against PostgreSQL |
| Batch membership | `DeliveryBatch` has one unique `slot_id`; `Order` has no batch reference or association | The exact eligible order set cannot be persisted; coordinated migration required |
| Finalization | The existing `finalize_batch` locks the slot, selects confirmed/paid orders, accepts a caller-supplied delivery charge, creates `CREATED`, and commits; it does not allocate shared fees or persist membership | Batch 3C replaces this incomplete workflow with slot-close selection, nullable `orders.batch_id`, `CREATED` → `SUBMITTED`, and post-commit `batch.created`; zero eligible orders create no batch |
| WebSockets | Phase 2 envelope, ticketing, authorization, manager, and event constants exist; slot expiry and reminder events use a PostgreSQL outbox with stable event IDs and retryable delivery | The socket manager remains process-local; general domain events have no durable replay or cross-process broadcast |
| Rewards | No coin model, ledger, service, endpoint, or event exists | Reward tiers, values, redemption, credit timing, persistence, and interface are pending |

These are source-code observations, not proposed behavior. The order schema migration is pending
against the shared development database. Feature owners must reuse the existing auth, service, and
WebSocket infrastructure and coordinate changes to shared files.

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

The shared close/finalize operation must serialize with payment completion and active-slot
cancellation. It must lock the slot, establish closure, read the final eligible payment/order set,
persist one batch and its exact membership, and prevent a second finalization. A failure must leave
no partial batch or published event. Implement the transaction with the existing PostgreSQL/SQLAlchemy
patterns and test the races using PostgreSQL.

Batch 3B must preserve each order's payment-attempt and refund history, record failed attempts, allow
retries only while the slot is active, and make successful payment idempotent. Exact simulator
outcome behavior and retry mechanics remain implementation details; they must not introduce a real
provider. The finalized eligibility rule is not pending: only successfully paid, eligible,
non-cancelled orders at slot closure may be included; pending, failed, unpaid, and cancelled orders
are excluded.

## 2. Individual amount and payment contract

- Keep each order and its payment result attributable to its student/order.
- Never allocate or split a delivery charge across orders.
- The order amount is `items_subtotal + delivery_fee + platform_fee`.
- `delivery_fee` is the restaurant's configured `base_delivery_fee`, charged in full per order.
- `platform_fee` is server-configured and defaults to `Decimal("0.00")`.
- Use `Decimal` and PostgreSQL `Numeric(10, 2)` for every persisted monetary component.
- Do not divide, pool, or discount the delivery fee. The client never calculates authoritative prices.
- `DeliveryBatch.total_delivery_charge` must not be used to divide or discount individual order fees;
  its future reporting meaning remains to be specified.
- `PaymentStatus` currently has `PENDING`, `PAID`, and `REFUNDED`; it has no `FAILED` value. Do not
  overload an existing state to represent failure. Batch 3B must represent failed attempts and
  preserve attempt/refund history through an approved schema change.

See the proposed route inventory in [API ownership](API_OWNERSHIP.md) and
[API contract](../../contracts/api/API_CONTRACT.md). Route names and exact request/response fields
remain proposed until implemented and added to generated OpenAPI.

## 3. Permanent order-to-batch membership

The finalized batch must store the exact set of eligible individual order IDs in PostgreSQL.
Membership is immutable after finalization; one order cannot belong to multiple batches. Restaurant
and operations reads, item aggregation, delivery, pickup, and reward eligibility must use this
relationship, never `orders.slot_id == batch.slot_id` as a substitute.

The current schema has only `DeliveryBatch.slot_id` and `Order.slot_id`. Batch 3C adds nullable
`orders.batch_id`; one order can reference at most one batch. The coordinated migration must enforce
matching slot, campus, and restaurant and prevent membership changes after assignment. Do not
reconstruct historical membership by assigning every order sharing a slot to an old batch.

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
  persisted members only. Restaurant acknowledgement is not discretionary approval. No reject
  endpoint/action is allowed.
- `READY` means all food is packed and ready for delivery-partner collection **at the restaurant**.
  Member 3 may assign only after that state. `READY` is not campus arrival.
- Member 3 owns simulated assignment, dispatch, arrival, pickup verification, and completion.
- A slot with zero eligible paid orders is closed/expired without creating a batch.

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
| Retry/reconnect | WebSocket is best-effort and has no replay/outbox. Clients treat the event as an invalidation, refetch authoritative API state, and update the batch by `entity_id` idempotently. Ignore duplicate `event_id` values where observed. Mutation idempotency and durable event delivery are separate **PENDING** architecture decisions; exactly-once delivery is not available. |

The event type/envelope are implemented in Phase 2; the feature publisher and this workflow are
**NOT IMPLEMENTED**. A committed state change must never emit an event before commit or after a
rolled-back transaction. See [WebSocket ownership](WEBSOCKET_EVENT_OWNERSHIP.md) and the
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

The intended branches are `develop` (integration), `main` (stable),
`feature/student-app`, `feature/restaurant-dashboard`, and
`feature/operations-dashboard`. Each feature owner may begin feature-specific work against the
documented contracts. This does not authorize unilateral shared model, migration, router, common
frontend, OpenAPI, generated-type, or event-contract changes.

Each member owns their route group and feature modules, reuses the Phase 2 API/auth/WebSocket
components, and writes tests for ownership, transitions, errors, and event publication. Coordinate
one author/review sequence for every shared database/API/event change; keep all affected members in
the review. Do not overwrite another feature's files or discard existing work.

See the [three member guides](MEMBER_1_STUDENT_GUIDE.md),
[integration guide](INTEGRATION_AND_TESTING.md), and
[contribution rules](../../CONTRIBUTING.md) for branch and file boundaries.
