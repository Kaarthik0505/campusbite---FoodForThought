# Member 2: restaurant dashboard guide

> **Status: implemented.** The restaurant overview, batch queue, batch detail, accept/reject,
> preparation, and ready flows described below are implemented. Decisions taken in the absence of a
> team agreement: queue items may be `CREATED` or `SUBMITTED`; rejection maps to `CANCELLED` and
> cancels the batch's orders; rejection reasons are accepted but not persisted (no column exists);
> preparation is a single `PREPARING` transition (no finer-grained model); restaurant events
> (`restaurant.batch_accepted`, `restaurant.preparation_updated`, `batch.ready`, plus `batch.updated`)
> are published to the `batch`, `restaurant`, and `campus` rooms after commit. Open items still
> pending team agreement: who transitions `CREATED` to `SUBMITTED`, refund handling on rejection,
> and persisting rejection reasons.

Member 2 owns the restaurant-side batch queue and preparation workflow. All work described here is
proposed Phase 3 work and is **NOT IMPLEMENTED** unless called out as existing.

## 1. What is already built?

- Login, `/auth/me`, the `RESTAURANT` role, and the role-protected placeholder route exist.
- The placeholder is [`frontend/app/(restaurant)/restaurant/dashboard/page.tsx`](../../frontend/app/(restaurant)/restaurant/dashboard/page.tsx).
- A restaurant user is associated with a `restaurant_id`. `DeliveryBatch`, `Order`,
  `OrderItem`, `MenuItem`, and their relationships exist.
- `BatchStatus` includes `CREATED`, `SUBMITTED`, `ACCEPTED`, `PREPARING`, `READY`, `ASSIGNED`,
  `DISPATCHED`, `ARRIVED`, `COMPLETED`, and `CANCELLED`.
- `finalize_batch` creates the batch and applies delivery shares, but no route exposes batch data.
- No restaurant dashboard, batch API, accept/reject API, menu management API, or preparation API
  exists. There is no `REJECTED` status or rejection-reason column.

Read [API ownership](API_OWNERSHIP.md),
[database ownership](DATABASE_OWNERSHIP.md), and
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md) before coding.

## 2. Build in this order

### A. Restaurant authentication and isolation

Reuse the login and `RoleGuard` foundation. Require `Role.RESTAURANT` on every backend route, then
derive the restaurant id from the authenticated user's `restaurant_id`. Never accept an arbitrary
restaurant owner id from a browser query/body as permission to read or mutate.

If the restaurant account is missing its restaurant association, reject the request with an explicit
authorization/configuration error; do not silently return an empty queue.

### B. Dashboard summary and incoming queue

Proposed endpoints include an assigned-restaurant overview and a paginated/filterable batch queue.
Each query must constrain `DeliveryBatch.restaurant_id` to the authenticated restaurant. Support
only statuses that the team agrees are queue states.

The frontend dashboard should show restaurant identity, queue counts, and pending decisions. Do not
invent analytics metrics that are not backed by data.

### C. Batch detail and preparation quantities

Batch detail can use the existing relationships:

`DeliveryBatch -> Slot -> Orders -> OrderItems -> MenuItem`

Aggregate `OrderItem.quantity` by menu item for kitchen preparation, while preserving the original
order identities and per-order item details when appropriate. `OrderItem.unit_price` is the stored
price snapshot; do not silently reprice an existing order from a current menu price.

There is no restaurant/menu category model and no `OrderRead` item list schema. Build the batch
response schema explicitly and agree what student details are visible. A restaurant needs
preparation quantities, not student passwords, payment credentials, or pickup OTP/QR values.

### D. Accept, reject, prepare, and mark ready

The proposed contract has accept, reject, preparation update, and ready actions. Before implementing:

- Agree which initial status appears in the queue. `finalize_batch` currently creates `CREATED`,
  while the API plan describes a submitted queue. Decide where `SUBMITTED` is set.
- Accept only a batch assigned to this restaurant and in the agreed eligible state.
- `BatchStatus` has no `REJECTED`; decide whether rejection transitions to `CANCELLED` or requires
  a coordinated enum/schema change.
- There is no column for rejection reason. Do not imply the reason is persisted until the schema
  contract is changed.
- The existing lifecycle has `ACCEPTED`, `PREPARING`, and `READY`; there is no finer-grained
  preparation-progress model. Keep the first implementation to supported states unless the team
  approves more.
- Make repeated accept/reject/ready actions safe and return a clear conflict for invalid transitions.
  Agree whether an HTTP idempotency key is needed; no idempotency store exists today.

