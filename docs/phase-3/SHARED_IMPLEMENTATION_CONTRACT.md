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
| Orders and payment | Batch 3A implements student order create/list/detail APIs; Batch 3B adds owner-scoped simulated payment/refund endpoints and durable attempt history | Batch 3C finalization verifies `CONFIRMED`/`PAID`, a persisted successful payment attempt, and no cancellation or successful full refund |
| Order price | Migration `d3c7b9a2e615` adds per-order fees and snapshots; migration `i8f4c2b9d1a0` adds item/order tax and shared item-charge snapshots with zero defaults for existing orders | Runtime total is item subtotal + direct item tax total + shared item charge + full per-order restaurant delivery fee + configured platform fee. Delivery/platform fees are never allocated to other orders |
| Payment attempts | Attempts remain append-only. Every refund records its original successful payment and `FULL` or `ITEM_PARTIAL` scope; item-level allocations are stored in append-only `refund_attempt_items` rows. The owner-only `GET /orders/{order_id}/payments/summary` reports the original successful charge, cumulative successful refunds, and net paid amount using only successful persisted attempts. An item is `REFUNDED` if any linked attempt succeeded, otherwise it reflects the latest linked `PENDING`/`FAILED` attempt, or null when none exists | Multiple item partial refunds are allowed; a unique successful-payment guard remains. Cumulative successful refunds are serialized and capped at the original payment amount. Legacy key replay/fingerprints remain unchanged. The payment/refund service emits no WebSocket event |
| Batch membership | `DeliveryBatch` has one unique `slot_id`; `Order.batch_id` is nullable, indexed, and backed by a composite slot/campus/restaurant FK; PostgreSQL prevents assignment except during new-batch creation and blocks later removal/reassignment | Restaurant and operations implementations must consume `Order.batch_id`; do not infer members by slot |
| Finalization | `finalize_batch` locks slot → orders → payment attempts, verifies confirmed/paid state plus successful persisted payment and no successful full refund, writes exact immutable membership, submits one batch, and queues outbox events atomically; empty eligible sets expire without a batch | Restaurant/operations feature APIs and consumers remain Member 2/3 work |
| Fleet manifest and load | Operations configures global vehicle-class count limits, per-vehicle load-unit capacities, and per-menu-item positive load units. Order items snapshot the configured load units at order creation; recommendations aggregate only paid, non-cancelled, non-rejected items from permanent `Order.batch_id` members | Load units are abstract simulation units, not measured weight or volume. Existing order snapshots are not changed by later menu configuration |
| Fleet assignment and route | A `READY` batch exposes a read-only manifest/recommendation. An operations user explicitly selects a compatible, available vehicle; the assignment endpoint revalidates the batch, load, class config and vehicle under database row locks, then atomically reserves the vehicle, creates the batch assignment and persists route tracking. This flow is vehicle-only and does not select or reserve a delivery partner; nullable partner fields are retained only for legacy assignment compatibility. The simulator advances hub → restaurant, requires dispatch at restaurant, then advances restaurant → campus; arrival and pickup completion remain separate | Vehicle availability is released at campus arrival. When actual hub/restaurant/campus coordinates are missing or unusable, the persisted route is marked schematic and the UI must not imply live GPS or road routing |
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
student cancellation retries only while the slot is active, and makes successful payment
idempotent. Payment and cancellation lock in slot → order → attempt order, matching the existing
finalizer's slot → order lock order. Item-level refunds use the same lock order and may occur after
batch finalization. Only a successful `FULL` refund sets order status `CANCELLED` and payment status
`REFUNDED`; a successful `ITEM_PARTIAL` refund leaves the remaining order active and `PAID`.
Finalization excludes successful full refunds but does not interpret a partial refund as a fully
refunded order. The simulator is injectable for tests and has a development-only server setting to
demonstrate failure; no client-supplied payment outcome or external provider is used.

