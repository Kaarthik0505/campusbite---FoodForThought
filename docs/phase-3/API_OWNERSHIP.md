# Phase 3 API ownership

Base prefix: `/api/v1`. This page is the implementation ownership plan. Routes explicitly marked
**IMPLEMENTED** exist in the current source; other feature endpoint rows remain proposed and are not
current Pydantic schemas or server behavior. The last documented read-only development database
revision was `b7d5f3a2c841`; current repository head `h7b3c9d1e4f6` is not assumed applied to it.
Feature owners may begin independent page/component work against the
shared contracts; finalize endpoint details before implementing or consuming the dependent API.

The [Phase 3 Business Rules](BUSINESS_RULES.md) are authoritative for eligibility, batch membership,
state meanings, and feature ownership. Also read the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md). Unimplemented endpoints below
remain proposals; do not treat them as current server behavior.

## Implemented APIs to reuse

| Implemented endpoint | Access | Use |
|---|---|---|
| `GET /api/v1/health` | Public | Backend/database health |
| `POST /api/v1/auth/login` | Public | Returns bearer access token |
| `GET /api/v1/auth/me` | Bearer JWT | Current user, role, campus/restaurant IDs |
| `POST /api/v1/auth/ws-ticket` | Bearer JWT | One-use WebSocket ticket |
| `GET /api/v1/restaurants` | Student role | Platform-wide active restaurant summaries |
| `GET /api/v1/restaurants/{restaurant_id}` | Student role | Active platform-wide restaurant details and student campus/pickup context |
| `GET /api/v1/restaurants/{restaurant_id}/menu` | Student role | Menu items with price and availability state |
| `GET /api/v1/slots` (**IMPLEMENTED**) | Student role | Campus-scoped slot summaries and participant membership |
| `POST /api/v1/slots` (**IMPLEMENTED**) | Student role | Create a campus slot from an active platform restaurant |
| `GET /api/v1/slots/{slot_id}` (**IMPLEMENTED**) | Student role | Campus-owned slot detail |
| `POST /api/v1/slots/{slot_id}/join` (**IMPLEMENTED**) | Student role | Join an active campus slot; duplicate joins return `409` |
| `DELETE /api/v1/slots/{slot_id}/participants/me` (**IMPLEMENTED**) | Student role | Idempotently leave an active campus slot |
| `POST /api/v1/orders` (**BATCH 3A IMPLEMENTED**) | Student role | Create an individually priced order for an active slot participant |
| `GET /api/v1/orders/me` (**BATCH 3A IMPLEMENTED**) | Student role | Paginated, owner-scoped order history |
| `GET /api/v1/orders/{order_id}` (**BATCH 3A IMPLEMENTED**) | Student role | Owner-scoped order detail and immutable item/price/direct-tax snapshots; rejected item refund status comes from linked persisted attempts |
| `POST /api/v1/orders/{order_id}/payments` (**BATCH 3B IMPLEMENTED**) | Student role | Create or idempotently replay a backend-simulated payment attempt; new `Idempotency-Key` values are globally unique and bound to the user/order/type/server amount; valid historical scoped keys remain replayable |
| `GET /api/v1/orders/{order_id}/payments` (**BATCH 3B IMPLEMENTED**) | Student role | Read only the caller's attempt history, including refund kind and original successful payment association |
| `GET /api/v1/orders/{order_id}/payments/summary` (**IMPLEMENTED**) | Student role | Read the caller's original successful charge, cumulative successful refunds, and net paid amount from persisted attempts |
| `POST /api/v1/orders/{order_id}/cancel` (**BATCH 3B IMPLEMENTED**) | Student role | Cancel unpaid order or simulate full refund before cancelling paid order; refund attempt keys use the same global idempotency contract |
| `GET /api/v1/operations/health` | Operations role | Health only, not dashboard data |
| WebSocket `/api/v1/ws?ticket=...` | One-use ticket | Authorized room subscriptions and event delivery |

Use existing auth and do not duplicate login/profile endpoints. The API contract at
[`contracts/api/API_CONTRACT.md`](../../contracts/api/API_CONTRACT.md) contains existing
request/response summaries and earlier proposed route names.

## Student APIs - Member 1

