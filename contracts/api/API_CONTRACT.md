# CampusBite API contract

This document separates **implemented Phase 1/2 endpoints** from **proposed Phase 3 feature
endpoints**. Only the implemented list is generated in `../openapi/openapi.json`. Proposed routes
below are planning contracts, not server behavior or existing Pydantic schemas. Agree on them and
add concrete schemas before implementation. Restaurant, payment, and delivery partner operations
remain simulated.

Base prefix: `/api/v1`. JSON errors use FastAPI's `{ "detail": ... }` envelope unless otherwise
noted. JWT-protected routes use `Authorization: Bearer <access_token>`.

## Implemented now

| Method and path | Auth | Request | Success response | Errors |
|---|---|---|---|---|
| `GET /health` | None | None | `{ "status": "ok", "database": "ok" }` | `503` database unavailable |
| `POST /auth/login` | None | `LoginRequest`: `email`, `password` | `TokenResponse`: `access_token`, `token_type` | `401` invalid credentials; `422` invalid body |
| `GET /auth/me` | Bearer JWT | None | `UserRead`: `id`, timestamps, `email`, `full_name`, `role`, nullable `campus_id`, nullable `restaurant_id` | `401` missing/invalid/expired token or deleted account |
| `POST /auth/ws-ticket` | Bearer JWT | None | `{ "ticket": "<opaque-one-time-ticket>", "expires_in": 30 }` | `401` missing/invalid/expired token |
| `GET /operations/health` | Bearer JWT, `OPERATIONS` role | None | `{ "status": "ok" }` | `401` missing/invalid token; `403` wrong role |
| WebSocket `/ws` | One-time ticket, see WS contract | Subscription/control messages | Connection control frames and typed event envelopes | Close `4401` invalid ticket, `4403` unsupported user association; subscription errors stay on socket |

`Role` values are `STUDENT`, `RESTAURANT`, and `OPERATIONS`. `UserRead` deliberately excludes
password hashes. The WebSocket transport itself is not represented as a REST OpenAPI path; the
ticket endpoint is.

## Proposed Phase 3 route inventory

The following is an ownership and capability plan. **No route in this section is implemented.**
Exact response fields, pagination, status transitions, and request schemas must be ratified in a
contract PR before the feature implementation begins. Existing domain models and schemas are the
source of truth; do not infer missing data fields from this table.

### Member 1 — student application

| Proposed method and path | Role | Intent | Proposed request/response |
|---|---|---|---|
| `GET /campuses` | Public or authenticated (decision pending) | List active campuses and central pickup point names | Query filters/pagination TBD; returns campus summaries |
| `GET /restaurants` | Student | List active restaurants for the authenticated student's campus | Optional cuisine/search filters; returns restaurant summaries |
| `GET /restaurants/{restaurant_id}/menu` | Student | Read available items for an in-campus restaurant | Returns menu-item summaries and current prices |
| `GET /slots` | Student | Discover open, unexpired slots for the student's campus | Filter by restaurant; returns slot summaries |
| `POST /slots` | Student | Create a restaurant/campus slot | Body carries `restaurant_id`, `duration_minutes` (30–60, default 45), `starts_at`; campus/creator come from authenticated user; returns slot |
| `POST /slots/{slot_id}/participants` | Student | Join a same-campus open slot | No user id accepted from client; returns participant/slot summary; duplicate join is conflict |
| `DELETE /slots/{slot_id}/participants/me` | Student | Leave before lock/finalization | No body; returns no-content or updated participant state; eligibility boundary TBD |
| `POST /orders` | Student | Create one independently identifiable order after joining | Body carries `slot_id` and menu-item ids/quantities; user, campus, restaurant, and prices are server-derived; returns own order |
| `GET /orders/me` | Student | List only the caller's orders | Status/date pagination TBD |
| `GET /orders/{order_id}` | Student | Read an owned order and its line items | Other users' orders return 404/403 per agreed enumeration policy |
| `POST /orders/{order_id}/cancel` | Student | Cancel an eligible pre-finalization order | Transition eligibility and payment refund simulation must be specified before coding |
| `GET /orders/{order_id}/pickup` | Student | Read the caller's pickup availability/credential | Only available after the corresponding batch/order arrival; credential transport/storage policy required |

