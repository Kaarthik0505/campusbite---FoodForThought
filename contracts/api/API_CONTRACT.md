# CampusBite API contract

This document separates implemented endpoints from remaining proposed feature endpoints. Only the
implemented list is generated in `../openapi/openapi.json`. Proposed routes below are planning
contracts, not server behavior or existing Pydantic schemas. Agree on them and add concrete schemas
before implementation. Restaurant, payment, and delivery partner operations remain simulated.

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

Slot expiry and final-window reminders are processed by a managed backend scheduler,
independently of `GET /slots`. The polling interval is configured by
`CAMPUSBITE_SLOT_SCHEDULER_INTERVAL_SECONDS` (default: 15 seconds). Reminder records and their
outgoing events are committed together; reminder events are routed only to the authenticated
participant's server-attached private WebSocket room. Clients cannot request another user's private
room.

Restaurant discovery is platform-wide. All participating active restaurants are visible to
authenticated students across campuses. Campus association applies to fulfilment workflows, not
restaurant ownership or discovery.

Unavailable menu items are returned for display but must not be selectable. Future order-creation
APIs must re-check `is_available` on the server and reject unavailable items.
| `POST /auth/ws-ticket` | Bearer JWT | None | `{ "ticket": "<opaque-one-time-ticket>", "expires_in": 30 }` | `401` missing/invalid/expired token |
| `GET /operations/health` | Bearer JWT, `OPERATIONS` role | None | `{ "status": "ok" }` | `401` missing/invalid token; `403` wrong role |
| WebSocket `/ws` | One-time ticket, see WS contract | Subscription/control messages | Connection control frames and typed event envelopes | Close `4401` invalid ticket, `4403` unsupported user association; subscription errors stay on socket |

`Role` values are `STUDENT`, `RESTAURANT`, and `OPERATIONS`. `UserRead` deliberately excludes
password hashes. The WebSocket transport itself is not represented as a REST OpenAPI path; the
ticket endpoint is.

## Remaining proposed Phase 3 route inventory

Restaurant discovery and the five campus slot routes are implemented and documented in the table
above. The remaining routes below are an ownership and capability plan; **none of these remaining
routes are implemented**. Exact response fields, pagination, status transitions, and request schemas
must be ratified in a contract PR before implementation. Existing models/schemas describe only the
current implementation; do not infer missing fields or treat proposed routes as implemented
behavior.

### Member 1 — student application

| Proposed method and path | Role | Intent | Proposed request/response |
|---|---|---|---|
| `GET /campuses` | Public or authenticated (decision pending) | List active campuses and central pickup point names | Query filters/pagination TBD; returns campus summaries |
| `POST /orders` | Student | Create one independently identifiable order after joining | Body carries `slot_id` and menu-item ids/quantities; user, campus, restaurant, and prices are server-derived; returns own order |
| `POST /orders/{order_id}/payment/confirm` | Student | Initiate/confirm simulated payment for the caller's own order immediately after order placement | Complete individual amount includes applicable item, delivery, and platform fees. Exact payment result and fee composition are pending; no payment service exists |
| `GET /orders/me` | Student | List only the caller's orders | Status/date pagination TBD |
| `GET /orders/{order_id}` | Student | Read an owned order and its line items | Other users' orders return 404/403 per agreed enumeration policy |
| `POST /orders/{order_id}/cancel` | Student | Cancel the caller's own order while its slot is active | Paid cancellation requires refund handling; mechanics are pending. After slot closure return a lifecycle conflict |
| `GET /orders/{order_id}/pickup` | Student | Read the caller's pickup availability/credential | Only available after the corresponding batch/order arrival; credential transport/storage policy required |

