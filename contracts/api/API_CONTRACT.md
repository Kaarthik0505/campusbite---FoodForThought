# CampusBite API contract

This document separates implemented endpoints from remaining proposed feature endpoints. Only the
implemented list is generated in `../openapi/openapi.json`. Proposed routes below are planning
contracts, not server behavior or existing Pydantic schemas. Restaurant, payment, and delivery
partner operations remain simulated.

Base prefix: `/api/v1`. JSON errors use FastAPI's `{ "detail": ... }` envelope unless otherwise
noted. JWT-protected routes use `Authorization: Bearer <access_token>`.
For Phase 3 business behavior and ownership, this contract follows the
[authoritative Business Rules](../../docs/phase-3/BUSINESS_RULES.md) and
[shared implementation contract](../../docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md). A proposed
route below is not implemented merely because its behavior has been agreed.

## Implemented now

| Method and path | Auth | Request | Success response | Errors |
|---|---|---|---|---|
| `GET /health` | None | None | `{ "status": "ok", "database": "ok" }` | `503` database unavailable |
| `POST /auth/login` | None | `LoginRequest`: `email`, `password` | `TokenResponse`: `access_token`, `token_type` | `401` invalid credentials; `422` invalid body |
| `GET /auth/me` | Bearer JWT | None | `UserRead`: `id`, timestamps, `email`, `full_name`, `role`, nullable `campus_id`, nullable `restaurant_id` | `401` missing/invalid/expired token or deleted account |
| `GET /restaurants` | Bearer JWT, `STUDENT` role | None | `RestaurantRead[]`: all active participating restaurants, with `id`, `campus_id`, `name`, `cuisine_type`, `base_delivery_fee` (decimal string), `is_active`, the student's campus and pickup context, derived `description`, `available_menu_item_count` | `401` missing/invalid token; `403` wrong role, missing/inactive student campus |
| `GET /restaurants/{restaurant_id}` | Bearer JWT, `STUDENT` role | Positive restaurant ID | One active platform-wide `RestaurantRead` with the student's campus/pickup context | `401` missing/invalid token; `403` wrong role or unavailable student campus; `404` inactive or missing restaurant |
| `GET /restaurants/{restaurant_id}/menu` | Bearer JWT, `STUDENT` role | Positive restaurant ID | `MenuItemRead[]`: `id`, `restaurant_id`, `name`, nullable `description`, `price` (decimal string), `is_available`; unavailable items remain visible with `is_available=false` and are display-only | `401` missing/invalid token; `403` wrong role or unavailable student campus; `404` inactive or missing restaurant |
| `GET /slots` | Bearer JWT, `STUDENT` role | Optional `restaurant_id`, `status` | Campus-scoped `SlotRead[]` with restaurant and participant context | `401` missing/invalid token; `403` wrong role or unavailable campus |
| `POST /slots` | Bearer JWT, `STUDENT` role | `SlotCreateRequest`: `restaurant_id`, optional `duration_minutes` (default 45) | Created `SlotRead`; timestamps and campus are server-derived; creator is the initial active participant | `401`; `403` wrong role/unavailable campus; `404` restaurant; `409` invalid state; `422` duration |
| `GET /slots/{slot_id}` | Bearer JWT, `STUDENT` role | Positive slot ID | Campus-owned `SlotRead` | `401`; `403` wrong role; `404` other-campus/missing slot |
| `POST /slots/{slot_id}/join` | Bearer JWT, `STUDENT` role | None | Updated `SlotRead` | `401`; `403` wrong role/campus; `404` slot; `409` duplicate/closed/expired/finalized |
| `DELETE /slots/{slot_id}/participants/me` | Bearer JWT, `STUDENT` role | None | Updated `SlotRead`; repeated leave is idempotent | `401`; `403` wrong role/campus; `404` slot; `409` closed/expired |
| `POST /orders` | Bearer JWT, `STUDENT` role | `OrderCreateRequest`: `slot_id`, nonempty `items` of `menu_item_id`, positive `quantity`, optional `special_instructions` (max 500 characters) | `OrderRead`: owner/campus/restaurant derived server-side; item name/price/instruction/direct-tax snapshots and subtotal/tax/shared-charge/delivery/platform/total breakdown; batch and delivery statuses are initially null; includes campus pickup-point name | `401`; `403` wrong role/campus; `404` slot/menu item; `409` nonparticipant, closed slot, unavailable/mismatched menu; `422` invalid request |
| `GET /orders/me` | Bearer JWT, `STUDENT` role | Optional `limit` (1–100, default 20), `offset` (default 0), `status` | Caller-owned `OrderRead[]`, newest first, including permanent batch ID/status, delivery assignment status, and campus pickup point | `401`; `403` wrong role; `422` invalid query |
| `GET /orders/{order_id}` | Bearer JWT, `STUDENT` role | Positive order ID | Caller-owned `OrderRead` with item snapshots, fee/charge breakdown, permanent batch ID/status, delivery assignment status, campus pickup point, simulated fleet status/milestone/progress and schematic-route flag, and each rejected item's refund outcome (`REFUNDED`, `FAILED`, `PENDING`, or null) from linked persisted attempts | `401`; `403` wrong role; `404` absent or another user's order |
| `GET /orders/{order_id}/pickup` | Bearer JWT, `STUDENT` role | Positive order ID | Caller-owned `PickupCredentialRead`: `order_id`, `otp_code`, `qr_token`; only while the order and batch are `ARRIVED` and the order is uncollected; response is `Cache-Control: no-store` | `401`; `403`; `404` absent or another student's order; `409` before arrival or after collection |
| `POST /orders/{order_id}/payments` | Bearer JWT, `STUDENT` role | Required UUID `Idempotency-Key` header; no payment fields | `PaymentActionRead`: attempt and current order; failed outcome is recorded and returned as a normal result | `401`; `403`; `404` absent/other student's order; `409` closed slot, ineligible order, or key/fingerprint mismatch; `422` missing/invalid key or unexpected body fields |
| `GET /orders/{order_id}/payments` | Bearer JWT, `STUDENT` role | Positive order ID | Caller-owned `PaymentAttemptRead[]`, oldest first; refund attempts include `refund_kind` and `original_payment_attempt_id`; no idempotency key or simulator internals | `401`; `403`; `404` absent/other student's order |
| `GET /orders/{order_id}/payments/summary` | Bearer JWT, `STUDENT` role | Positive order ID | Caller-owned `OrderPaymentSummaryRead`: original successful charge (nullable), cumulative successful refunds, and net amount paid; failed/pending attempts are excluded and all totals come from persisted attempts | `401`; `403`; `404` absent/other student's order |
| `POST /orders/{order_id}/cancel` | Bearer JWT, `STUDENT` role | Required UUID `Idempotency-Key` header; no payment fields | `OrderCancellationRead`: updated order and optional refund attempt; failed refund leaves order paid and confirmed | `401`; `403`; `404` absent/other student's order; `409` closed slot, invalid lifecycle, or key/fingerprint mismatch; `422` missing/invalid key or unexpected body fields |
| `POST /auth/ws-ticket` | Bearer JWT | None | `{ "ticket": "<opaque-one-time-ticket>", "expires_in": 30 }` | `401` missing/invalid/expired token |
| `GET /operations/health` | Bearer JWT, `OPERATIONS` role | None | `{ "status": "ok" }` | `401` missing/invalid token; `403` wrong role |
| WebSocket `/ws` | One-time ticket, see WS contract | Subscription/control messages | Connection control frames and typed event envelopes | Close `4401` invalid ticket, `4403` unsupported user association; subscription errors stay on socket |

