# Phase 3 database ownership and change control

The repository models fifteen SQLAlchemy tables after item-refund accounting; migration
`i8f4c2b9d1a0` adds order-time charge snapshots, refund-attempt allocations, and constraints. The
development database was previously observed at revision `b7d5f3a2c841`; that historical
observation is not a verified current revision. This document
distinguishes **feature data ownership**
(who may implement a reviewed endpoint that reads/writes rows) from **schema ownership** (who may
change shared models or migrations). Feature ownership never grants permission to edit shared
models unilaterally. The [Phase 3 Business Rules](BUSINESS_RULES.md) are authoritative for the
immediate individual payment, active-slot cancellation, no-fee-sharing rule, permanent order-to-batch
membership, and reward eligibility basis. The
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) records current model gaps.

The source of truth is `backend/app/models/` plus Alembic revisions
`1974890c3e40`, `6d37725dbbfa`, `8f2c1d4e5a60`, `a6c4e2f1b930`, `b7d5f3a2c841`,
`d3c7b9a2e615`, `e4b8c6d1a930`, `f5a1d9e7c432`, `g6c1d2e3f4a5b`, `h7b3c9d1e4f6`, and
`i8f4c2b9d1a0`. The current repository migration head is `i8f4c2b9d1a0`; this is not a claim that
the shared development database has been migrated. The diagram is in
[`docs/database/ER_DIAGRAM.md`](../database/ER_DIAGRAM.md).

## Table responsibilities

