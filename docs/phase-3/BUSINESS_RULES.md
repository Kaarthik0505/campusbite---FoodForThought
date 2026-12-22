# CampusBite – Business Rules

**Document type:** Authoritative business rules
**Applies to:** Member 1 – Student Application, Member 2 – Restaurant Dashboard, Member 3 – Operations Dashboard
**Status:** Authoritative for agreed rules. Any value or workflow marked pending below requires team confirmation before implementation.

---

## 1. Core Concept

Restaurant discovery is platform-wide. All participating active restaurants are visible to
authenticated students across campuses. Campus association applies to fulfilment workflows, not
restaurant ownership or discovery.

CampusBite is a campus-based group ordering platform.

Any student can create a restaurant-specific slot for their campus. Other students at the same
campus can join. Each student independently selects food and initiates payment for their own order
immediately after placing it.

When the slot closes, the backend groups all successfully paid and eligible individual orders into
one delivery batch. The restaurant prepares the batch, and simulated delivery operations take it to
the central campus pickup point.

### Fundamental principles

1. Every student maintains an individual food order.
2. Every student pays individually.
3. There is no fixed participant limit.
4. Only successfully paid orders enter a finalized batch.
5. Each student pays the complete amount for their own order, including the applicable delivery
   fee and platform fee; delivery fees are not shared or reduced across orders.
6. A finalized batch has fixed membership.
7. Restaurants cannot reject finalized batches.
8. Restaurant preparation and delivery operations are separate workflows.
9. All batches are delivered to the central campus pickup point.
10. No group-order discount or promotional subsidy is part of this model.
11. CampusBite Coins are individual rewards based on the paid eligible order count in a finalized
    batch; each eligible order receives the same reward amount once reward rules are approved.

---

## 2. Slot Creation and Joining

### 2.1 Slot creation

- A student starts a group order by selecting a restaurant and creating a slot.
- The first student becomes the slot creator.
- The slot is associated with one restaurant and one campus.
- Any student may create a slot for an active platform restaurant for their campus.
- Other students from the same campus can discover and join the slot.
- There is no fixed participant limit.

### 2.2 Slot duration

- Default duration: 45 minutes.
- Configurable duration: 30–60 minutes.
- The slot creator's start time determines when the slot begins.
- The slot closes automatically when its duration expires.
- Send a reminder during the final 5–10 minutes before closure. The current implementation queues
  one in-app reminder on the first scheduler pass in the final 10-minute window; its polling
  interval is configurable and defaults to 15 seconds. The reminder and its outbox event commit
  together and are delivered to the intended active participant's private WebSocket room.
- `ACTIVE` in these rules means the existing open, unexpired slot state; it is not a new persisted
  enum value unless a coordinated schema change is approved.
- When the slot closes, participation and cancellation are locked.

Example:

A student creates a slot at 9:00 AM with a 45-minute duration. The slot closes at 9:45 AM.

### 2.3 Joining and ordering

- Participants can join an active slot.
- Each participant selects their own food items.
- Food choices are maintained in individual carts.
- Each participant creates an individual order.
- A participant may create multiple distinct orders in the same slot; do not impose a one-order-per-slot restriction.
- Students can cancel their participation or order only while the slot is `ACTIVE`.
- A participant may not join, leave, or cancel after slot closure.
- A participant cannot leave while they have an uncancelled order. An unpaid order must be cancelled first; a paid order must be cancelled through the full-refund workflow first.
- The system must not combine different students' food choices into one shared customer order.

---

## 3. Payment Rules

### 3.1 Individual payment timing and amount

- A student can initiate payment immediately after placing their individual order; payment does not
  wait for slot closure.
- Each student pays the complete amount for their own order.
- The amount includes normal item prices, the applicable delivery fee, and the platform fee.
- Each order retains its own payment association and result.
- No shared delivery-fee reduction, group-order discount, or promotional subsidy applies.
- The payment flow is simulated; do not claim a real payment-provider integration.

Batch 3B implements payment as a backend-controlled simulation, not a real payment-provider
integration. Each payment/refund attempt is persisted with its own immutable outcome; failures
remain in history and a retry is a new attempt. The simulator outcome is controlled by backend
configuration (failure mode is development-only), never by a client success flag. A repeated
request with the same idempotency key returns its original attempt; a new key is required for a
retry. A successful payment is not duplicated by subsequent requests.