| Endpoint | Role | Request -> response | Validation and dependencies |
|---|---|---|---|
| `GET /api/v1/campuses` | Public or authenticated: decide | Optional active filter -> list of `{id, name, code, pickup_point_name, is_active}` | Return active campuses by default; exposure policy needs agreement |
| `GET /api/v1/restaurants` (**IMPLEMENTED**) | Student | None -> all active platform restaurants with student campus/pickup context, derived description, and available menu count | Campus comes from authenticated user for fulfilment context; missing/inactive campus returns 403 |
| `GET /api/v1/restaurants/{restaurant_id}` (**IMPLEMENTED**) | Student | Positive ID -> active platform restaurant details and student campus/pickup context | Inactive or missing restaurants return 404 |
| `GET /api/v1/restaurants/{restaurant_id}/menu` (**IMPLEMENTED**) | Student | Positive ID -> menu items `{id, restaurant_id, name, description, price, is_available}` | Includes unavailable items with availability state; restaurant must be active |
| `GET /api/v1/slots` (**IMPLEMENTED**) | Student | Optional restaurant/status filters -> campus-owned `SlotRead` summaries | Derive campus from user; server closes expired slots before returning |
| `POST /api/v1/slots` (**IMPLEMENTED**) | Student | `{restaurant_id, duration_minutes?}` -> created `SlotRead` | Duration 30–60/default 45; derive campus, creator, start, and expiry; any active platform restaurant may be selected |
| `GET /api/v1/slots/{slot_id}` (**IMPLEMENTED**) | Student | None -> campus-owned `SlotRead` | Other-campus and missing slots return 404 |
| `POST /api/v1/slots/{slot_id}/join` (**IMPLEMENTED**) | Student | No body -> updated `SlotRead` | Same campus and active slot required; duplicate, closed, expired, or finalized joins return 409 |
| `DELETE /api/v1/slots/{slot_id}/participants/me` (**IMPLEMENTED**) | Student | No body -> updated `SlotRead` | Allowed only while the slot is active; repeated leave is idempotent if no active membership; an uncancelled order must be cancelled/refunded before leaving |
| `POST /api/v1/orders` (**BATCH 3A IMPLEMENTED**) | Student | `{slot_id, items:[{menu_item_id, quantity, special_instructions?}]}` -> order with immutable item, price, and optional instruction snapshots plus fee breakdown | Active participant; available items from slot restaurant; derive user/campus/restaurant/prices server-side; multiple orders per user/slot allowed |
| `GET /api/v1/orders/me` (**BATCH 3A IMPLEMENTED**) | Student | Bounded pagination/status filter -> caller's orders with current permanent batch and delivery statuses plus campus pickup-point name | Derive owner from auth; no cross-user IDs |
| `GET /api/v1/orders/{order_id}` (**BATCH 3A IMPLEMENTED**) | Student | None -> owned order with item, price, optional special-instruction/direct-tax snapshots, fee/charge breakdown, permanent batch/delivery statuses, pickup-point name, and rejected-item refund outcomes | Must belong to caller; use 404 for another user's order; failed/pending attempts are not presented as refunded |
| `POST /api/v1/orders/{order_id}/payments` (**BATCH 3B IMPLEMENTED**) | Student | Required UUID `Idempotency-Key` header; no payment fields -> attempt and current order | Server derives full amount from persisted order; exact key replay returns original result; another user/order/type/amount with same key returns `409`; historical colliding keys replay only in their original order/type scope; new key for retry; active slot and unpaid order required; outcome is controlled by backend simulator |
| `GET /api/v1/orders/{order_id}/payments` (**BATCH 3B IMPLEMENTED**) | Student | None -> caller's attempts, including refund kind and original successful payment attempt ID | Owner-only; never exposes idempotency keys or internal provider details |
| `GET /api/v1/orders/{order_id}/payments/summary` (**IMPLEMENTED**) | Student | None -> `OrderPaymentSummaryRead` with original successful charge, successful refund total, and net paid amount | Owner-only; totals include only successful persisted attempts; failed/pending refunds are excluded |
| `POST /api/v1/orders/{order_id}/cancel` (**BATCH 3B IMPLEMENTED**) | Student | Required UUID `Idempotency-Key` header, no payment fields -> cancellation result and optional refund attempt | Active slot only; refund key shares the global payment keyspace; mismatched reuse returns `409`; paid order becomes cancelled only after successful full refund; failed refund leaves order paid and confirmed |
| `GET /api/v1/orders/{order_id}/pickup` (**IMPLEMENTED**) | Student | None -> `{order_id, otp_code, qr_token}` | Owner-only; returns credentials only while both order and batch are `ARRIVED` and the order is uncollected; another student's order returns 404, unavailable credentials return 409 |