Slot expiry and final-window reminders are processed by a managed backend scheduler,
independently of `GET /slots`. The polling interval is configured by
`CAMPUSBITE_SLOT_SCHEDULER_INTERVAL_SECONDS` (default: 15 seconds). Reminder records and their
outgoing events are committed together; reminder events are routed only to the authenticated
participant's server-attached private WebSocket room. Clients cannot request another user's private
room.

Restaurant discovery is platform-wide. All participating active restaurants are visible to
authenticated students across campuses. Campus association applies to fulfilment workflows, not
restaurant ownership or discovery.

Unavailable menu items are returned for display but must not be selectable. The order-creation API
rechecks `is_available` on the server and rejects unavailable items. Client prices and totals are
never authoritative.

Payment and cancellation mutations publish no WebSocket event; student order/payment views refresh
their REST queries after the response. The backend simulator outcome is configured with
`CAMPUSBITE_PAYMENT_SIMULATOR_OUTCOME` (`success` by default; `failure` is development-only).
Payment and refund attempt keys are globally unique across orders and operation types. Existing
payment/cancellation requests retain their v1 SHA-256 fingerprint over authenticated user ID, order
ID, attempt type, and server-derived amount normalized to two decimal places. The internal item
refund service uses v2, binding the restaurant actor, order, original payment attempt, exact
rejection-operation item IDs, and server-derived amount. A matching replay returns the original
attempt; changed scope returns `409 Conflict`. Clients must use a new key for each failed payment or
refund retry. Extra JSON fields such as `amount`, `success`, and `outcome` are rejected with `422`.
Refund history and item allocations are append-only. Multiple successful refunds are permitted, but
their cumulative amount cannot exceed the original successful payment. The original payment-history
migration refuses downgrade when any attempt exists. PostgreSQL also protects the current/legacy key
namespace: migration `g6c1d2e3f4a5b` prevents a new current key from matching a historical legacy
key, including for direct database writes.