Every payment and refund attempt requires a UUID `Idempotency-Key` header. Keys for new attempts
are globally unique across orders and attempt types. The server stores a deterministic SHA-256
request fingerprint over the authenticated user ID, order ID, attempt type, and server-derived
amount normalized to two decimal places. Repeating the same operation with the same key returns the
original attempt. Reusing a key for another user, order, operation type, or amount returns
`409 Conflict`. Payment and cancellation endpoints reject extra JSON fields (including `amount`,
`success`, and `outcome`) with `422`; clients cannot set prices or simulator results. A failed
payment retry must use a new key. Database uniqueness and slot → order → attempt locking serialize
concurrent requests.

The legacy schema allowed the same key in different order/type scopes. Migration
`f5a1d9e7c432` preserves those existing rows and their keys in `legacy_idempotency_key`; legacy
replay is recognized only for its original order and attempt type, with the backfilled fingerprint
still checked. Historical keys remain reserved: they cannot be used to create a different new
operation. Migration `g6c1d2e3f4a5b` adds a PostgreSQL trigger with transaction-level advisory
serialization so direct SQL and ORM inserts cannot place a new current key equal to an existing
historical legacy key. The trigger reserves both key namespaces without prohibiting duplicate
legacy keys in separate valid order/type scopes. The public header contract is unchanged.

Payment and refund attempts are append-only. A refund attempt references the original successful
payment attempt; item-level refunds also retain the item allocations calculated from the original
order snapshots. The forward migration backfills existing full-refund associations without changing
attempt outcomes or merging history. Downgrading the original payment-history migration is refused
while any attempt exists, preserving failed, successful, and refund history.

The order continues to use `PENDING_PAYMENT` / `PENDING` on creation. A successful payment sets
`CONFIRMED` / `PAID`; a failed attempt leaves it `PENDING_PAYMENT` / `PENDING`. A successful full refund keeps the successful payment attempt, adds a successful refund attempt,
and sets `CANCELLED` / `REFUNDED`. A successful item-level partial refund does not cancel the order
or change `PAID`; failed refund attempts leave the order's payment and lifecycle state unchanged.

### 3.2 Payment eligibility

An order is eligible for batch finalization only when:

1. It belongs to the slot being closed.
2. The individual order is eligible under the approved order lifecycle.
3. Its payment has succeeded before the slot closes.
4. It has not been cancelled.

Thus only orders with `status=CONFIRMED`, `payment_status=PAID`, a persisted successful payment
attempt, and no cancellation or successful refund can qualify. `PENDING`, failed payment attempts,
and `REFUNDED` orders are ineligible. Batch 3C must use the final persisted state at slot closure;
the order status fields alone are not proof of successful payment.

The following must not enter a finalized batch:

- Unpaid orders.
- Failed payments.
- Pending payments.
- Cancelled orders.

### 3.3 Active-slot cancellation and refunds

- Students may cancel their participation or individual order only while the slot is `ACTIVE`.
- An unpaid order must be cancelled before its participant can leave.
- A paid order must be cancelled through the approved full-refund workflow before its participant can leave.
- After slot closure, participation and order cancellation are disabled.
- Student cancellation refunds are simulated and must preserve payment/refund history. No order or
  payment record may be silently deleted. A failed cancellation refund remains retryable only while
  the slot is active and does not permit leaving before the refund is completed.

### 3.4 Participants who do not pay

- Their unpaid, pending, or failed orders are excluded from batch finalization.
- They must not increase the finalized batch's order count.
- They must not contribute to its reward-eligibility count.
- They must not appear in the restaurant's preparation queue.
- They cannot be added to an already-finalized batch through a later payment.

---

## 4. Individual amount composition

Each order is priced independently:

`items_subtotal + direct_item_tax_total + shared_item_charge_amount + delivery_fee + platform_fee`

`items_subtotal` uses server-read menu prices and requested quantities. `delivery_fee` is the
restaurant's configured `base_delivery_fee`, charged in full independently to each order.
`platform_fee` is server-configured and defaults to ₹0.00 until configured. Do not divide,
discount, or pool delivery fees. `direct_item_tax_total` is the sum of order-time direct tax
snapshots on individual order items. `shared_item_charge_amount` is a persisted order-time total
for item-level taxes/charges shared across items. Both currently default to ₹0.00. The frontend may
display the server's fee breakdown but must not calculate authoritative prices or totals.

Use `Decimal` and PostgreSQL `Numeric(10, 2)` for persisted currency. Keep item prices and payment
records attributable to each individual order. The legacy delivery-share allocator is not part of
the Phase 3 pricing rule and must not be used to reduce an individual student's fee.

Batch 3A stores immutable order-item name and price snapshots. Current menu changes must not rewrite
an existing order's item snapshots.

---

## 5. CampusBite Coins — Group rewards

Rewards depend on the total number of successfully paid, eligible orders in the finalized batch,
not the number of participants who joined the slot.

