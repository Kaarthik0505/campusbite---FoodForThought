# Member 3: operations dashboard guide

Member 3 owns the operations view, simulated delivery assignment/dispatch/arrival, and pickup
<<<<<<< HEAD
verification. The operations overview, batch reads, READY-gated assignment, dispatch, arrival,
in-transit progress, pickup verification, and post-commit event publication are implemented.
Permanent batch membership, credential creation, batch completion, and order-status propagation
remain dependent on shared data and lifecycle decisions.
=======
verification. Batch 3C now provides submitted batches and immutable `orders.batch_id` membership;
operations APIs and UI remain **NOT IMPLEMENTED** unless called out as existing.
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665
Follow the [authoritative Business Rules](BUSINESS_RULES.md): operations receives only submitted,
permanently finalized batches that the restaurant has marked `READY`.
Use the [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) for finalized membership,
the `READY` handoff, and event boundaries.

## 1. What is already built?

- Operations login and role protection are available through the existing auth APIs.
- `GET /api/v1/operations/health` is an operations-role health check only; it is not a dashboard API.
- The operations page is
  [`frontend/app/(operations)/operations/dashboard/page.tsx`](../../frontend/app/(operations)/operations/dashboard/page.tsx).
- Existing models are `DeliveryBatch`, `DeliveryAssignment`, `Order`, `PickupRecord`, and `Campus`.
<<<<<<< HEAD
- Batch 3A introduces per-order fees and item snapshots; apply its development database migration
  before using the updated model against PostgreSQL. Batch 3C must persist exact batch membership
  before operations queries consume batches.
=======
- Batch 3A introduces per-order fees and item snapshots, Batch 3B adds payment attempt history, and
  Batch 3C persists exact membership in nullable `orders.batch_id`. The repository migration head is
  `h7b3c9d1e4f6`; the shared development database revision is not asserted here. Operations queries
  must consume only this permanent membership.
- Batch 3B persists individual simulated payment/refund attempts. Only non-cancelled orders with
  `payment_status=PAID` qualify for Batch 3C; pending/failed payment attempts, refunded orders, and
  cancelled orders remain ineligible. Operations does not initiate or mutate payment attempts.
- Payment/refund history is append-only and owned by Member 1. Operations must not alter payment
  attempts, idempotency keys, or fingerprints; only successfully paid, non-cancelled orders are
  eligible for future Batch 3C membership. New idempotency keys are globally unique; historical
  scoped collisions remain preserved for exact replay through Member 1's API.
>>>>>>> 3e886d1b61200c66f8e083713da35da0a749d665
- `AssignmentStatus` covers `UNASSIGNED`, `ASSIGNED`, `PICKED_UP`, `IN_TRANSIT`, `ARRIVED`, and
  `COMPLETED`. `BatchStatus` and `OrderStatus` also include delivery/arrival/collection states.
- `verify_pickup` validates exactly one OTP/QR against the specified order, requires both order and
  batch to have arrived, locks the rows, rejects repeat collection, and marks that order collected.
- Pickup credential creation and owner-only retrieval are not implemented.

Operations users currently have no campus association, and the WebSocket implementation permits
operations subscriptions to any existing entity. Do not assume a campus-scoped operations role
without an approved auth/schema change.

See [API ownership](API_OWNERSHIP.md),
[database ownership](DATABASE_OWNERSHIP.md), and
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).

## 2. Build in this order

### A. Authentication and access boundary

Require `Role.OPERATIONS` on every operations API route. The frontend `RoleGuard` is only a
navigation safeguard. Current operations accounts are global, not assigned to a campus; dashboard
filters may help staff view data but must not be described as an authorization boundary.

### B. Operations summary and queues

Build a summary from existing batches, assignments, orders, and campuses. Add an active batch list
with status filters so operations can find batches ready for assignment, dispatched batches, and
arrivals. Do not invent counts or statuses not represented in the database.

