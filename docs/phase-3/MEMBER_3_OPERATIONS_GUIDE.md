# Member 3: operations dashboard guide

Member 3 owns the operations view, simulated delivery assignment/dispatch/arrival, and pickup
verification. Every feature described here is proposed Phase 3 work and is **NOT IMPLEMENTED**.

## 1. What is already built?

- Operations login and role protection are available through the existing auth APIs.
- `GET /api/v1/operations/health` is an operations-role health check only; it is not a dashboard API.
- The placeholder page is
  [`frontend/app/(operations)/operations/dashboard/page.tsx`](../../frontend/app/(operations)/operations/dashboard/page.tsx).
- Existing models are `DeliveryBatch`, `DeliveryAssignment`, `Order`, `PickupRecord`, and `Campus`.
- `AssignmentStatus` covers `UNASSIGNED`, `ASSIGNED`, `PICKED_UP`, `IN_TRANSIT`, `ARRIVED`, and
  `COMPLETED`. `BatchStatus` and `OrderStatus` also include delivery/arrival/collection states.
- `verify_pickup` validates exactly one OTP/QR against the specified order, requires both order and
  batch to have arrived, locks the rows, rejects repeat collection, and marks that order collected.
- No operations dashboard, delivery assignment/dispatch/arrival HTTP API, pickup credential
  creation, or pickup verification endpoint exists.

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

Proposed routes include an operations overview and batch list. They are **NOT IMPLEMENTED**; see
[API ownership](API_OWNERSHIP.md).

### C. Simulated delivery assignment

Use `DeliveryAssignment` to persist a simulated partner name/phone, assignment status, and
timestamps. There is no external delivery partner integration. `DeliveryAssignmentUpdate` currently
contains `partner_name` and `partner_phone`; no API route uses it.

Ensure one assignment per batch (the database has a unique `batch_id`). Decide whether an
`UNASSIGNED` row is created when a batch is finalized or a row is created when assigned; both are
representable by the model, but the code does not currently define the workflow.

### D. Dispatch and arrival

The assignment enum also has `PICKED_UP` and `IN_TRANSIT`. Operations needs a proposed status-update
action for these simulated progress states, in addition to dispatch and arrival. Only allow
assignment/dispatch/arrival transitions in the agreed order. Update the assignment, batch, and
relevant individual order statuses in one database transaction. Do not allow direct client-supplied
timestamps or statuses to skip transitions unless the contract explicitly allows it.

`DeliveryAssignment` stores assigned/dispatched/arrived timestamps; it has no delay/SLA state.
`BatchStatus` and `OrderStatus` each track lifecycle independently, so agree which records are
updated at each action and enforce consistency.

### E. Pickup verification and completion

Use the existing `verify_pickup` service. Verification must use the exact `order_id`; a credential
from one order must never collect another. The service requires order and batch status `ARRIVED`,
requires exactly one of `otp_code` or `qr_token`, compares securely, and changes only that order's
pickup record/order state.

The current `PickupVerificationRequest` includes `order_id`, `otp_code`, and `qr_token`, but the
proposed path also includes `{order_id}`. Agree whether to create a path-specific request without
the duplicate ID or use a body-only verification route before implementing. Do not log OTPs/QR
tokens. Add a reasonable attempt/rate-limit policy only through an agreed design; no such mechanism
exists today.

Pickup credential creation is not implemented. Coordinate with Member 1/shared backend on when it
is generated and how an authenticated student reads only their own credential after arrival.
Never put credentials in the `pickup.available` event.

## 3. Proposed frontend workspace

Existing route:

- `frontend/app/(operations)/operations/dashboard/page.tsx` (placeholder)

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

## 4. Proposed backend ownership

Member 3 owns the operations overview, active-batch listing, delivery assignment/dispatch/arrival,
and order pickup verification endpoints in [API ownership](API_OWNERSHIP.md). Every route is
**NOT IMPLEMENTED**, except the existing operations health route.

Suggested service code belongs under `backend/app/services/` (for example
`operations_service.py`) and route/schema code under `backend/app/api/v1/endpoints/` and
`backend/app/schemas/`. Existing `DeliveryAssignmentUpdate`, `PickupVerificationRequest`,
`DeliveryAssignmentRead`, and `PickupRecordRead` schemas are available but not wired to API routes.
Coordinate router registration and shared lifecycle transitions.

## 5. WebSocket work

Member 3 publishes `delivery.assigned`, `delivery.dispatched`, `delivery.arrived`,
`pickup.available`, and `pickup.completed` after their state transactions commit. Emit
`batch.updated` where agreed. Consume the relevant `batch.*` and restaurant-ready notifications.

Use batch/campus/restaurant/order rooms only where subscription authorization allows. Events must
contain minimal non-secret state; `pickup.available` is a notification, not a credential delivery.
See [WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).

## 6. Tests

Backend tests should cover:

- Student/restaurant users are denied all operations writes.
- Operations can access only existing records; missing IDs are handled explicitly.
- Invalid assignment, dispatch, or arrival transitions do not partially update related rows.
- Duplicate assignment is prevented.
- Only one credential is accepted; a credential for another order is rejected.
- Pickup before arrival, already-collected pickup, and cross-order OTP/QR fail without mutation.
- Every successful transition updates batch/assignment/order consistently and publishes after commit.
- Simulation never calls a real partner/provider.

Frontend tests should cover authorized role navigation, filtered queues, assignment form validation,
progress states, invalid credential errors, and live refresh. Run transaction/locking tests against
PostgreSQL.

## 7. Coordinate with the team

- Member 2 owns restaurant readiness; agree the exact batch status that makes a batch assignable.
- Member 1 owns student order display; agree order status propagation and credential retrieval.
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