### Member 2 — restaurant dashboard

Implemented under `/restaurant`. All routes require the `RESTAURANT` role and scope every query by the authenticated user's `restaurant_id`; a missing/unlinked restaurant returns 403, and batches owned by another restaurant return 404.

| Method and path | Role | Behavior |
|---|---|---|
| `GET /restaurant/overview` | Restaurant | Restaurant identity plus per-status batch counts and `pending_decisions` (CREATED + SUBMITTED) |
| `GET /restaurant/batches` | Restaurant | Paginated queue (`page`, `page_size` 1–100, `status` filter); items include `order_count` and `item_count` |
| `GET /restaurant/batches/{batch_id}` | Restaurant | Batch detail: slot context, per-order details with price snapshots, and `preparation_items` (quantities aggregated across non-cancelled orders) |
| `POST /restaurant/batches/{batch_id}/accept` | Restaurant | `CREATED`/`SUBMITTED` → `ACCEPTED`; anything else returns 409 |
| `POST /restaurant/batches/{batch_id}/reject` | Restaurant | Optional `{reason}` body (reason is not persisted; no column exists). `CREATED`/`SUBMITTED`/`ACCEPTED` → `CANCELLED`; batch orders are cancelled. Returns 409 otherwise |
| `PATCH /restaurant/batches/{batch_id}/preparation` | Restaurant | Body `{status: "PREPARING"}` only; `ACCEPTED` → `PREPARING`, batch orders `CONFIRMED` → `PREPARING`; else 409/422 |
| `POST /restaurant/batches/{batch_id}/ready` | Restaurant | `PREPARING` → `READY`; batch orders `PREPARING` → `READY`; else 409 |

Notes: `finalize_batch` still creates batches in `CREATED`; `SUBMITTED` is accepted as an actionable alias for the queue but nothing transitions a batch into `SUBMITTED` yet. Rejection maps to `CANCELLED` (no `REJECTED` enum exists). Restaurant-side events published after commit: `restaurant.batch_accepted`, `restaurant.preparation_updated`, `batch.ready` (plus `batch.updated` for each transition), delivered to the `batch`, `restaurant`, and `campus` rooms.

### Member 3 — operations dashboard

| Proposed method and path | Role | Intent | Proposed request/response |
|---|---|---|---|
| `GET /operations/overview` | Operations | Read campus-level live counts and queues | Query campus/status filters and response metrics TBD |
| `POST /operations/batches/{batch_id}/assignment` | Operations | Assign simulated delivery partner details | Partner name/phone request; no external partner API |
| `POST /operations/batches/{batch_id}/dispatch` | Operations | Mark assignment/batch dispatched | No body; transition guarded by current state |
| `POST /operations/batches/{batch_id}/arrival` | Operations | Record arrival at the campus pickup point | No body or arrival timestamp policy TBD |
| `POST /operations/orders/{order_id}/pickup/verify` | Operations | Verify an order-specific OTP or QR credential | Exactly one credential; rate limit, expiry, authorization, and audit requirements must be specified |

## Shared HTTP behavior to retain

- Never accept client-supplied owner ids as authorization. Derive student, campus, and restaurant
  identity from the authenticated user and validate resource ownership server-side.
- Use `401` for missing/invalid authentication, `403` for authenticated but unauthorized actions,
  `404` for absent resources, `409` for lifecycle/duplicate conflicts, and `422` for request
  validation. Consistently document the chosen 403/404 resource-enumeration policy.
- All monetary input and output uses decimal string/JSON number handling backed by `Decimal` and
  `Numeric(10, 2)`; never calculate with binary floats. The server computes item prices and shared
  delivery charges; no discounts are allowed.
- Create API request/response Pydantic schemas and tests with each implemented feature. Regenerate
  OpenAPI and TypeScript types as part of the same reviewed contract change.