The operations overview and batch read routes are implemented; they use persisted batch records and
an optional persisted-status filter. Batch reads include assignment status without partner contact
details. Assignment is allowed only after `READY`.

### C. Simulated delivery assignment

Use `DeliveryAssignment` to persist a simulated partner name/phone, assignment status, and
timestamps. There is no external delivery partner integration. `DeliveryAssignmentUpdate` contains
`partner_name` and `partner_phone` and is used by the assignment route.

Assign only a restaurant-ready (`READY`) batch. `READY` means packed and awaiting delivery-partner
collection at the restaurant; it does not mean arrival at the campus pickup point. Ensure one
assignment per batch (the database has a unique `batch_id`). Decide whether an
`UNASSIGNED` row is created when a batch is finalized or a row is created when assigned; both are
representable by the model, but the code does not currently define the workflow.

### D. Dispatch and arrival

Dispatch records `PICKED_UP`; operations can then move the assignment to `IN_TRANSIT` through the
assignment-status endpoint. Only allow `READY` → `ASSIGNED` → `DISPATCHED` → `ARRIVED` →
`COMPLETED` in the agreed order. Update the assignment, batch, and only the individual orders permanently assigned through
`orders.batch_id` in one database transaction. Do not advance other orders merely because they share
the slot. Do not allow direct client-supplied
timestamps or statuses to skip transitions unless the contract explicitly allows it.

`DeliveryAssignment` stores assigned/dispatched/arrived timestamps; it has no delay/SLA state.
`BatchStatus` and `OrderStatus` each track lifecycle independently, so agree which records are
updated at each action and enforce consistency.

### E. Pickup verification and completion

Use the existing `verify_pickup` service. Verification must use the exact `order_id`; a credential
from one order must never collect another. The service requires order and batch status `ARRIVED`,
requires exactly one of `otp_code` or `qr_token`, compares securely, and changes only that order's
pickup record/order state.

The operations verification route takes `order_id` from the path and accepts exactly one of
`otp_code` or `qr_token` in the body. It delegates verification to the existing secure service.
Do not log OTPs/QR tokens. Add an attempt/rate-limit policy only through an agreed design; no such
mechanism exists today.

Pickup credential creation is not implemented. Coordinate with Member 1/shared backend on when it
is generated and how an authenticated student reads only their own credential after arrival.
Never put credentials in the `pickup.available` event.
`COMPLETED` is reached only after the required individual pickup verifications are complete; agree
the transactional rule for determining that every batch member has been collected.

## 3. Frontend workspace

Existing route:

- `frontend/app/(operations)/operations/dashboard/page.tsx` (implemented overview, status filter,
  assignment, dispatch, in-transit progress, arrival, and pickup verification)

Suggested future routes:

- `frontend/app/(operations)/operations/batches/page.tsx`
- `frontend/app/(operations)/operations/deliveries/page.tsx`
- `frontend/app/(operations)/operations/pickups/page.tsx`

Suggested components under `frontend/components/operations/`:

- `OperationsSummary`: agreed global queue counts.
- `ActiveBatchQueue`: batches filtered by state.
- `DeliveryAssignmentForm`: simulated partner details and validation.
- `DeliveryProgress`: assignment/dispatch/arrival status and timestamps.
- `PickupVerificationForm`: one credential input, errors, and completion result.
- `PickupQueue`: arrived orders awaiting collection, without exposing other students' credentials.

Reuse the common workspace shell, states, API client, and typed WebSocket hook.

## 4. Backend ownership and remaining integration

Member 3 owns the operations overview, active-batch listing, delivery assignment/dispatch/arrival,
in-transit progress, and order pickup verification endpoints in [API ownership](API_OWNERSHIP.md).
These routes are implemented in the operations router. Coordinated order status propagation and
completion after all required pickups remain outstanding until permanent batch membership is
available.

