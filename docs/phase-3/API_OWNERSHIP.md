# Phase 3 API ownership

Base prefix: `/api/v1`. This page is the implementation ownership plan. Every feature endpoint in
its tables is **NOT IMPLEMENTED**. Request and response descriptions are proposals to agree before
coding; they are not current Pydantic schemas or server behavior.

## Implemented APIs to reuse

| Implemented endpoint | Access | Use |
|---|---|---|
| `GET /api/v1/health` | Public | Backend/database health |
| `POST /api/v1/auth/login` | Public | Returns bearer access token |
| `GET /api/v1/auth/me` | Bearer JWT | Current user, role, campus/restaurant IDs |
| `POST /api/v1/auth/ws-ticket` | Bearer JWT | One-use WebSocket ticket |
| `GET /api/v1/operations/health` | Operations role | Health only, not dashboard data |
| WebSocket `/api/v1/ws?ticket=...` | One-use ticket | Authorized room subscriptions and event delivery |

Use existing auth and do not duplicate login/profile endpoints. The API contract at
[`contracts/api/API_CONTRACT.md`](../../contracts/api/API_CONTRACT.md) contains existing
request/response summaries and earlier proposed route names.

## Student APIs - Member 1

| Proposed endpoint (NOT IMPLEMENTED) | Role | Request -> response proposal | Validation and dependencies |
|---|---|---|---|
| `GET /api/v1/campuses` | Public or authenticated: decide | Optional active filter -> list of `{id, name, code, pickup_point_name, is_active}` | Return active campuses by default; exposure policy needs agreement |
| `GET /api/v1/restaurants` | Student | Optional search/cuisine filters -> `{id, campus_id, name, cuisine_type, base_delivery_fee, is_active}` summaries | Derive campus from current user; restaurant must be in that campus |
| `GET /api/v1/restaurants/{restaurant_id}` | Student | None -> same restaurant fields plus agreed pickup context | Same-campus and active check |
| `GET /api/v1/restaurants/{restaurant_id}/menu` | Student | None -> `{id, restaurant_id, name, description, price, is_available}` items | Restaurant must be active and in student's campus; menu has no category field |
| `GET /api/v1/slots` | Student | Optional restaurant/status filters -> `SlotRead` fields: ids, status, duration, starts/expires, timestamps | Derive campus from user; filter status and expiry on server |
| `POST /api/v1/slots` | Student | Proposed `{restaurant_id, duration_minutes?, starts_at}` -> `SlotRead` | Duration 30-60/default 45; derive `campus_id` and `creator_id`; verify active same-campus restaurant; existing `SlotCreateRequest` currently includes `campus_id`, so coordinate schema adjustment |
| `GET /api/v1/slots/{slot_id}` | Student | None -> same `SlotRead` fields | Same campus; hide unrelated campus data |
| `GET /api/v1/slots/{slot_id}/participants` | Student | None -> participant count and, if approved, limited participant summaries | Same campus; decide whether identities are visible; do not expose contact data by default |
| `POST /api/v1/slots/{slot_id}/participants` | Student | No owner ID -> joined slot summary and agreed participant fields | Reuse `join_slot`; same campus, open, not expired/finalized, no active duplicate |
| `DELETE /api/v1/slots/{slot_id}/participants/me` | Student | No body -> no content or updated slot summary | Leave service does not exist; agree cutoff and interaction with an existing order |
| `POST /api/v1/orders` | Student | Existing shape: `{slot_id, items:[{menu_item_id, quantity}]}` -> `OrderRead` plus agreed item lines | Reuse `create_order`; active participant, items available/in slot restaurant, positive unique IDs, server prices |
| `GET /api/v1/orders/me` | Student | Pagination/status filters -> list of `OrderRead` summaries | Filter `user_id` from auth; no cross-user IDs |
| `GET /api/v1/orders/{order_id}` | Student | None -> `OrderRead` plus item fields (`menu_item_id`, `quantity`, `unit_price`, `line_total`) | Must belong to caller; existing `OrderRead` omits nested items, so define/coordinate response schema |
| `POST /api/v1/orders/{order_id}/payment/confirm` | Student | No body -> updated order with payment/order status and totals | Proposed simulated success only; must be owned and pending; payment failure/refund semantics and idempotency need agreement; no payment service exists |
| `POST /api/v1/orders/{order_id}/cancel` | Student | Optional agreed reason -> updated order | Existing status includes `CANCELLED`, but no cancel service; define pre/post-finalization and simulated refund behavior |
| `GET /api/v1/orders/{order_id}/pickup` | Student | None -> `{order_id, otp_code, qr_token}` or another agreed credential representation | Must belong to caller and be available after arrival; creation/read schema and credential protection are not implemented |

Slot finalization is deliberately not listed as a student HTTP action. The existing
`finalize_batch(db, slot_id, total_delivery_charge)` service has no route or scheduled caller.
Agree whether a worker, shared service, or explicit privileged operation triggers it. The server
must choose the charge; never accept an authoritative charge from the student.

## Restaurant APIs - Member 2

Implemented (see `contracts/api/API_CONTRACT.md` for behavior and transition rules). Scoping is
`restaurant_id` from the authenticated user; cross-restaurant access returns 404, missing link 403.