- Every successfully paid eligible order in the batch receives the same number of coins.
- Rewards are not a shared pool and are not divided among students.
- Higher paid eligible order counts may unlock higher coin rewards.
- Coins are intended for future CampusBite orders.
- Exact reward tiers, coin values, redemption rules, and credit timing are **PENDING**.
- Do not implement arbitrary reward values or treat proposed tiers as finalized rules.

Example: if 12 students join a slot and 9 successfully paid eligible orders enter its finalized
batch, reward eligibility is based on 9 orders; each of those eligible students receives the same
approved reward amount.

There is no reward/coin model, service, API, or event in the current implementation. The future
reward interface and persistence design must be coordinated; until its pending rules are approved,
only document the eligibility input and do not credit invented values.

---

## 6. Batch Finalization

### 6.1 When is a batch created?

A batch is finalized when the slot closes:

1. The backend identifies all eligible individual orders with successful payment at slot closure.
2. Failed, pending, cancelled, and unpaid orders are excluded.
3. The eligible orders are grouped into one delivery batch.
4. The batch and its exact, permanent order membership are persisted.

Only one finalized batch should be created for a given slot. If a slot closes with zero eligible
paid orders, close/expire it without creating a batch.

### 6.2 Permanent batch membership

This is a critical rule.

When a batch is finalized, the system must record the exact individual orders belonging to it.

For example:

A slot contains five participants:

| Student | Payment | Batch membership |
|---|---|---|
| A | Successfully paid and eligible | Included |
| B | Successfully paid and eligible | Included |
| C | Failed | Excluded |
| D | Successfully paid and eligible | Included |
| E | Unpaid | Excluded |

The finalized batch contains exactly three orders: A, B and D.

Once finalized:

- Batch membership cannot change automatically.
- A payment completing after slot closure cannot add an order to the batch.
- An unpaid order cannot appear in restaurant preparation details.
- A failed or pending order cannot appear in the batch.
- Counts and food quantities must be calculated only from finalized batch members.
- Reward eligibility is calculated from this exact paid eligible member set.
- Each individual order must retain its own identity.
- An order must not belong to multiple finalized batches.
- Each order item retains its optional special instructions with its item and price snapshot.

The backend must permanently persist exact order-to-batch membership in PostgreSQL. Batch 3C uses
nullable `orders.batch_id`: each order can belong to at most one batch, and database constraints
must enforce matching slot, campus, and restaurant. Once assigned, membership cannot be changed.
Never rely on slot-wide queries or temporary in-memory lists. Never backfill legacy membership by
assigning every order sharing a slot to an old batch.

### 6.3 Finalization ownership

**Member 1 owns slot closure, batch finalization, permanent membership, and reward eligibility calculation/integration.**

The shared backend finalization service must:

- Close the slot and identify successful, eligible individual payments.
- Select eligible orders.
- Persist the batch.
- Persist its exact order membership.
- Prevent duplicate finalization.
- Make the finalized batch available to the restaurant as `SUBMITTED` before publishing `batch.created`.
- If no eligible orders exist, close/expire the slot without creating a batch.
- Determine reward eligibility only from finalized paid eligible orders; reward values and credit
  timing remain pending.

Member 2 consumes finalized batches. Member 3 consumes batches that become ready for delivery.

---

## 7. Batch and Restaurant Lifecycle

The following is the agreed logical lifecycle.

### 7.1 CREATED

Meaning:

The batch record has been created from the eligible paid orders identified when the slot closes.

At this stage:

- Eligible orders are permanently associated with the batch.
- The batch is not yet actionable in the restaurant queue.

### 7.2 SUBMITTED

Meaning:

The backend has made the finalized batch available in the restaurant dashboard. Only `SUBMITTED`
batches are actionable in the restaurant queue.

At this stage:

- The restaurant can see the incoming batch.
- The restaurant can inspect individual orders and food quantities.
- The batch appears in the incoming queue.
- The batch is not yet being prepared.

Member 1's finalization workflow owns making the batch `SUBMITTED`. The implementation must not
publish `batch.created` while the batch is still unavailable to the restaurant. Whether `CREATED`
is a separately committed state or an internal step before `SUBMITTED` must be specified in the
service contract; it must not create a window in which the event is delivered but the queue cannot
return the batch.

### 7.3 ACCEPTED

Meaning:

The restaurant acknowledges receipt of the submitted batch and takes responsibility for preparing it.

Important:

- Acceptance is an acknowledgement, not a discretionary approval or eligibility decision.
- The restaurant cannot reject a valid finalized batch.
- The restaurant proceeds with preparation.