The service is in `backend/app/services/operations_service.py`; routes and request/read schemas are
in `backend/app/api/v1/endpoints/operations.py` and `backend/app/schemas/`. The pickup route uses a
path-specific credential request to avoid duplicating `order_id` in the URL and body.

## 5. WebSocket work

Member 1 owns `batch.created`; Member 2 publishes restaurant acknowledgement/preparation/readiness
events. Member 3 consumes `batch.created` as needed and consumes `batch.ready` for assignment
handoff. Member 3 publishes `delivery.assigned`, `delivery.dispatched`, `delivery.arrived`,
`pickup.available`, and `pickup.completed` after their state transactions commit. Emit
`batch.updated` where agreed. Consume the relevant submitted/ready `batch.*` and restaurant events.

Use batch/campus/restaurant/order rooms only where subscription authorization allows. Events must
contain minimal non-secret state; `pickup.available` is a notification, not a credential delivery.
See [WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).

## 6. Tests

Backend tests should cover:

- Student/restaurant users are denied all operations writes.
- Operations can access only existing records; missing IDs are handled explicitly.
- Assignment is refused until the batch is `READY`; invalid dispatch, progress, or arrival
  transitions do not partially update related rows.
- Duplicate assignment is prevented.
- Only one credential is accepted; a credential for another order is rejected.
- Pickup before arrival, already-collected pickup, and cross-order OTP/QR fail without mutation.
- Every successful transition updates batch/assignment/order consistently and publishes after commit.
- `READY` remains distinct from `ARRIVED`, and `COMPLETED` follows the agreed all-orders pickup rule.
- Simulation never calls a real partner/provider.

Frontend tests should cover authorized role navigation, filtered queues, assignment form validation,
progress states, invalid credential errors, and live refresh. Run transaction/locking tests against
PostgreSQL.

## 7. Coordinate with the team

- Member 2 owns restaurant readiness; agree the exact batch status that makes a batch assignable.
- Member 1 owns student order display and Batch 3C membership. Delivery/arrival/pickup updates must
  operate only on persisted batch members; agree order status propagation and credential retrieval.
- Shared backend must confirm that `batch` and `order` events target only permitted recipients.
- Agree global operations scope vs future campus-scoped operations before changing `User`.
- Coordinate all model, schema, router, migration, and event changes.

## 8. Completion criteria

- Operations can view the agreed batch/delivery queues and perform only valid simulated transitions.
- Delivery is represented by the existing batch/assignment/order tables with transactional updates.
- Pickup verifies one order-specific credential after arrival and cannot be replayed.
- Role checks, state transitions, failed transactions, and event scopes are tested.
- No external delivery integration or unapproved lifecycle state is introduced.
- OpenAPI, generated types, and contracts match the reviewed implementation.

## 9. Branch and shared-file boundary

Work on the team-approved operations feature branch based on `main`; `main` is the sole integration
branch. Do not create or use `develop`. Member 3 owns the operations route group, operational
queues, simulated assignment/dispatch/arrival, pickup verification, and their post-commit events.
Consume restaurant `batch.ready` and only the authorized batch/campus/order events needed by
operations. Reuse the existing `api/client.ts`, auth store, `RoleGuard`, common workspace components,
and ticketed WebSocket client.

Batch 3A adds individual order fee and item snapshots; Batch 3B adds payment/refund history; Batch
3C establishes immutable `orders.batch_id` membership. Operations may consume only that persisted
membership and must not infer batch contents from `slot_id`.

Do not independently modify shared models, Alembic revisions, shared schemas, router registration,
WebSocket definitions/authorization, common frontend components, API/OpenAPI/generated types, or
the shared pickup/reward/payment contracts. Agree status propagation and schemas with Members 1/2
and the shared backend owner, assign one migration author, and submit coordinated changes for
review. Test READY-gated assignment, valid transitions, ownership, pickup verification, transaction
rollback, event scopes, and PostgreSQL concurrency.