The restaurant may update only its own batch. Every transition should update the batch and relevant
order states transactionally as specified by the agreed contract.

### E. Dashboard updates

Reuse `frontend/services/websocket/client.ts`; subscribe to authorized restaurant/batch/slot rooms
and consume slot changes, new batch notifications, and preparation/batch events. A WebSocket
notification should trigger a refetch of the authoritative batch list/detail. It must not be used as
the only record of a status transition.

## 3. Proposed frontend workspace

Existing route:

- `frontend/app/(restaurant)/restaurant/dashboard/page.tsx` (placeholder to replace with the
  dashboard after APIs are agreed)

Suggested future routes:

- `frontend/app/(restaurant)/restaurant/batches/page.tsx`
- `frontend/app/(restaurant)/restaurant/batches/[batchId]/page.tsx`

Suggested components under `frontend/components/restaurant/`:

- `RestaurantSummary`: restaurant identity and agreed queue metrics.
- `BatchQueue`: status-filtered list.
- `BatchCard`: slot timing, item count, and decision state.
- `BatchDetail`: orders and grouped preparation quantities.
- `BatchDecisionActions`: accept/reject with pending/error/conflict states.
- `PreparationStatusControl`: agreed batch transitions to preparing/ready.

Use common `WorkspaceShell`, `BackendHealthBadge`, `LoadingState`, `ErrorState`, and `EmptyState`.
Avoid copying these into the restaurant directory.

## 4. Proposed backend ownership

Member 2 owns the restaurant routes in [API ownership](API_OWNERSHIP.md): overview, incoming
batches, batch detail, accept/reject, preparation status, and mark-ready. All are **NOT IMPLEMENTED**.
Suggested route/schema modules are new files under `backend/app/api/v1/endpoints/` and
`backend/app/schemas/`; no restaurant endpoint/schema file exists yet. Router registration is shared
and must be coordinated.

Use the database's `restaurant_id` ownership on every query and recheck it inside the same
transaction as each mutation. Suggested service operations can live in a new
`backend/app/services/restaurant_batch_service.py`; reuse the shared models and avoid adding duplicate
status logic to route functions.

Do not add menu edit endpoints by assumption: the current team scope asks Member 1 to read menus,
and there is no menu-management contract. Agree a separate owner if restaurant menu administration
is required.

## 5. WebSocket work

Member 2 publishes `restaurant.batch_accepted`, `restaurant.preparation_updated`, and `batch.ready`
after successful database commits; `batch.updated` may also be emitted for the same state changes
according to the shared contract. Consume relevant `slot.*`, `batch.created`, and `batch.updated`
events. Exact room scopes and consumer sets are in
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).

Do not send restaurant contact data or pickup credentials in shared events. Do not build another
connection manager or publish before the transaction commits.

## 6. Tests

Backend tests should cover:

- Non-restaurant role is forbidden.
- Restaurant A cannot list, read, accept, reject, or update Restaurant B's batch.
- Only agreed source statuses can transition to accepted/rejected/preparing/ready.
- Duplicate and concurrent decisions do not create an invalid transition.
- Preparation aggregation is correct while each student's order remains distinct.
- Rejection and payment/order effects match the team-approved rules.
- Event payload and recipient rooms are correct and emitted only after commit.

Frontend tests should cover queue loading/empty/error states, filters, decision confirmation,
mutation errors, and event-triggered refresh. Include PostgreSQL integration tests for transaction
and ownership behavior.

## 7. Coordinate with the team

- Member 1 owns discovery and order creation. Agree with Member 1 what order and student data the
  restaurant can see.
- Member 1/shared backend owns student-side slot/order creation; agree the finalization trigger,
  delivery-fee source, and when a `CREATED` batch becomes `SUBMITTED`.
- Member 3 depends on the ready status and batch detail; agree exactly when Member 3 can assign a
  delivery.
- Coordinate all enum, model, schema, API router, and WebSocket contract changes with affected
  owners and the technical lead.

## 8. Completion criteria

- A restaurant user sees only its own queue and detail.
- Eligible batches can transition through the agreed acceptance/preparation states exactly once.
- Kitchen quantities are calculated from stored order items without combining student orders.
- Rejection behavior is defined and persisted according to the agreed schema.
- Tests cover role/ownership isolation, transitions, transaction behavior, and WebSocket updates.
- OpenAPI, generated types, and contracts reflect the reviewed routes.