Item-level refunds do not add a public endpoint. Member 2's restaurant service calls Member 1's
internal `refund_rejected_items(db, *, request, simulator=None, now=None) -> ItemRefundAction`;
the exact dataclass inputs, result fields, errors, transaction behavior, and ownership are specified
in the [shared implementation contract](../../docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md).

Student order list/detail pages consume the existing slot, batch, restaurant, delivery, pickup, and
order-scoped lifecycle events as invalidations. The student list subscribes to the authenticated
campus room and its own order/batch rooms; the detail page subscribes to its own order and campus,
then to its persisted batch after membership becomes visible. `batch.created` on the campus room
triggers an owner-scoped order refetch so the page can discover the assigned batch. The API remains
authoritative: clients refresh their order queries after reconnect and never infer state from event
payloads. `OrderRead` exposes only the caller's `batch_id`, current `batch_status`,
`delivery_status`, and campus `pickup_point_name`; it excludes delivery partner contact details and
pickup credentials.

`Role` values are `STUDENT`, `RESTAURANT`, and `OPERATIONS`. `UserRead` deliberately excludes
password hashes. The WebSocket transport itself is not represented as a REST OpenAPI path; the
ticket endpoint is.

## Remaining proposed Phase 3 route inventory

Restaurant discovery, the five campus slot routes, and Batch 3A/3B order/payment routes are
implemented and documented in the table above. The remaining routes below are an ownership and
capability plan; **none of these remaining routes are implemented**. Exact response fields,
pagination, status transitions, and request schemas must be ratified in a contract PR before
implementation. Existing models/schemas describe only the current implementation; do not infer
missing fields or treat proposed routes as implemented behavior.

### Member 1 — student application

| Proposed method and path | Role | Intent | Proposed request/response |
|---|---|---|---|
| `GET /campuses` | Public or authenticated (decision pending) | List active campuses and central pickup point names | Query filters/pagination TBD; returns campus summaries |

Batch 3A implements individual order creation and owner-scoped reads with server-calculated
`items_subtotal + delivery_fee + platform_fee`, where `delivery_fee` is the restaurant's full
`base_delivery_fee` and `platform_fee` is server-configured (default ₹0.00). Batch 3B implements
individual simulated payment, retry/attempt and refund history, and active-slot cancellation. Batch
3C owns slot-close finalization, permanent `orders.batch_id` membership, and post-commit
`batch.created`. Finalization is not a student HTTP action; it selects successfully paid eligible
orders at closure. Zero eligible orders close/expire without a batch. Do not share delivery fees or
infer membership from a slot.
Restaurant list, detail, and menu read endpoints are implemented for authenticated students
platform-wide. Restaurant descriptions are derived from existing cuisine and pickup-point data;
the database does not store a restaurant bio or image. Menu responses include each item's
availability state. The student discovery UI uses local illustrative assets rather than claiming
real restaurant photography.
No reward endpoint is proposed yet: Member 1's reward eligibility uses finalized paid eligible
orders, but tiers, values, redemption, credit timing, persistence, and integration interface remain
pending in the Business Rules.

### Member 2 — restaurant dashboard

Implemented under `/restaurant` and aligned with the finalized
[Business Rules](../../docs/phase-3/BUSINESS_RULES.md) and
[shared implementation contract](../../docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md).
All routes require the `RESTAURANT` role and scope every query by the authenticated user's
`restaurant_id`; a missing/unlinked restaurant returns 403, and batches owned by another restaurant
return 404. Batch membership and preparation quantities are read only from the persisted
`orders.batch_id` membership.