| Table | Purpose and relationships | Feature data owner / readers | Important constraints and coordination |
|---|---|---|---|
| `campuses` | Campus name/code, active state, pickup-point name; parent of students, slots, and orders, with a legacy restaurant association | Shared seed/platform data; Member 1 reads campus context; Member 3 reads operational summaries | `code` unique; no campus administration endpoint exists; campus changes are shared |
| `users` | Auth identity, password hash, role, nullable `campus_id` and `restaurant_id`; linked to slots, participation, orders, pickup verification | Shared auth owns writes; each member reads only the needed authenticated identity; Member 3 is `verified_by` | Email normalized lowercase with unique `lower(email)` index; do not expose hash; auth/role/ownership changes require shared review |
| `restaurants` | Legacy seed/schema campus association plus menu items, users, slots, orders, and delivery batches; discovery is platform-wide and does not use this association to restrict students | Shared data steward; Member 1 lists all active participating restaurants; Member 2 operates only its assigned restaurant; Member 3 reads operational context | Unique `(campus_id, name)`; non-negative `base_delivery_fee`; no restaurant CRUD endpoint exists |
| `menu_items` | Belongs to restaurant; referenced by order items | Member 1 reads available items and submits selected IDs/quantities; Member 2 may read for preparation | Non-negative `price`; no category attribute/table and no menu-management endpoint |
| `slots` | Belongs to one campus/restaurant and creator; parent to participants/orders; one batch | Member 1 creates and manages participation lifecycle; Member 2 reads restaurant slot context; Member 3 reads operational context | Duration 30-60; `starts_at < expires_at`; unique `(id,campus_id,restaurant_id)` supports consistency FKs; one delivery batch per slot |
| `slot_participants` | Join/leave history connecting user and slot | Member 1 owns join/leave behavior; Member 2 may read aggregate counts; Member 3 may read counts for operations | Partial unique index permits one active row per `(slot_id,user_id)` where `left_at IS NULL`; no contact details in broad event payloads |
| `slot_reminders` | One persisted reminder record per slot participant | Member 1 sends in-app reminder once and prevents duplicates across retries/restarts | Unique `(slot_id,user_id)`; no credential or contact data |
| `slot_event_outbox` | Durable pending/delivered event records for slot expiry, participant reminders, and `batch.created` | Member 1 scheduler claims and dispatches; authorized clients receive only scoped events | Unique event and dedupe IDs; expiring row claims; reminder targets one user; batch events reference the batch and route to authorized batch/restaurant/campus rooms |
| `orders` | One student's order in a slot, with campus/restaurant, status/payment status, order-time fee/tax snapshots, and permanent batch membership; parent to items and pickup | Member 1 creates, reads, pays/cancels/finalizes, and owns refund accounting; Member 2 reads permanent batch members; Member 3 updates delivery/collection only for batch members | Composite FKs enforce slot/campus/restaurant consistency; `batch_id` is nullable, indexed, and immutable once assigned; multiple orders per user/slot are allowed. `total_amount = items_subtotal + direct_item_tax_total + shared_item_charge_amount + delivery_fee + platform_fee` |
| `order_items` | Individual menu item with quantity, immutable menu-item name/price/direct-tax snapshots, and optional special instructions for one order | Member 1 creates line items; Member 2 reads, rejects unavailable items, persists the reason/status, and aggregates kitchen quantities; Member 3 reads only required delivery/pickup data | Quantity > 0; unit price, line total, and direct tax are non-negative; special instructions are nullable and bounded; current menu changes never rewrite snapshots |
| `payment_attempts` | Immutable simulated payment/refund attempts for an individual order, including original payment association and refund scope | Member 1 owns payment/refund calculations and accounting; Member 2 calls the internal item-refund service after authorizing and staging item rejection; no other member edits attempts | New attempts have globally unique UUID `idempotency_key`; legacy key collisions are retained and scoped; payment/cancellation v1 fingerprints remain unchanged; item refund v2 fingerprints bind actor/order/original-payment/item-set/amount. A unique successful payment guard remains; multiple successful refunds are allowed subject to service locking and cumulative cap. `original_payment_attempt_id` identifies the successful payment; `refund_kind` is `FULL` or `ITEM_PARTIAL` |
| `refund_attempt_items` | Append-only per-attempt association and attributable amount for each item covered by a refund attempt | Member 1's refund service writes; Member 2 reads only as needed for refund results and history | Composite primary key `(refund_attempt_id, order_item_id)`; stores item subtotal + direct tax and the allocated shared-charge amount as `Numeric(10,2)`; PostgreSQL blocks update/delete |
| `delivery_batches` | One consolidated batch for a slot, campus and restaurant; parent to one assignment and exact finalized order membership | Member 1 owns Batch 3C finalization; Member 2 acknowledges/prepares; Member 3 handles delivery; Member 1 follows individual orders | Unique slot; composite FK enforces slot/campus/restaurant match; membership is persisted via `orders.batch_id`. Legacy `total_delivery_charge` values are preserved but nullable and not populated for new batches |
| `delivery_assignments` | Simulated partner fields, status, and assignment/dispatched/arrival timestamps; belongs to one batch | Member 3 creates/updates assignment; Members 1 and 2 read only relevant status | Unique `batch_id`; partner name/phone are nullable; no external partner integration and no delivery SLA field |
| `pickup_records` | One order's OTP/QR, collection state/time, and verifying user | Member 3 creates records on batch arrival and verifies/completes collection; Member 1 reads only its own credential while the order and batch are `ARRIVED` and the order is uncollected; Member 2 may read completion status, never credential | Unique `order_id` and `qr_token`; do not include OTP/QR in ordinary order responses, logs, or WebSocket events |

### Relationships in plain language

- A legacy restaurant `campus_id` remains in the schema, but it does not represent restaurant
  ownership or restrict platform-wide discovery. A campus has many student accounts, slots, and orders.
- One restaurant has many menu items, slots, orders, and batches; restaurant users are associated
  with their assigned restaurant.
- A slot belongs to exactly one campus and restaurant, and many students can have participation
  history in it.
- Each student's `Order` remains separate and can have multiple orders in one slot. It has many
  `OrderItem` rows, each referencing a menu item and preserving its name and price at order time.