| Endpoint | Role | Request -> response | Notes |
|---|---|---|---|
| `GET /api/v1/restaurant/overview` | Restaurant | None -> restaurant summary + status counts + pending decisions | Pending = CREATED + SUBMITTED |
| `GET /api/v1/restaurant/batches` | Restaurant | `status`, `page`, `page_size` -> paginated summaries with order/item counts | Scoped to the user's restaurant |
| `GET /api/v1/restaurant/batches/{batch_id}` | Restaurant | None -> batch, slot context, orders with item snapshots, aggregated preparation quantities | Cross-restaurant batches return 404 |
| `POST /api/v1/restaurant/batches/{batch_id}/accept` | Restaurant | No body -> updated batch | Allowed from `CREATED`/`SUBMITTED`; else 409 |
| `POST /api/v1/restaurant/batches/{batch_id}/reject` | Restaurant | Optional `{reason}` (not persisted) -> updated batch | Maps to `CANCELLED`; orders cancelled; allowed from `CREATED`/`SUBMITTED`/`ACCEPTED`; else 409 |
| `PATCH /api/v1/restaurant/batches/{batch_id}/preparation` | Restaurant | `{status: "PREPARING"}` -> updated batch | `ACCEPTED` -> `PREPARING`; orders `CONFIRMED` -> `PREPARING`; else 409/422 |
| `POST /api/v1/restaurant/batches/{batch_id}/ready` | Restaurant | No body -> updated batch | `PREPARING` -> `READY`; orders `PREPARING` -> `READY`; else 409 |

The queue needs a shared agreement that finalized batches are submitted to the restaurant. Current
`finalize_batch` sets `CREATED`; no code currently transitions it to `SUBMITTED`.

## Operations APIs - Member 3

| Proposed endpoint (NOT IMPLEMENTED) | Role | Request -> response proposal | Validation and dependencies |
|---|---|---|---|
| `GET /api/v1/operations/overview` | Operations | Optional campus/status filters -> agreed counts by batch, assignment, and order status | Operations is currently global; filters are not access controls |
| `GET /api/v1/operations/batches` | Operations | Status/page filters -> `DeliveryBatchRead` summaries | Include only current persisted statuses; define queue groupings |
| `GET /api/v1/operations/batches/{batch_id}` | Operations | None -> `DeliveryBatchRead`, assignment summary, pickup-point context | Existing rows only; omit secrets |
| `POST /api/v1/operations/batches/{batch_id}/assignment` | Operations | Existing `DeliveryAssignmentUpdate` shape: partner name/phone -> `DeliveryAssignmentRead` | Simulated only; one assignment per batch; agree create-vs-update semantics |
| `PATCH /api/v1/operations/batches/{batch_id}/assignment/status` | Operations | `{status}` -> updated `DeliveryAssignmentRead` | Allow only valid transitions such as `ASSIGNED` -> `PICKED_UP` -> `IN_TRANSIT`; use `batch.updated` unless a shared event-contract change is approved |
| `POST /api/v1/operations/batches/{batch_id}/dispatch` | Operations | No body -> updated assignment, batch and order states | Require agreed ready/assigned state; transactionally update related statuses/timestamps |
| `POST /api/v1/operations/batches/{batch_id}/arrival` | Operations | No body -> updated assignment, batch and order states | Require dispatched state; update individual orders to arrived consistently |
| `POST /api/v1/operations/orders/{order_id}/pickup/verify` | Operations | Proposed body with exactly one OTP/QR, no duplicate order ID -> `PickupRecordRead` collection result | Existing service verifies exact order after arrival; current `PickupVerificationRequest` also includes `order_id`, so reconcile schema/path before implementation |

The pickup verification action both verifies and marks collection complete in the existing
`verify_pickup` service. Do not create a second completion endpoint unless the team identifies a
separate legitimate workflow.

## Shared HTTP behavior

- Authenticate via existing bearer JWT. Require the exact server-side role for each feature route.
- Derive identity/scope from the current user, not client-supplied `user_id`, `campus_id`, or
  `restaurant_id`.
- Suggested errors: `401` unauthenticated, `403` forbidden, `404` missing or hidden resource,
  `409` invalid/duplicate lifecycle action, `422` invalid request, and explicit `5xx` for unexpected
  failures. Agree on a consistent resource-enumeration policy.
- FastAPI validation and domain errors use a `detail` envelope; validation `detail` may be a list.
- Use `Decimal` and PostgreSQL `Numeric(10, 2)` for money. The server calculates prices, totals,
  delivery shares, and persisted statuses.
- Preserve one order per student identity; a delivery batch references a slot and does not replace
  individual orders or payments.
- New request/response schemas, route changes, OpenAPI, and generated TypeScript are one coordinated
  contract change.

## Cross-member dependencies

| Decision/change | Members to approve |
|---|---|
| Slot discovery/create/join and expiry behavior | 1 + shared backend; 2 consumes slot events |
| Batch finalization trigger/status and delivery charge source | 1 + 2 + 3 + technical lead |
| Batch submission, acceptance/rejection, and order propagation | 1 + 2 + 3 |
| Delivery state propagation to each individual order | 1 + 2 + 3 |
| Pickup creation, owner-only credential response, verify request shape | 1 + 3 + shared backend |
| Event payloads/scopes and when published | Producing and consuming owners |
| Shared schema/model/migration changes | All affected owners + technical lead |

## Recommended implementation order

1. Agree this route inventory and resolve its marked request/response gaps.
2. Implement student restaurant/menu reads and slot reads/create/join, with campus isolation tests.
3. Implement individual order creation/read and the agreed simulated payment transition.
4. Implement shared batch finalization trigger/charge source and restaurant submitted queue contract.
5. Implement restaurant batch detail and accepted/preparation/ready transitions.
6. Implement operations queues, assignment, dispatch, arrival, and order pickup verification.
7. Connect ticketed WebSocket events after transaction behavior is tested.
8. Regenerate OpenAPI and TypeScript types, integrate end-to-end, and run all quality gates.

Do not add proposed routes to OpenAPI as if implemented. Update the real export only after their
code and schemas exist.
