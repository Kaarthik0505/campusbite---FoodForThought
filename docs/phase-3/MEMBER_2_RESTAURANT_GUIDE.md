# Member 2: restaurant dashboard guide

> **Status: implemented.** The restaurant overview, submitted-batch queue, batch detail,
> acknowledgement, preparation, and ready flows described below are implemented and aligned with the
> [Business Rules](BUSINESS_RULES.md): only `SUBMITTED` batches appear in the queue and can be
> acknowledged; restaurants cannot reject finalized batches (no reject action exists); batch details
> and preparation quantities come only from persisted `orders.batch_id` membership. Preparation is a
> single `PREPARING` transition (no finer-grained model); restaurant events
> (`restaurant.batch_accepted`, `restaurant.preparation_updated`, `batch.ready`, plus `batch.updated`)
> are published to the `batch`, `restaurant`, and `campus` rooms after commit.

Member 2 owns the restaurant-side batch queue and preparation workflow. The Batch 3C shared backend
now provides submitted batches and immutable `orders.batch_id` membership.
The [Business Rules](BUSINESS_RULES.md) are authoritative: a restaurant acknowledges valid submitted
batches and cannot reject finalized batches.
The [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) defines finalized member
queries, `batch.created`, and the `READY`-to-operations handoff.

## 1. What is already built?

- Login, `/auth/me`, the `RESTAURANT` role, and the role-protected placeholder route exist.
- The placeholder is [`frontend/app/(restaurant)/restaurant/dashboard/page.tsx`](../../frontend/app/(restaurant)/restaurant/dashboard/page.tsx).
- A restaurant user is associated with a `restaurant_id`. `DeliveryBatch`, `Order`,
  `OrderItem`, `MenuItem`, and their relationships exist.
- `BatchStatus` includes `CREATED`, `SUBMITTED`, `ACCEPTED`, `PREPARING`, `READY`, `ASSIGNED`,
  `DISPATCHED`, `ARRIVED`, `COMPLETED`, and `CANCELLED`.
- Batch 3A implements server-priced individual orders, Batch 3B adds payment attempt history, and
  Batch 3C persists finalized membership through nullable `orders.batch_id`. The repository
  migration head is `h7b3c9d1e4f6`; the shared development database revision is not asserted here.
  Member 2 must query only `orders.batch_id` members.
- Batch 3B records individual simulated payment/refund attempts. Only non-cancelled orders with
  `payment_status=PAID` are eligible for finalization; pending/failed attempts, refunded orders, and
  cancelled orders are not. Member 2 does not initiate or modify payment attempts.
- Payment/refund attempt history is append-only. Idempotency keys and fingerprints are managed by
  Member 1's API; Member 2 must not read or modify keys, fingerprints, or attempt outcomes. A paid,
  non-cancelled order is eligible only after its successful payment; refunded/cancelled orders are
  excluded. New keys are globally unique; pre-existing scoped duplicate keys remain preserved for
  Member 1's exact legacy replay and are not an operations concern.
- No restaurant dashboard, batch API, acknowledgement API, menu management API, or preparation API
  exists. No restaurant rejection workflow is part of the business rules.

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

Batch detail uses the persisted order membership:

`DeliveryBatch -> Orders (orders.batch_id) -> OrderItems -> MenuItem`

Aggregate `OrderItem.quantity` by menu item for kitchen preparation, while preserving the original
order identities and per-order item details when appropriate. `OrderItem` name and price fields are
immutable snapshots; do not silently reprice or rename an existing order item from the current menu.
Never use every order sharing the batch's slot as the batch membership.

There is no restaurant/menu category model and no `OrderRead` item list schema. Build the batch
response schema explicitly and agree what student details are visible. A restaurant needs
preparation quantities, not student passwords, payment credentials, or pickup OTP/QR values.

### D. Acknowledge, prepare, and mark ready

The restaurant workflow has acknowledgement, preparation update, and ready actions. Before implementing:

- Only `SUBMITTED` batches are actionable in the restaurant queue. `CREATED` is finalized but not
  yet available; Member 1 owns making it `SUBMITTED` and publishing `batch.created` after the
  finalization transaction commits.