| Method and path | Role | Behavior |
|---|---|---|
| `GET /restaurant/overview` | Restaurant | Restaurant identity, per-status batch counts, and `pending_decisions` (SUBMITTED batches awaiting acknowledgement) |
| `GET /restaurant/batches` | Restaurant | Paginated queue (`page`, `page_size` 1–100, `status` filter); returns `SUBMITTED` and later batches only (never `CREATED`); items include `order_count` and `item_count` from permanent membership |
| `GET /restaurant/batches/{batch_id}` | Restaurant | Batch detail: slot context, permanent member orders with item snapshots and per-order item subtotal, direct item tax, shared item charge, delivery fee, platform fee, and total; `preparation_items` are aggregated across permanent members. After assignment it also reports vehicle name/class/capacity, used/remaining load, item/order counts, route milestone/progress, and schematic-route status. Batch aggregate delivery charge is never used as an individual order price; returns 404 for another restaurant's batch |
| `POST /restaurant/batches/{batch_id}/accept` | Restaurant | Acknowledge a `SUBMITTED` batch (`SUBMITTED` → `ACCEPTED`); anything else returns 409. This is not discretionary approval and there is no reject action |
| `PATCH /restaurant/batches/{batch_id}/preparation` | Restaurant | Body `{status: "PREPARING"}` only; `ACCEPTED` → `PREPARING`, member orders `CONFIRMED` → `PREPARING`; else 409/422 |
| `POST /restaurant/batches/{batch_id}/ready` | Restaurant | `PREPARING` → `READY`; member orders `PREPARING` → `READY`; else 409. READY means packed for fleet-vehicle collection at the restaurant, not campus arrival |

Notes: `CREATED` batches are an internal pre-submission state and are hidden from the restaurant
queue; `finalize_batch` promotes the batch to `SUBMITTED` and writes permanent `orders.batch_id`
membership. Restaurants cannot reject finalized batches (no reject endpoint exists). Restaurant-side
batch detail may return `null` for a legacy per-order fee or charge field. Clients must distinguish
`null`/missing from zero: zero is a valid persisted value, while null means the historical snapshot
cannot verify that charge. The aggregate `total_delivery_charge` must never be used as an individual
order delivery fee or divided across batch members.
events published after commit: `restaurant.batch_accepted`, `restaurant.preparation_updated`,
`batch.ready` (plus `batch.updated` for each transition), delivered to the `batch`, `restaurant`, and
`campus` rooms.

### Member 3 — operations dashboard

Implemented under `/operations`. All routes require the `OPERATIONS` role. Operations is a global
scope, so filters are never access controls. Order propagation and completion use permanent
`orders.batch_id` membership rather than slot-wide orders.