- Each order may have multiple append-only `PaymentAttempt` rows. A failed payment/refund remains
  visible as history; one successful payment is enforced per order, while multiple successful
  refunds are allowed subject to service locking and the cumulative refund cap.
  `f5a1d9e7c432` globally uniquifies keys for new attempts and backfills fingerprints over
  authenticated user ID, order ID, attempt type, and the two-decimal server-derived amount. Legacy
  duplicate keys are preserved in a separate field and remain scoped to their original order/type;
  no attempt is merged or deleted. Reusing a key with a different fingerprint/scope is a service-
  level `409 Conflict`.
- A slot can produce at most one `DeliveryBatch`. The batch groups delivery, not order identity.
- Batch 3C uses nullable `orders.batch_id` to persist exact order membership. Each order belongs to
  at most one batch; a batch can contain many orders. Composite database constraints enforce matching
  slot, campus, and restaurant. PostgreSQL prevents assignment except during creation of a new
  `CREATED` batch and prevents later reassignment/removal. Never reconstruct legacy membership by
  selecting all orders sharing the batch's slot.
- A batch has at most one `DeliveryAssignment`. Each order has at most one `PickupRecord`.
- `payment_status` remains `PENDING`, `PAID`, or `REFUNDED` on `orders`; payment attempts store
  append-only outcomes and do not add `FAILED` to order status. Partial refunds preserve `PAID` and
  the active order lifecycle; only a successful full refund sets `REFUNDED` / `CANCELLED`.
- Each payment/refund attempt is bound to the original successful payment. Partial and failed item
  refund attempts append `refund_attempt_items` allocations; no attempt or allocation is updated or
  deleted. A unique successful payment is enforced by PostgreSQL; multiple refund rows are permitted
  and the service locks the order/original payment and caps cumulative successful refunds.
- Batch 3A stores `items_subtotal`, full per-order `delivery_fee` from `Restaurant.base_delivery_fee`,
  and server-configured `platform_fee` (default ₹0.00). Migration `i8f4c2b9d1a0` adds
  `OrderItem.direct_tax_amount`, `Order.direct_item_tax_total`, and
  `Order.shared_item_charge_amount`, all with zero defaults for pre-existing orders. The total is
  constrained to their sum. Existing totals remain unchanged by the zero-default backfill. The prior
  `delivery_share` formula is removed.
- Shared item charges are allocated once from original `OrderItem.line_total` snapshots using
  integer-paise largest remainder: descending fractional remainder, then ascending stable item ID.
  The allocated shares sum to the persisted original shared charge, and later rejected items do not
  cause reallocation among remaining items.
- Batch 3B stores independent payment attempts and active-slot full-cancellation refunds; item-level
  refunds use the internal service contract documented in
  [the shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md). Restaurant rejection
  reason/status persistence remains Member 2-owned.
- There is no CampusBite Coins table/ledger or reward service. The reward eligibility source is the
  exact finalized paid eligible membership; persistence and credit timing are pending.

## Cross-cutting database invariants

- Money uses `Numeric(10, 2)` in PostgreSQL and `Decimal` in Python. Never use binary floating
  point for persisted currency or fee allocation.
- Each order's persisted total is its server-priced item subtotal plus the full configured
  restaurant delivery fee and configured platform fee. No delivery fee is divided or reduced.
- Orders are not merged when a batch is finalized. Menu items and simulated payment state remain
  attributable to the individual order.
- Finalized batch membership is immutable. A late payment or an order created/cancelled outside the
  approved pre-finalization flow cannot silently change the batch's member set. Batch counts,
  preparation quantities, delivery, and pickup linkage must use the persisted membership.
- Orders and batches must match the campus and restaurant of their slot.
- Case-insensitive duplicate user emails are rejected.
- Existing checks cover non-negative menu prices, restaurant fees, order totals, and delivery batch
  charges; quantity must be positive.
- Migration `g6c1d2e3f4a5b` protects the current/legacy idempotency key namespaces with a
  PostgreSQL trigger and transaction-level advisory lock. It prevents direct SQL or ORM inserts
  from using a new current key that matches any historical legacy key, while preserving duplicate
  legacy keys across legitimate order/type scopes.