### 7.4 PREPARING

Meaning:

The restaurant has started preparing the food.

At this stage:

- The restaurant updates preparation progress.
- Order identities remain separate.
- The preparation quantities come only from finalized batch members.

### 7.5 READY

Meaning:

All food belonging to the batch is prepared, packed and ready for the delivery partner to collect from the restaurant.

At this stage:

- The restaurant marks the batch READY.
- Member 2 publishes the agreed `batch.ready` event after the state transaction commits; Member 3's
  operations dashboard consumes it.
- Member 3 configures supported fleet classes, per-campus vehicles, and abstract menu-item load
  units. The dashboard recommends a compatible vehicle, but an operations user must explicitly
  select and assign it.
- Vehicle assignment and movement are simulated; no real third-party, live-GPS, weight, or volume
  integration is implied. Dispatch is blocked until the vehicle reaches the restaurant, and campus
  arrival is blocked until the simulated route reaches the pickup point.

**Important distinction:** READY does not mean the food has reached the campus pickup point. Arrival is a separate operations status.

### 7.6 Subsequent operations lifecycle

After READY, Member 3 owns the delivery workflow:

- ASSIGNED – Compatible fleet vehicle explicitly assigned by operations.
- DISPATCHED – Vehicle has reached the restaurant and operations marks it as departed with the food.
- ARRIVED – Simulated vehicle route has reached the central campus pickup point and operations
  records arrival.
- COMPLETED – Pickup verification has successfully finished the batch, which is then closed. The
  exact technical condition for determining batch-wide pickup completion must be coordinated
  without changing this lifecycle meaning.

These are operations responsibilities, not restaurant preparation responsibilities.

---

## 8. Restaurant and Item Rejection Policy

**Restaurants cannot reject a finalized batch.**

This is an explicit CampusBite business decision.

Consequently:

- A whole-batch rejection workflow is not allowed.
- The restaurant dashboard must not present a Reject Batch action.
- A batch cannot be rejected because one of its items is unavailable.
- Member 2 must not independently implement whole-batch rejection semantics.

### Finalized item-level rejection and refunds

A restaurant may reject an unavailable individual order item only with a persisted reason. A whole
batch rejection is prohibited. Rejecting one item does not affect the other active items in that
student's order, and does not delete or rewrite the order or its payment/refund history.

For a partial item refund, return only:

- The rejected item's original persisted order-time line subtotal.
- Taxes directly attributable to that item, from its persisted order-time tax snapshot.
- The item's attributed share of shared item-level taxes/charges.

Allocate each shared charge once across the original order items using:

`item line subtotal / original order item subtotal × shared item-level charge`

Use the original persisted order-time snapshots. Compute the allocation in Decimal/integer paise:
floor each exact proportional share to paise, distribute remaining paise by descending fractional
remainder, and break ties by ascending persisted `order_item.id`. The complete allocation must sum
exactly to the original shared charge. Rejections consume these fixed per-item shares; do not
reallocate among only the remaining items. This keeps repeated item refunds within the original
attributable total.

While at least one order item remains active, keep the full original delivery and platform fees
unchanged. A partial refund leaves the order active and its order-level payment status `PAID`.
Multiple partial refunds may be made against the same successful payment; each is separately
recorded and references that original payment attempt. Cumulative successful refunds must never
exceed the original successful payment amount.

When all items in the order are rejected, the order is unfulfillable. Refund the remaining balance
so that prior successful partial refunds plus the final successful refund equal the full original
successful payment, including delivery and platform fees. A failed refund does not mark the order
cancelled or fully refunded. Only after the full refund succeeds set the order to `CANCELLED` /
`REFUNDED`; preserve all prior item, order, payment, and failed-refund records. Failed attempts
remain append-only and retryable with a new idempotency key. A repeated key replays the original
attempt and cannot create another refund.

The shared refund service and data model are Member 1-owned. Item rejection authorization, reason
and item status persistence, restaurant UI, and student notification integration are Member 2-owned.
See the exact internal service boundary in the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md). Student cancellation remains
a separate active-slot full-refund flow; it does not replace or bypass item-level refunds.

---

## 9. WebSocket Event Ownership

### 9.1 batch.created

**Publisher owner: Member 1, through the shared batch-finalization service.**

The event must be committed to the transactional outbox in the same transaction as finalization.
The dispatcher publishes it after that transaction commits. The event must therefore be available
only after:

1. Successful payment verification for every eligible member.
2. Successful batch creation.
3. Successful persistence of finalized order membership.
4. The batch is available to the restaurant as `SUBMITTED`.
5. Successful database transaction commit.