- Acknowledge only a batch assigned to this restaurant and in `SUBMITTED`. Acknowledgement is not
  a discretionary approval.
- Query only the permanent `orders.batch_id` membership recorded for the batch. Never infer
  membership by selecting every order with the batch's `slot_id`.
- The existing lifecycle has `ACCEPTED`, `PREPARING`, and `READY`; there is no finer-grained
  preparation-progress model. Keep the first implementation to supported states unless the team
  approves more.
- Make repeated acknowledgement/preparation/ready actions safe and return a clear conflict for invalid transitions.
  Agree whether an HTTP idempotency key is needed; no idempotency store exists today.
- `READY` means food is packed and ready for the delivery partner to collect at the restaurant.
  It does not mean delivery has arrived at the campus pickup point.

The restaurant may update only its own batch. Every transition should update the batch and relevant
order states transactionally as specified by the agreed contract. `READY` means packed and ready for
partner collection at the restaurant, and is the handoff point at which Member 3 may assign a
delivery partner; it does not mean the delivery arrived at campus.

A batch with no remaining paid, non-cancelled order items that are available to prepare is
non-actionable. Keep its existing lifecycle status, show the reason in the queue and detail, and
reject acknowledgement, preparation, and ready actions with a conflict response. Do not introduce a
new batch status or count the batch as a pending decision. A mixed batch remains actionable while
at least one such item remains.

### Item-level rejection and refund integration

Restaurants may reject individual unavailable items with a mandatory persisted reason; whole-batch
rejection remains prohibited. Member 2 owns rejection authorization/validation, reason and item
status persistence, restaurant UI, and student notification integration. Member 1 owns all refund
calculation and payment accounting. Do not write `PaymentAttempt` rows or change `Order.payment_status`
directly.

After acquiring the slot → order locks and staging the rejection status/reason in the same SQLAlchemy
`Session`, call Member 1's internal
`refund_rejected_items(db, *, request, simulator=None, now=None) -> ItemRefundAction`. Use
`RejectedItemsRefundRequest` from `app.services.payment_service` with:

- `order_id`, `original_payment_attempt_id`, and the authenticated `restaurant_user_id`.
- `rejected_item_ids`: exactly the item IDs in this rejection operation; keep this tuple unchanged
  for retries of that operation.
- `all_rejected_item_ids`: every item currently rejected in this order, including this operation's
  items, read from persisted rejection state in the same transaction.
- A new globally unique `idempotency_key` UUID for each operation/retry.

The service commits the staged rejection and reason atomically with the refund attempt and immutable
item allocations. If the simulated refund fails, the item rejection and append-only `FAILED` refund
attempt are still committed; the order remains active/`PAID`, and retry with a new key. A successful
partial refund keeps delivery/platform fees unchanged and leaves other items active. If all items are
rejected, the service refunds the remaining original payment balance (including fees) and only on
success sets the order `CANCELLED` / `REFUNDED`. Preserve original order and payment history.
Use `allocations` and `attempt` from `ItemRefundAction`; do not recalculate amounts in the restaurant
service.

The full input/result types, status-code errors, lock order, transaction semantics, allocation
rounding, and idempotency fingerprint are authoritative in the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md). The payment service emits no
event. Notify the student only after its successful commit. There is currently no
item-refund-specific event type/payload in the event registry, so coordinate the required student
notification event and authorized order-room scope with the shared event owners before implementing
that part; do not broadcast refund details to restaurant/campus rooms.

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
- `BatchDecisionActions`: acknowledge with pending/error/conflict states.
- `PreparationStatusControl`: agreed batch transitions to preparing/ready.

Use common `WorkspaceShell`, `BackendHealthBadge`, `LoadingState`, `ErrorState`, and `EmptyState`.
Avoid copying these into the restaurant directory.

## 4. Proposed backend ownership

Member 2 owns the restaurant routes in [API ownership](API_OWNERSHIP.md): overview, submitted-batch
queue, batch detail, acknowledgement, preparation status, and mark-ready. All are **NOT IMPLEMENTED**.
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