Every new payment/refund attempt uses a globally unique `Idempotency-Key`. Payment and cancellation
continue using the existing v1 fingerprint over authenticated user, order, attempt type, and
server-derived amount. Item-refund attempts use v2, binding the restaurant actor, order, original
payment attempt, exact operation item IDs, and server-derived amount. An exact replay returns the
original attempt; key reuse with changed scope returns `409 Conflict`. Extra client payment fields
are rejected (`422`), not ignored. PostgreSQL uniqueness handles cross-order key races, while
slot → order row locks serialize same-order payment/refund and slot closure. The old schema allowed
duplicate keys across order/type scopes; `f5a1d9e7c432` preserves those attempts and keys in
`legacy_idempotency_key`, and the service recognizes a replay only in the original order/type scope
after verifying the legacy fingerprint. Existing attempts and refund-item allocations are never
updated or deleted by services; PostgreSQL triggers block direct SQL mutation. The
`e4b8c6d1a930` downgrade aborts before schema changes if attempt history exists; downgrade/re-upgrade
checks belong only in disposable PostgreSQL.

## 2. Individual amount and payment contract

- Keep each order and its payment result attributable to its student/order.
- Never allocate or split a delivery charge across orders.
- The order amount is
  `items_subtotal + direct_item_tax_total + shared_item_charge_amount + delivery_fee + platform_fee`.
- `delivery_fee` is the restaurant's configured `base_delivery_fee`, charged in full per order.
- `platform_fee` is server-configured and defaults to `Decimal("0.00")`.
- `direct_item_tax_total` is the sum of persisted item-level direct tax snapshots.
  `shared_item_charge_amount` is the persisted order-time total of item-level taxes/charges shared
  across items. Both currently default to zero and must be populated from an approved pricing source
  before a future tax/charge is included in a payment.
- Use `Decimal` and PostgreSQL `Numeric(10, 2)` for every persisted monetary component.
- Do not divide, pool, or discount the delivery fee. The client never calculates authoritative prices.
- `DeliveryBatch.total_delivery_charge` is not authoritative and is not populated for new batches.
  Keep the legacy column nullable to preserve any pre-existing value; derive any future reporting
  aggregate from batch members' individual order fees.
- `PaymentStatus` remains `PENDING`, `PAID`, or `REFUNDED`; it has no `FAILED` value. Do not
  overload an order-level state to represent failure. Attempt status records `FAILED` and preserves
  retry/refund history. Successful item partial refunds keep the order `PAID`; only a successful
  full refund changes it to `REFUNDED` and `CANCELLED`.

See the implemented payment routes and remaining proposals in [API ownership](API_OWNERSHIP.md) and
[API contract](../../contracts/api/API_CONTRACT.md). Implemented routes are represented in
generated OpenAPI.

## 3. Member 1 ↔ Member 2 item-refund service contract

The shared refund operation is internal backend service code; it does not add a public refund API.
Member 2 owns restaurant authorization and item rejection validation, reason/status persistence,
restaurant UI, and student notification integration. Member 1 owns refund calculation/execution,
association with the original successful payment, append-only refund history, idempotency, and
accounting. The service performs a defensive restaurant-user/restaurant match but does not persist
the rejection reason or item status.

The callable interface in `backend/app/services/payment_service.py` is:

```python
refund_rejected_items(
    db: Session,
    *,
    request: RejectedItemsRefundRequest,
    simulator: PaymentSimulator | None = None,
    now: datetime | None = None,
) -> ItemRefundAction
```

`RejectedItemsRefundRequest` is an immutable internal dataclass:

```python
RejectedItemsRefundRequest(
    order_id: int,
    original_payment_attempt_id: UUID,
    restaurant_user_id: int,
    rejected_item_ids: tuple[int, ...],
    all_rejected_item_ids: tuple[int, ...],
    idempotency_key: UUID,
)
```

- `rejected_item_ids` contains the exact item IDs rejected by this operation. Keep it unchanged
  when retrying that operation.
- `all_rejected_item_ids` contains every item currently rejected for this order, including this
  operation's IDs. Member 2 derives it from persisted item-status records in the same transaction.
  The service treats the order as unfulfillable only when this set exactly equals all persisted
  `OrderItem.id` values.
- `restaurant_user_id` is the authenticated restaurant actor. `original_payment_attempt_id` must
  identify this order's successful `PAYMENT` attempt. `idempotency_key` is a new globally unique
  UUID per rejection/refund operation.

`ItemRefundAction` returns:

```python
ItemRefundAction(
    order: Order,
    attempt: PaymentAttempt,
    refund_kind: RefundKind,  # FULL or ITEM_PARTIAL
    allocations: tuple[RefundItemAllocation, ...],
    remaining_refundable_amount: Decimal,
)
```