Member 1 owns immediate individual payment, active-slot cancellation/refund integration, slot-close
batch finalization, permanent membership, reward eligibility/integration, and the post-commit
`batch.created` event. Finalization is a shared service workflow, not a student HTTP action. It
selects successfully paid eligible orders at slot closure and persists their exact membership. Each
student pays their full individual amount; delivery fees are not shared. The current service accepts
a caller-supplied delivery charge and does not persist membership. The full per-order delivery and
platform fee composition, payment persistence, and refund mechanics remain pending.
Restaurant list, detail, and menu read endpoints are implemented for authenticated students
platform-wide. Restaurant descriptions are derived from existing cuisine and pickup-point data;
the database does not store a restaurant bio or image. Menu responses include each item's
availability state. The student discovery UI uses local illustrative assets rather than claiming
real restaurant photography.
No reward endpoint is proposed yet: Member 1's reward eligibility uses finalized paid eligible
orders, but tiers, values, redemption, credit timing, persistence, and integration interface remain
pending in the Business Rules.

### Member 2 — restaurant dashboard

| Proposed method and path | Role | Intent | Proposed request/response |
|---|---|---|---|
| `GET /restaurant/batches` | Restaurant | List batches for the authenticated restaurant only | Status filter/pagination TBD; never accept an arbitrary restaurant owner id |
| `GET /restaurant/batches/{batch_id}` | Restaurant | Read an assigned-restaurant batch and its permanently finalized member orders | Unassigned restaurant resources are denied; never infer membership from all orders for the slot |
| `POST /restaurant/batches/{batch_id}/accept` | Restaurant | Acknowledge receipt of a submitted batch | No body; `SUBMITTED` → `ACCEPTED`. This is not discretionary approval; restaurants cannot reject finalized batches |
| `PATCH /restaurant/batches/{batch_id}/preparation` | Restaurant | Update simulated preparation state | Only agreed progress values; `ACCEPTED` → `PREPARING` |
| `POST /restaurant/batches/{batch_id}/ready` | Restaurant | Mark food packed and ready for delivery-partner collection at the restaurant | `PREPARING` → `READY`; this is not arrival at campus |

### Member 3 — operations dashboard

| Proposed method and path | Role | Intent | Proposed request/response |
|---|---|---|---|
| `GET /operations/overview` | Operations | Read persisted global batch counts and queues | Implemented; no campus scope |
| `GET /operations/batches` | Operations | List persisted batches, optionally filtered by status | Implemented |
| `GET /operations/batches/{batch_id}` | Operations | Read one persisted batch | Implemented; missing IDs return `404` |
| `POST /operations/batches/{batch_id}/assignment` | Operations | Assign simulated delivery partner details | Implemented only for `READY`; one assignment per batch |
| `POST /operations/batches/{batch_id}/dispatch` | Operations | Mark a valid assigned batch dispatched | Implemented with committed server timestamps |
| `POST /operations/batches/{batch_id}/arrival` | Operations | Record campus pickup-point arrival | Implemented for a dispatched batch |
| `POST /operations/orders/{order_id}/pickup/verify` | Operations | Verify an order-specific OTP or QR credential | Implemented using the existing secure service; body contains exactly one of `otp_code` or `qr_token` (order ID comes from the path) |

## Shared HTTP behavior to retain

- Never accept client-supplied owner ids as authorization. Derive student, campus, and restaurant
  identity from the authenticated user and validate resource ownership server-side.
- Use `401` for missing/invalid authentication, `403` for authenticated but unauthorized actions,
  `404` for absent resources, `409` for lifecycle/duplicate conflicts, and `422` for request
  validation. Consistently document the chosen 403/404 resource-enumeration policy.
- All monetary input and output uses decimal string/JSON number handling backed by `Decimal` and
  `Numeric(10, 2)`; never calculate with binary floats. The server computes each individual order's
  item, delivery, and platform fees. Do not divide delivery fees between orders; no group-order
  discounts or promotional subsidies are allowed.
- Finalized batch membership is permanent and explicit in the database. Restaurant and operations
  queries must use that membership, not slot-wide order queries.
- Create API request/response Pydantic schemas and tests with each implemented feature. Regenerate
  OpenAPI and TypeScript types as part of the same reviewed contract change.