Slot finalization is deliberately not a student HTTP action. The Batch 3C internal finalization
workflow closes expired slots, selects only `CONFIRMED`/`PAID` orders with a successful persisted
payment attempt and no successful full refund, persists exact `orders.batch_id` membership, and makes the
batch available as `SUBMITTED`. It must not wait for post-closure payment, divide delivery charges,
admit late payments, or create a batch when no eligible paid orders exist. Batch 3A implements
server-priced order APIs; Batch 3B implements simulated payment and full-refund cancellation.
Order totals also persist direct item-tax and shared item-charge snapshots, currently zero by
default. Item-level refunds do not add a public endpoint: Member 2 invokes Member 1's internal
`refund_rejected_items` service using the exact request/result contract in the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md).
Member 1 owns reward eligibility from finalized
members; reward tiers and values remain pending. Only `PAID` orders with successful payment and
non-cancelled status are eligible; refunded/cancelled orders are excluded.

The order responses include nullable `batch_id`, `batch_status`, and `delivery_status`, plus the
campus `pickup_point_name`, for owner-scoped tracking. Student order views subscribe to their own
order and batch rooms and the campus room for `batch.created`; that event invalidates the student's
own REST order query so the page can discover new permanent membership. Reconnect also triggers an
authoritative refetch. These fields do not include partner contact details or pickup credentials.

Batch 1 implements the three restaurant discovery reads above. `GET /restaurants` returns all active
participating restaurants regardless of the authenticated student's campus. Restaurant discovery is
platform-wide. `GET /restaurants/{restaurant_id}` and `/menu` return 404 for missing or inactive
restaurants only. Campus association remains relevant to fulfilment workflows. Restaurant descriptions
are derived from cuisine; no restaurant bio/image columns were added. Menu reads include unavailable
items with `is_available=false`. Batch 2 implements the five slot routes above. Batch 3A implements
individual order creation, history, and detail routes; Batch 3B implements individual payment,
payment history, and order cancellation/refund routes. Reward routes remain **NOT IMPLEMENTED**.
Order tracking and pickup credential retrieval are implemented. Failed/refunded/cancelled orders
are excluded from Batch 3C;
restaurant and operations consumers must rely on the committed batch membership, not payment
history or slot-wide queries. The finalization workflow exists, but no student-facing finalization
endpoint is defined. Restaurant and operations APIs are implemented (see below). Pickup records
are created when operations marks a batch arrived; the student route exposes credentials only to
the owning student while that order and batch remain arrived and the order is uncollected.

## Restaurant APIs - Member 2

Implemented (see `contracts/api/API_CONTRACT.md` for behavior and transition rules). Scoping is
`restaurant_id` from the authenticated user; cross-restaurant access returns 404, missing link 403.

| Endpoint | Role | Request -> response | Notes |
|---|---|---|---|
| `GET /api/v1/restaurant/overview` | Restaurant | Restaurant summary + status counts + pending decisions | Pending = `SUBMITTED` batches awaiting acknowledgement; metrics backed by tables |
| `GET /api/v1/restaurant/batches` | Restaurant | `status`, `page`, `page_size` -> paginated summaries with order/item counts | Scoped to the user's restaurant; returns `SUBMITTED` and later batches only (never `CREATED`) |
| `GET /api/v1/restaurant/batches/{batch_id}` | Restaurant | Batch, slot context, permanent member orders with item snapshots and per-order subtotal, item tax, shared charge, delivery fee, platform fee, and total; aggregated preparation quantities | Cross-restaurant batches return 404; queries use `orders.batch_id` membership only; batch aggregate delivery charge is not an individual order price |
| `POST /api/v1/restaurant/batches/{batch_id}/accept` | Restaurant | No body -> updated batch | Acknowledge only a `SUBMITTED` batch (`SUBMITTED` -> `ACCEPTED`); not discretionary approval and there is no reject action |
| `PATCH /api/v1/restaurant/batches/{batch_id}/preparation` | Restaurant | `{status: "PREPARING"}` -> updated batch | `ACCEPTED` -> `PREPARING`; member orders `CONFIRMED` -> `PREPARING`; else 409/422 |
| `POST /api/v1/restaurant/batches/{batch_id}/ready` | Restaurant | No body -> updated batch/orders | `PREPARING` -> `READY`; member orders `PREPARING` -> `READY`; READY means packed for delivery-partner collection at the restaurant, not campus arrival; else 409 |