| Method and path | Role | Behavior |
|---|---|---|
| `GET /operations/overview` | Operations | Global persisted totals and status counts for campuses, batches, assignments, and orders |
| `GET /operations/batches` | Operations | Optional `status`, `page` (default 1), and `page_size` (default 20, max 100) -> an array of batch summaries; no total-count envelope |
| `GET /operations/batches/{batch_id}` | Operations | Batch fields, vehicle assignment/capacity/route details, and pickup-point context; legacy partner fields remain nullable and are not populated by fleet allocation; 404 for an unknown batch |
| `PATCH /operations/batches/{batch_id}/assignment/status` | Operations | `{status: "IN_TRANSIT"}` -> updated assignment; requires dispatch/pickup first; invalid lifecycle transitions return 409 |
| `POST /operations/batches/{batch_id}/dispatch` | Operations | No body -> batch detail; requires an `ASSIGNED` batch, moves it to `DISPATCHED`, assignment to `PICKED_UP`, and member orders to `DISPATCHED` |
| `POST /operations/batches/{batch_id}/arrival` | Operations | No body -> batch detail; requires a `DISPATCHED` batch, moves it and its assignment to `ARRIVED`, advances member orders, and creates pickup records |
| `POST /operations/orders/{order_id}/pickup/verify` | Operations | Exactly one `otp_code` or `qr_token` -> pickup record; order ID is in the path; verifies and collects that order after arrival; completes the batch in the same transaction when every member is collected; invalid credentials return 403 |
| `GET /operations/fleet/vehicles` | Operations | Optional `campus_id`; all persisted fleet vehicles with capacity, activity, operational state and availability |
| `GET /operations/fleet/partners` | Operations | Optional `campus_id`; legacy partner directory retained for compatibility, not used or required by capacity-aware vehicle allocation |
| `GET /operations/fleet/campuses` | Operations | Campus options for fleet inventory configuration |
| `GET /operations/fleet/classes` | Operations | Persisted per-class active/available counts, global fleet-count limit, and permitted load-unit capacity range |
| `POST /operations/fleet/classes` / `PATCH /operations/fleet/classes/{vehicle_type}` | Operations | Configure or update supported vehicle classes; active inventory and vehicle capacity ranges are validated transactionally |
| `POST /operations/fleet/vehicles` / `PATCH /operations/fleet/vehicles/{vehicle_id}` | Operations | Create or configure a vehicle within its class limits; reserved vehicles cannot be changed |
| `GET /operations/fleet/menu-items` / `PATCH /operations/menu-items/{menu_item_id}/load` | Operations | Read or configure a positive abstract load-unit value per menu item; new order items snapshot the value, so existing orders are unchanged |
| `GET /operations/batches/{batch_id}/fleet-manifest` | Operations | Read-only recommendation for a `READY` batch, with per-order items, aggregated fulfillable load, fitting available vehicles, and route source |
| `POST /operations/batches/{batch_id}/allocation/assign` | Operations | `{vehicle_id}` explicitly confirms the operator-selected fitting vehicle; revalidates current batch, order load, class configuration and vehicle availability under row locks, then atomically reserves the vehicle, creates the one assignment and initializes route tracking |
| `GET /operations/batches/{batch_id}/tracking` | Operations | Backend route and current simulated position, progress and allocation/tracking status |
| `POST /operations/batches/{batch_id}/tracking/advance` | Operations | Advance one backend tracking step; normal journeys are advanced by the backend scheduler |

Notes: Vehicle capacity uses abstract load units, not asserted physical weight or volume. The
operator must explicitly choose and assign a vehicle; a recommendation is read-only. Fleet count
limits are global by vehicle class, while an assignment uses a compatible vehicle at the batch's
campus. Fleet allocation is vehicle-only: it does not select, reserve, or expose a delivery partner.
The nullable partner fields in legacy assignment responses are retained for compatibility and remain
empty for fleet allocations. `READY` is a restaurant state, not campus arrival. The simulated vehicle first travels from
the operations hub to the restaurant; dispatch is rejected until it reaches the restaurant.
Operations then marks it in transit, and the simulator advances the second leg to campus. The
dashboard labels schematic fallback coordinates; no live GPS or external mapping provider is used.
The vehicle is released only at campus arrival. Pickup verification follows `ARRIVED`. After state
commits, fleet, delivery and batch events are sent to authorized rooms. `pickup.available` is sent
privately to the order owner without a credential; `pickup.completed` is sent to the order room.
Missing/invalid authentication returns 401, a non-operations role or invalid pickup credential
returns 403, missing resources return 404, lifecycle conflicts return 409, and invalid requests
return 422.

## Shared HTTP behavior to retain

- Never accept client-supplied owner ids as authorization. Derive student, campus, and restaurant
  identity from the authenticated user and validate resource ownership server-side.
- Use `401` for missing/invalid authentication, `403` for authenticated but unauthorized actions,
  `404` for absent resources, `409` for lifecycle/duplicate conflicts, and `422` for request
  validation. Consistently document the chosen 403/404 resource-enumeration policy.
- All monetary input and output uses decimal string/JSON number handling backed by `Decimal` and
  `Numeric(10, 2)`; never calculate with binary floats. The server computes each individual order's
  item subtotal, full restaurant base delivery fee, and configured platform fee (default ₹0.00).
  Do not divide delivery fees between orders; no group-order discounts or promotional subsidies
  are allowed. The client never supplies authoritative prices or totals.
- Finalized batch membership is permanent and explicit in the database. Restaurant and operations
  queries must use that membership, not slot-wide order queries.
- Create API request/response Pydantic schemas and tests with each implemented feature. Regenerate
  OpenAPI and TypeScript types as part of the same reviewed contract change.
