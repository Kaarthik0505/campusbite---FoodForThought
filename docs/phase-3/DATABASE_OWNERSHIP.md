# Phase 3 database ownership and change control

The database has eleven SQLAlchemy tables. This document distinguishes **feature data ownership**
(who may implement a reviewed endpoint that reads/writes rows) from **schema ownership** (who may
change shared models or migrations). Feature ownership never grants permission to edit shared
models unilaterally.

The source of truth is `backend/app/models/` plus Alembic revisions
`1974890c3e40` and `6d37725dbbfa`. The diagram is in
[`docs/database/ER_DIAGRAM.md`](../database/ER_DIAGRAM.md).

## Table responsibilities

| Table | Purpose and relationships | Feature data owner / readers | Important constraints and coordination |
|---|---|---|---|
| `campuses` | Campus name/code, active state, pickup-point name; parents of restaurants, students, slots, and orders | Shared seed/platform data; Member 1 reads campus context; Member 3 reads operational summaries | `code` unique; no campus administration endpoint exists; campus changes are shared |
| `users` | Auth identity, password hash, role, nullable `campus_id` and `restaurant_id`; linked to slots, participation, orders, pickup verification | Shared auth owns writes; each member reads only the needed authenticated identity; Member 3 is `verified_by` | Email normalized lowercase with unique `lower(email)` index; do not expose hash; auth/role/ownership changes require shared review |
| `restaurants` | Belongs to a campus; has menu items, users, slots, orders, and delivery batches | Shared data steward; Member 1 reads active campus restaurants; Member 2 operates only its assigned restaurant; Member 3 reads operational context | Unique `(campus_id, name)`; non-negative `base_delivery_fee`; no restaurant CRUD endpoint exists |
| `menu_items` | Belongs to restaurant; referenced by order items | Member 1 reads available items and submits selected IDs/quantities; Member 2 may read for preparation | Non-negative `price`; no category attribute/table and no menu-management endpoint |
| `slots` | Belongs to one campus/restaurant and creator; parent to participants/orders; one batch | Member 1 creates and manages participation lifecycle; Member 2 reads restaurant slot context; Member 3 reads operational context | Duration 30-60; `starts_at < expires_at`; unique `(id,campus_id,restaurant_id)` supports consistency FKs; one delivery batch per slot |
| `slot_participants` | Join/leave history connecting user and slot | Member 1 owns join/leave behavior; Member 2 may read aggregate counts; Member 3 may read counts for operations | Partial unique index permits one active row per `(slot_id,user_id)` where `left_at IS NULL`; no contact details in broad event payloads |
| `orders` | One student's order in a slot, with campus/restaurant, status/payment status and totals; parent to items and pickup | Member 1 creates and reads own; Member 2 reads orders attached to its batch; Member 3 updates delivery/collection lifecycle with reviewed service | Composite FK enforces slot/campus/restaurant match; partial unique index allows one non-cancelled order per student/slot; `total_amount = items_subtotal + delivery_share`; all totals non-negative |
| `order_items` | Individual menu item, quantity, and price snapshot for one order | Member 1 creates line items; Member 2 reads and aggregates kitchen quantities; Member 3 only reads what a delivery/pickup workflow needs | Quantity > 0; unit price/line total non-negative; never combine order identity or overwrite historical item price |
| `delivery_batches` | One consolidated batch for a slot, campus and restaurant; parent to one assignment | Shared batch finalization creates the row; Member 2 handles restaurant statuses; Member 3 handles dispatch/arrival; Member 1 follows its orders | Unique slot; composite FK enforces slot/campus/restaurant match; non-negative `total_delivery_charge`; exact status transition ownership must be agreed |
| `delivery_assignments` | Simulated partner fields, status, and assignment/dispatched/arrival timestamps; belongs to one batch | Member 3 creates/updates assignment; Members 1 and 2 read only relevant status | Unique `batch_id`; partner name/phone are nullable; no external partner integration and no delivery SLA field |
| `pickup_records` | One order's OTP/QR, collection state/time, and verifying user | Member 3 verifies and completes collection; Member 1 reads only its own credential after availability; Member 2 may read completion status, never credential | Unique `order_id` and `qr_token`; do not include OTP/QR in broad API responses, logs, or WebSocket events; creation service is not implemented |

### Relationships in plain language

- One campus has many restaurants, student accounts, slots, and orders.
- One restaurant has many menu items, slots, orders, and batches; restaurant users are associated
  with their assigned restaurant.
- A slot belongs to exactly one campus and restaurant, and many students can have participation
  history in it.
- Each student's `Order` remains separate. It has many `OrderItem` rows, each referencing a menu
  item and preserving its price at order time.
- A slot can produce at most one `DeliveryBatch`. The batch groups delivery, not order identity.
- A batch has at most one `DeliveryAssignment`. Each order has at most one `PickupRecord`.
- `payment_status` is a field on `orders`; there is no separate payment table or payment ledger.

## Cross-cutting database invariants

- Money uses `Numeric(10, 2)` in PostgreSQL and `Decimal` in Python. Never use binary floating
  point for persisted currency or fee allocation.
- Student order totals remain item subtotal plus that order's delivery share. A batch's fee must
  equal the sum of its eligible order shares exactly.
- Orders are not merged when a batch is finalized. Menu items and simulated payment state remain
  attributable to the individual order.
- Orders and batches must match the campus and restaurant of their slot.
- Case-insensitive duplicate user emails are rejected.
- Existing checks cover non-negative menu prices, restaurant fees, order totals, and delivery batch
  charges; quantity must be positive.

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
| `orders` | A/R student create/read/cancel | R/read for own restaurant batch | R delivery/pickup state | C/invariant owner |
| `order_items` | A/R creation | R/read/aggregate | C/read | C/invariant owner |
| `delivery_batches` | C/trigger coordination | A/R accept/preparation | A/R delivery steps | A/R finalization/transaction boundary |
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
6. Review both upgrade and downgrade. Test upgrade, downgrade, and re-upgrade in a disposable
   PostgreSQL database/schema; never downgrade the persistent development database for a check.
7. Prefer existing relationships, constraints, and services. Do not duplicate domain logic.
8. Keep student orders, order items, simulated payment state, delivery batch, assignment, and pickup
   state properly attributable; never flatten orders into a batch total.
9. Keep model, schema, API contract, OpenAPI, generated TypeScript, services, and tests consistent.
10. Do not add a menu category, capacity, payment ledger, rejection reason, delay state, or ownership
    field without agreement and a migration plan.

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