Member 2 publishes `restaurant.batch_accepted` (an acknowledgement),
`restaurant.preparation_updated`, and `batch.ready` after successful database commits; publish
`batch.updated` where agreed. Member 1 owns `batch.created` after finalization and submission commit.
Consume `batch.created` to refresh the restaurant queue and refetch authoritative API state.
Exact payloads, room scopes, and consumer sets are in
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).

Do not send restaurant contact data or pickup credentials in shared events. Do not build another
connection manager or publish before the transaction commits.

## 6. Tests

Backend tests should cover:

- Non-restaurant role is forbidden.
- Restaurant A cannot list, read, acknowledge, or update Restaurant B's batch.
- Only agreed source statuses can transition to acknowledged/preparing/ready.
- Duplicate and concurrent transitions do not create an invalid state.
- Preparation aggregation is correct while each student's order remains distinct.
- Counts and preparation aggregation include only permanent finalized batch members, including tests
  that unpaid, failed, pending, paid-after-closure, and cancelled orders are excluded.
- Event payload and recipient rooms are correct and emitted only after commit.

Frontend tests should cover queue loading/empty/error states, filters, decision confirmation,
mutation errors, and event-triggered refresh. Include PostgreSQL integration tests for transaction
and ownership behavior.

## 7. Coordinate with the team

- Member 1 owns discovery and order creation. Agree with Member 1 what order and student data the
  restaurant can see.
- Member 1 owns Batch 3A individual orders, Batch 3B payment/cancellation, and Batch 3C slot-close
  finalization, permanent membership, reward eligibility/integration, and `batch.created`. Orders
  contain their full per-order restaurant delivery fee and configured platform fee; do not allocate
  `DeliveryBatch.total_delivery_charge` across members.
- Member 3 may assign only after `READY`; this is readiness at the restaurant, not campus arrival.
- Coordinate all enum, model, schema, API router, and WebSocket contract changes with affected
  owners and the technical lead.

## 8. Completion criteria

- A restaurant user sees only its own queue and detail.
- Only submitted batches can be acknowledged and transition through preparation to restaurant-ready.
- Kitchen quantities are calculated from stored order items without combining student orders.
- Restaurant queries and kitchen quantities use permanent batch membership, not slot-wide order queries.
- Tests cover role/ownership isolation, transitions, transaction behavior, and WebSocket updates.
- OpenAPI, generated types, and contracts reflect the reviewed routes.

## 9. Branch, shared files, and known corrections

Work on the team-approved restaurant feature branch based on `main`; `main` is the sole integration
branch. Do not create or use `develop`. Member 2 owns the restaurant dashboard route group
and restaurant endpoint/service modules: batch list/detail, acknowledgement, preparation, and READY.
Consume Member 1's `batch.created`; publish restaurant acknowledgement/preparation/readiness events
after commit. Reuse the existing `api/client.ts`, auth store, `RoleGuard`, common workspace
components, and ticketed WebSocket client. Test role/restaurant isolation, permanent membership
reads, state transitions, transaction rollback, event payloads/scopes, and refresh after reconnect.

### Known corrections before integration

The prior Member 2 branch audit identified these required corrections. Preserve valid dashboard work,
but do not treat the branch as merge-ready without reviewing and verifying each item:

1. Remove batch rejection endpoints, UI actions, schemas, service transitions, and rejection events.
2. Read and aggregate only permanently finalized batch members; never query all orders by slot ID.
   The required relationship is a coordinated migration and must not be independently invented.
3. Keep `READY` as packed and available for collection at the restaurant, not campus arrival. Member
   3 owns assignment and delivery after this handoff.
4. Reconcile route names, response schemas, event payloads, and publisher/consumer ownership with
   the shared API and WebSocket contracts.

Do not independently modify shared models, Alembic revisions, shared schemas, router registration,
WebSocket definitions/authorization, common frontend components, API/OpenAPI/generated types, or
the shared fee/payment contract. Agree the shape with Members 1/3 and the shared backend owner,
assign one migration author, and submit coordinated changes for review.