Each `RefundItemAllocation` contains `order_item_id`, `item_refund_amount` (persisted line subtotal
plus direct item tax), and `shared_charge_refund_amount`. The same values are appended to
`refund_attempt_items` for each attempt, including failed attempts. `PaymentAttempt.amount` is the
attempted total; for a final full refund it includes outstanding delivery/platform fees and equals
the original successful payment less prior successful refunds.

The service validates non-empty unique positive item IDs; order/batch eligibility; restaurant user
scope; original payment association; item ownership; order/item tax snapshot consistency; available
refund balance; and the cumulative successful-refund cap. It locks slot → order → order items →
original payment before calculation and writes. The call commits internally: Member 2 must acquire
the same slot → order locks and stage the rejection status/reason in the same `Session` transaction
before calling. The service re-locks the rows, flushes those staged changes, and commits them
atomically with the refund attempt and item allocations. Any raised exception rolls back both the
rejection changes and refund attempt. An injected simulator failure is not an exception: it commits
an append-only `FAILED` attempt and the rejection state, without changing order/payment full-refund
state; retry with a new key.

Expected domain errors are `404` for a missing order, `403` for a mismatched restaurant actor,
`422` for malformed/duplicate/empty IDs, and `409` for missing original payment, unfinalized or
ineligible order, foreign item IDs, changed request fingerprint, already-refunded items, inconsistent
persisted snapshots, or a refund balance/cap conflict. Unexpected database failures are rolled back
and propagated; callers must not convert them to a success-shaped response.

Idempotency binds the restaurant actor, order, original payment, exact operation item IDs, and
server-computed amount in a versioned SHA-256 request fingerprint. A matching key returns the
original attempt; changed scope returns `409`. Existing payment/cancellation v1 fingerprints and
legacy-key compatibility are unchanged. Refund history is append-only; failed attempts remain
retryable with new keys; cumulative successful refunds are serialized by the order/payment locks
and cannot exceed the original payment. The service emits no WebSocket event. Member 2 sends its
student notification only after this service returns successfully (the attempt may have `FAILED`
status). The current event registry has no item-refund-specific event, so any new notification
payload/recipient contract must be coordinated before it is introduced.

## 4. Permanent order-to-batch membership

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

## 5. Batch states and restaurant/operations handoff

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
  Member 3 may recommend and explicitly assign a configured fleet vehicle only after that state.
  `READY` is not campus arrival. The route must reach the restaurant before dispatch and must reach
  campus before operations can record arrival.
- Member 3 owns simulated assignment, dispatch, arrival, pickup verification, and completion.
- A slot with zero eligible paid orders is closed/expired without creating a batch.

### Pickup credential lifecycle

- On the successful `DISPATCHED` → `ARRIVED` transition, Member 3 creates one random OTP and QR
  token for each exact persisted batch member in the same transaction that marks the batch and
  member orders `ARRIVED`. No earlier credential creation or replacement route is provided.
- Member 1 exposes `GET /orders/{order_id}/pickup` for the authenticated owner only. It returns
  `{order_id, otp_code, qr_token}` only while both the order and its batch are `ARRIVED` and that
  order is not collected. A missing or another student's order returns 404; pre-arrival or
  post-collection reads return 409.
- Operations verifies exactly one credential against the order ID in the path. Successful
  verification marks only that order `COLLECTED`; the batch and assignment become `COMPLETED` only
  when every persisted batch member has been collected. Invalid credentials return 403.
- The owner-only `pickup.available` event carries the order ID and availability timestamp, never a
  credential. Ordinary order responses, operation batch reads, WebSocket events, and logs must not
  contain OTP/QR values. The operations `PickupRecordRead` response also excludes them.

The approved unavailable-item rule is item-level only: require a reason, refund only the rejected
item's amount and attributable charges while other items remain active, preserve the order/payment
history, and never reject the batch for one unavailable item. The refund service is Member 1-owned;
the rejection workflow remains Member 2-owned.

The existing `BatchStatus.CANCELLED` enum value is not part of this finalized normal lifecycle.
Do not use it as an invented rejection/refund path. Any decision to remove or use that persisted
value is coordinated schema work.

## 6. `batch.created` event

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

## 7. CampusBite Coins integration boundary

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

## 8. Feature branch authorization and shared-file rules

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