The lifecycle is `CREATED` (created from eligible paid orders), `SUBMITTED` (visible to the restaurant),
`ACCEPTED` (acknowledged), `PREPARING`, `READY`, then Member 3's `ASSIGNED`, `DISPATCHED`,
`ARRIVED`, and `COMPLETED`. The exact transaction boundary between `CREATED` and `SUBMITTED` must
ensure the restaurant cannot receive `batch.created` before its queue can return the batch.
Ordinary restaurant rejection is prohibited by the Business Rules.

## Operations APIs - Member 3

Implemented (see `contracts/api/API_CONTRACT.md` for behavior and transition rules). Every route
requires the `OPERATIONS` role; operations is a global scope, so filters are never access controls.

| Endpoint | Role | Request -> response | Notes |
|---|---|---|---|
| `GET /api/v1/operations/overview` | Operations | None -> counts by batch, assignment, and order status plus campus/batch/assignment/order totals | Metrics are backed by tables; status counts use persisted enum values |
| `GET /api/v1/operations/batches` | Operations | Optional `status`, `page`, `page_size` -> array of `OperationsBatchRead` summaries | Page size is 1–100 (default 20); response has no total-count envelope |
| `GET /api/v1/operations/batches/{batch_id}` | Operations | None -> batch detail, assignment details, and pickup-point context | 404 for an unknown batch; partner contact details are available to the operations role |
| `GET /api/v1/operations/fleet/campuses`, `/fleet/classes`, `/fleet/vehicles`, `/fleet/menu-items` | Operations | Campus and persisted fleet configuration/inventory/load mappings | Class count limits are global; vehicle capacity and availability are scoped to campus |
| `POST /api/v1/operations/fleet/classes`, `PATCH /fleet/classes/{vehicle_type}` | Operations | Class-level fleet-count and abstract load-unit capacity bounds | Cannot narrow bounds below active vehicle inventory |
| `POST /api/v1/operations/fleet/vehicles`, `PATCH /fleet/vehicles/{vehicle_id}` | Operations | Create/update a configured vehicle and operational state | Vehicle must fit its class bounds; reserved vehicles cannot be changed |
| `PATCH /api/v1/operations/menu-items/{menu_item_id}/load` | Operations | Positive abstract load units per menu item | Existing order-item snapshots are immutable |
| `GET /api/v1/operations/batches/{batch_id}/fleet-manifest` | Operations | Read-only batch order/item manifest, load aggregation, vehicle options and route source | Requires `READY`; includes only paid, non-cancelled and non-rejected items in the capacity load |
| `POST /api/v1/operations/batches/{batch_id}/allocation/assign` | Operations | `{vehicle_id}` -> persisted tracking | Operator-confirmed vehicle; revalidates and reserves under database row locks |
| `PATCH /api/v1/operations/batches/{batch_id}/assignment/status` | Operations | `{status: "IN_TRANSIT"}` -> `DeliveryAssignmentRead` | The request accepts only `IN_TRANSIT`; requires dispatch and a route at the restaurant; transition conflicts return 409 |
| `POST /api/v1/operations/batches/{batch_id}/dispatch` | Operations | No body -> `OperationsBatchDetailRead` | Requires an `ASSIGNED` batch; sets assignment to `PICKED_UP`, batch to `DISPATCHED`, and member orders to `DISPATCHED` |
| `POST /api/v1/operations/batches/{batch_id}/arrival` | Operations | No body -> `OperationsBatchDetailRead` | Requires a `DISPATCHED` batch and a simulated vehicle route completed at campus; sets batch/assignment and member orders to arrived and creates pickup records |
| `POST /api/v1/operations/orders/{order_id}/pickup/verify` | Operations | Exactly one OTP or QR credential -> `PickupRecordRead` | Verifies the path's exact order after arrival and marks it collected; invalid credentials return 403 |