## Proposed ownership matrix

`R` means feature-responsible for an agreed data workflow. `C` means consulted/read dependency.
The shared backend/technical lead is accountable for shared model and migration changes.

| Table | Member 1 | Member 2 | Member 3 | Shared backend / data steward |
|---|---:|---:|---:|---:|
| `campuses` | C/read | C/read | C/read | A/R |
| `users` | C/own profile | C/own profile | C/own profile | A/R auth |
| `restaurants` | R/read discovery | R/assigned operation | C/read | A/R shared catalog |
| `menu_items` | R/read/order selection | C/read preparation | C/read if required | A/R catalog changes |
| `slots` | A/R student creation/lifecycle | C/read | C/read | C/service coordination |
| `slot_participants` | A/R join/leave | C/aggregate | C/aggregate | C/constraints |
| `orders` | A/R create/read/pay/active-slot cancel/finalize and reward eligibility | R/read finalized batch members | R delivery/pickup state | A/R membership/pricing/payment schema and invariants |
| `order_items` | A/R creation | R/read/aggregate | C/read | C/invariant owner |
| `delivery_batches` | A/R payment/finalization and `batch.created` | A/R acknowledgement/preparation | A/R delivery steps | A/R shared schema/migration and invariant review |
| `delivery_assignments` | C/read status | C/read status | A/R assignment and progress | C/model owner |
| `pickup_records` | R/read own credential | C/read collection status only | A/R verification/collection | C/security/schema owner |

The table's `R` does not mean the member may update arbitrary rows. Every feature API must check
role, record ownership, and lifecycle state. A member can propose a data workflow; they cannot
unilaterally alter a shared model.

## Shared schema change rules

1. No member independently edits shared SQLAlchemy models.
2. No member independently creates or runs a migration on the shared integration branch.
3. Discuss the need and API impact with all affected members before implementation.
4. Model changes require affected-member agreement and technical-lead approval.
5. One named migration author creates a new revision. Never rewrite an applied migration.
6. Review both upgrade and downgrade. The Batch 3C migration `h7b3c9d1e4f6` must refuse to discard
   any assigned order membership or make the legacy charge column non-null while null rows exist.
   PostgreSQL also prevents a finalized batch from being reopened or having its finalization
   timestamp cleared. Test upgrade,
   downgrade, and re-upgrade in a disposable PostgreSQL database/schema; never downgrade the
   persistent development database for a check.
   `f5a1d9e7c432` preserves old scoped duplicate keys and restores the legacy key column on
   downgrade. The `e4b8c6d1a930` downgrade checks for any `payment_attempts` row before dropping
   anything and refuses with an actionable error if history exists.
   Its downgrade is allowed only with an empty table; payment/refund history is never implicitly
   removed.
7. Prefer existing relationships, constraints, and services. Do not duplicate domain logic.
8. Keep student orders, order items, simulated payment state, delivery batch, assignment, and pickup
   state properly attributable; never flatten orders into a batch total.
9. Keep model, schema, API contract, OpenAPI, generated TypeScript, services, and tests consistent.
10. Do not add a menu category, invented reward value/ledger, delay state, or unrelated field. No
    participant cap or one-order-per-slot restriction may be introduced. Payment/refund history and
    permanent batch membership must follow the approved Batch 3B/3C contracts and forward migrations.

## Migration and validation checklist

- Confirm the current Alembic head before creating a revision.
- State affected tables/constraints and data migration/backfill behavior in the pull request.
- Use a disposable PostgreSQL schema to exercise both migration directions.
- Run PostgreSQL integration tests for constraints, locks, isolation, and unique indexes.
- Run `alembic check`, complete backend tests, OpenAPI export, frontend type generation, and frontend
  checks as affected.
- Have another member review the downgrade and the business/data invariants.

See [integration and testing](INTEGRATION_AND_TESTING.md) and
[CONTRIBUTING.md](../../CONTRIBUTING.md).