The event informs the restaurant dashboard that a new finalized batch is available.

The event envelope must follow the existing Phase 2 WebSocket contract.

The payload must contain the agreed operational identifiers:

- slot_id
- campus_id
- restaurant_id
- eligible_order_count

The envelope's entity_id identifies the batch.

Do not include payment credentials, sensitive student information or pickup credentials in broadly distributed events.

### 9.2 Restaurant events

Member 2 owns restaurant-side event publication.

Existing event infrastructure must be reused for:

- Batch acknowledgement (`restaurant.batch_accepted`).
- Preparation updates.
- Batch readiness.
- Batch status changes.

These events must be published only after the corresponding database transaction commits.

### 9.3 Operations events

Member 3 owns delivery-side event publication, including assignment, dispatch and arrival updates, following the existing WebSocket event contract.

### 9.4 WebSocket principles

- Reuse the existing Phase 2 connection manager.
- Reuse the authenticated WebSocket ticket mechanism.
- Reuse the standard event envelope.
- Enforce restaurant, student and operations authorization.
- Do not introduce a second event manager.
- Do not publish events for rolled-back transactions.

---

## 10. Individual Order and Batch Separation

An individual order and a delivery batch are different entities.

An individual order represents what one student purchased.

A batch represents a collection of eligible individual orders grouped for delivery.

Therefore:

- Each student sees their own order.
- Each student pays individually.
- Restaurant staff see the necessary individual food orders grouped under a batch.
- Operations staff see the batch and its delivery information.
- The central pickup point receives the grouped delivery.
- Pickup verification must preserve individual student order identities.

No member should replace individual order identities with a single shared customer order.

---

## 11. Member Ownership

| Responsibility | Owner |
|---|---|
| Slot creation and joining | Member 1 |
| Individual carts and orders | Member 1 |
| Checkout and simulated payment | Member 1 |
| Payment verification and batch finalization | Member 1 |
| `batch.created` publisher | Member 1 / shared finalization service |
| Reward eligibility calculation and integration | Member 1 |
| Restaurant incoming batch queue | Member 2 |
| Restaurant batch details | Member 2 |
| Restaurant acknowledgement | Member 2 |
| Food preparation updates | Member 2 |
| Mark batch READY | Member 2 |
| Delivery assignment | Member 3 |
| Delivery dispatch and arrival | Member 3 |
| Pickup verification | Member 3 |

Shared database models, API contracts, WebSocket infrastructure and common configuration require team coordination.

No member should independently change shared infrastructure without notifying the others.

---

## 12. Rules for Implementation

All three members must follow these constraints:

1. Use the existing modular-monolith FastAPI backend.
2. Use the existing PostgreSQL database and SQLAlchemy models.
3. Use the existing Next.js application and role-based route structure.
4. Preserve the shared API client and authentication mechanisms.
5. Preserve the existing WebSocket manager and event envelope.
6. Use exact decimal currency calculations.
7. Do not include unpaid orders in finalized batches.
8. Do not use slot-wide queries as a substitute for finalized batch membership.
9. Do not introduce restaurant rejection functionality.
10. Do not confuse restaurant READY with delivery arrival.
11. Keep student, restaurant and operations responsibilities separate.
12. Coordinate all shared schema and API contract changes.
13. Do not split delivery fees or invent CampusBite Coins tiers/values.

---

## 13. Pending Technical Decisions

Batch 3A implements individual order creation and reads; Batch 3B implements independent simulated
payments, attempt/refund history, and active-slot cancellation; Batch 3C implements slot-close
finalization and permanent membership. Do not pull Batch 3B or 3C behavior into Batch 3A.

The payment simulator uses a server setting with a development-only failure demonstration mode;
retry and idempotency behavior is specified above. `DeliveryBatch.total_delivery_charge` is a
nullable legacy field only; new batches do not populate it, and individual order fees remain
authoritative.
Reward tiers, values, redemption rules, credit timing, persistence, and future integration
interface remain pending. The existing `CANCELLED` batch enum is not part of the finalized normal
lifecycle; delivery retry and delay handling must not introduce new states without approval.

The following are finalized: no fixed participant limit; multiple orders per participant per slot
are allowed; slot duration is 30–60 minutes (default 45); payment is available immediately after
each order; each order pays the full configured delivery fee and platform fee; cancellation is
disabled after slot closure; an order must be cancelled/refunded before its participant leaves;
zero eligible orders produce no batch; `CREATED` precedes `SUBMITTED`; and only successfully paid,
eligible, non-cancelled orders enter permanent batch membership.

Changes to these rules must be reflected in this document and communicated to all three members before implementation.

---

**End of Business Rules**