The pickup verification action verifies the credential, marks the order collected, and, when all
permanent members are collected, completes the batch and assignment in the same transaction. `READY`
is a restaurant state, not campus arrival. Delivery/batch events are published after commit to
batch, restaurant, campus, and operations rooms; pickup availability is private to the order owner
and contains no credential. Missing/invalid authentication returns 401,
a non-operations role or invalid pickup credential returns 403, missing resources return 404,
invalid lifecycle actions return 409, and invalid requests return 422.

## Shared HTTP behavior

- Authenticate via existing bearer JWT. Require the exact server-side role for each feature route.
- Derive identity/scope from the current user, not client-supplied `user_id`, `campus_id`, or
  `restaurant_id`.
- Suggested errors: `401` unauthenticated, `403` forbidden, `404` missing or hidden resource,
  `409` invalid/duplicate lifecycle action, `422` invalid request, and explicit `5xx` for unexpected
  failures. Agree on a consistent resource-enumeration policy.
- FastAPI validation and domain errors use a `detail` envelope; validation `detail` may be a list.
- Payment/refund endpoints reject unexpected JSON fields such as `amount`, `success`, or `outcome`
  with `422`. A globally reused new key with a different operation fingerprint returns
  `409 Conflict`; retained historical keys are matched only by their original order/type scope.
  A retry after a failed payment requires a new UUID key.
- Use `Decimal` and PostgreSQL `Numeric(10, 2)` for money. The server calculates each individual
  order's item, delivery, and platform fee amount; do not divide delivery fees between orders.
- Preserve one order and payment per student identity; a batch groups eligible orders for delivery
  and uses a persistent member relationship rather than treating its slot as its membership.
- New request/response schemas, route changes, OpenAPI, and generated TypeScript are one coordinated
  contract change.

## Cross-member dependencies

| Decision/change | Members to approve |
|---|---|
| Slot discovery/create/join/leave/cancel, closure, and reminder | 1 + shared backend; 2 consumes slot events |
| Immediate payment result, per-order fee composition, and active-slot refund | 1 + shared backend |
| Slot-close finalization, permanent membership, and `batch.created` | 1 + 2 + 3 + shared backend |
| CampusBite Coins eligibility and future crediting interface | 1 + shared backend; reward terms pending |
| `CREATED`/`SUBMITTED` publication boundary and restaurant acknowledgement | 1 + 2 + 3 |
| Delivery state propagation to each individual order | 1 + 2 + 3 |
| Pickup creation, owner-only credential response, verify request shape | 1 + 3 + shared backend |
| Event payloads/scopes and when published | Producing and consuming owners |
| Shared schema/model/migration changes | All affected owners + technical lead |

## Recommended implementation order

1. Agree the remaining route inventory and resolve its marked request/response gaps.
2. **Completed in Batches 1 and 2:** platform-wide student restaurant/menu reads and campus-scoped
   slot reads/create/join/leave are implemented with campus-isolation tests.
3. **Batch 3A:** implement individual cart/order creation and owner-scoped reads with immutable
   item snapshots and the approved per-order fee breakdown.
4. **Batch 3B:** implemented independent simulated payment attempt/refund history, idempotent
   success, retries while active, and active-slot cancellation.
5. **Batch 3C implemented:** internal slot-close/finalization, exact immutable `orders.batch_id`
   membership, no-batch closure when no eligible orders exist, and post-commit `batch.created`.
6. Implement Member 2's submitted-batch queue, acknowledgement, preparation, and ready transitions.
7. Implement operations queues, assignment, dispatch, arrival, and order pickup verification.
8. **Implemented for slots:** slot events use the ticketed WebSocket infrastructure and publish
   after commit. Add future event publishers/consumers as their workflows are implemented.
9. Regenerate OpenAPI and TypeScript types for each implemented route, then integrate end-to-end
   and run all quality gates.

Do not add proposed routes to OpenAPI as if implemented. Update the real export only after their
code and schemas exist.
