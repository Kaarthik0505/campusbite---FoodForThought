# CampusBite Phase 3 overview

Phase 3 turns the shared CampusBite foundation into a usable student, restaurant, and operations
application. The work is split by feature, but it remains one application: one Next.js frontend,
one FastAPI backend, and one PostgreSQL database. Follow the
[authoritative business rules](BUSINESS_RULES.md) whenever another Phase 3 proposal differs.

This is a plan, not a feature release. Anything described below as proposed is **NOT IMPLEMENTED**
until a reviewed pull request adds it.

## What exists today

| Area | Implemented baseline |
|---|---|
| Backend | FastAPI app, Pydantic v2 schemas, role dependency, SQLAlchemy 2 models, PostgreSQL 16, Alembic |
| Authentication | Password login, bearer JWT, current-user endpoint, server-side role guard |
| Domain services | Slot create/join, individual order creation, batch finalization, legacy fee splitting, pickup verification |
| Database | Thirteen tables; current Alembic head is `b7d5f3a2c841` |
| Frontend | Next App Router, login, shared API/WebSocket clients, student restaurant discovery/menu and campus-slot pages, guarded restaurant/operations workspaces |
| Real-time | One-use WebSocket tickets, subscription authorization, in-memory connection manager; slot expiry/reminders use a PostgreSQL outbox |
| Phase 3 feature work | Member 1 restaurant discovery/detail/menu and campus-slot workflows are implemented; orders, payment, batch, restaurant operations, delivery, and pickup workflows remain unimplemented |

The [repository README](../../README.md), [system overview](../architecture/SYSTEM_OVERVIEW.md),
[API contract](../../contracts/api/API_CONTRACT.md), and
[WebSocket contract](../../contracts/websocket/WS_CONTRACT.md) are useful starting points.

## Phase 1: backend foundation

### Backend and database

The backend is a modular monolith under `backend/app/`. `app/main.py` creates the FastAPI
application and mounts the versioned router at `/api/v1`. SQLAlchemy models are registered in
`backend/app/models/`; Alembic history is in `backend/alembic/`. PostgreSQL is the source of truth
for persistent state. The Compose database uses PostgreSQL 16.

The current tables and their purpose are:

| Table | Purpose |
|---|---|
| `campuses` | Campus name, code, active flag, and central pickup-point name |
| `users` | Login identity, password hash, role, and optional campus/restaurant association |
| `restaurants` | Legacy campus association, cuisine, active flag, and base delivery fee; discovery is platform-wide |
| `menu_items` | Restaurant menu entries, price, description, and availability |
| `slots` | A campus-and-restaurant-specific group window and lifecycle |
| `slot_participants` | Student participation history, including join and leave times |
| `slot_reminders` | One persisted reminder per slot participant |
| `slot_event_outbox` | Retryable slot expiry and reminder events |
| `orders` | One student's order, payment state, totals, and lifecycle |
| `order_items` | The menu items, quantities, and price snapshots for one order |
| `delivery_batches` | One consolidated batch per slot and its delivery charge/status |
| `delivery_assignments` | Simulated partner details and assignment/dispatched/arrival timestamps |
| `pickup_records` | One OTP/QR record and collection state for one order |

The relationships and database constraints are shown in the
[ER diagram](../database/ER_DIAGRAM.md). There is no separate payment-history table and no
menu-category table. Payment is represented by `orders.payment_status`; the app has no real payment
provider. A menu category or a separate payment ledger requires a team-approved model/migration
change and is not something a feature branch should assume.

### Business rules already implemented in services

Services are reusable backend functions, not HTTP endpoints. Existing service files include:

- `backend/app/services/slot_service.py`: `create_slot` validates 30-60 minutes (45 by default),
  derives campus/creator from the authenticated student, accepts active platform restaurants, and
  makes the creator the first participant. Join/leave enforce same-campus and active-slot rules.
  The managed scheduler closes expired slots and queues one reminder per active participant in the
  final 10-minute window. There is no participant limit.
- `backend/app/services/order_service.py`: `create_order` requires active slot participation,
  available items from that slot's restaurant, positive quantities, and creates a separate order
  using server-read item prices. It marks payment pending and does not initiate payment.
- `backend/app/services/batch_service.py`: `finalize_batch` locks the slot and selects confirmed,
  paid orders, but accepts a shared delivery charge from its caller, applies the legacy delivery
  split, and does not persist membership. It is not compliant with the finalized Phase 3 payment/
  pricing contract.
- `backend/app/services/delivery_charge.py`: `calculate_delivery_shares` implements the earlier
  shared-fee model. It must not be used to reduce per-order delivery charges in Phase 3.
- `backend/app/services/pickup_service.py`: `verify_pickup` requires exactly one credential,
  matches it to the specified order after both order and batch have arrived, and prevents repeat
  collection.

Do not duplicate business rules in frontend code or build a competing service. The finalized flow
allows immediate individual payment after each order; when the slot closes, Member 1 selects
successfully paid eligible orders and finalizes their permanent batch membership. See the
[Business Rules](BUSINESS_RULES.md) and [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md).

### Existing HTTP API

All paths below are implemented under the `/api/v1` prefix:

| Endpoint | Authentication | Current behavior |
|---|---|---|
| `GET /api/v1/health` | Public | Checks database connectivity |
| `POST /api/v1/auth/login` | Public | Checks email/password and returns a JWT |
| `GET /api/v1/auth/me` | Bearer JWT | Returns the signed-in user's profile and role |
| `POST /api/v1/auth/ws-ticket` | Bearer JWT | Issues a single-use ticket, valid for 30 seconds |
| `GET /api/v1/restaurants` | Student role | Lists all active participating restaurants across campuses |
| `GET /api/v1/restaurants/{restaurant_id}` | Student role | Reads active platform-wide restaurant details |
| `GET /api/v1/restaurants/{restaurant_id}/menu` | Student role | Reads menu items with availability state |
| `GET /api/v1/slots` | Student role | Lists campus-scoped slots |
| `POST /api/v1/slots` | Student role | Creates a slot for an active platform restaurant |
| `GET /api/v1/slots/{slot_id}` | Student role | Reads same-campus slot detail |
| `POST /api/v1/slots/{slot_id}/join` | Student role | Joins an active same-campus slot |
| `DELETE /api/v1/slots/{slot_id}/participants/me` | Student role | Leaves an active slot idempotently |
| `GET /api/v1/operations/health` | Operations role | Role-protected health check only |

The WebSocket transport is `/api/v1/ws?ticket=...`; it is not an HTTP REST endpoint. The only
operations HTTP route is the health check. Restaurant dashboard, orders, batch workflows, delivery
workflows, and pickup HTTP routes are not implemented. Remaining proposed routes are in
[API ownership](API_OWNERSHIP.md).

### Authentication and roles

`Role` is `STUDENT`, `RESTAURANT`, or `OPERATIONS`. A student has a `campus_id`; a restaurant
account has a `restaurant_id`; operations has neither. The backend's `get_current_user` validates
the JWT and reloads the account. `require_role(Role.X)` enforces role permissions on the server.
The browser's `RoleGuard` only protects navigation and is not an authorization boundary.

The development seed is repeatable and contains demo accounts. Those credentials and local
placeholder secrets must never be used outside development.

### Backend tests

`backend/tests/` currently contains health, business-rule, targeted-security/database, PostgreSQL
integration, and WebSocket tests. They exercise slot duration and ownership, order and batch
constraints, fee allocation, authorization, pickup credentials, PostgreSQL locking/constraints,
and ticketed WebSocket behavior. Continue running against PostgreSQL for PostgreSQL-specific
constraints and transaction behavior; `backend/tests/conftest.py` uses an isolated temporary schema
when `CAMPUSBITE_TEST_DATABASE_URL` is set.

## Phase 2: shared application foundation

### Frontend

The App Router root is `frontend/app/`. Existing route groups are:

- `frontend/app/(student)/student/` -> `/student/home`
- `frontend/app/(restaurant)/restaurant/` -> `/restaurant/dashboard`
- `frontend/app/(operations)/operations/` -> `/operations/dashboard`

Student restaurant and slot pages are implemented; the restaurant and operations workspaces remain
role-protected placeholders. The login page uses the implemented login and `/auth/me` APIs. The root
route sends a signed-in user to their role home.

Shared pieces to reuse:

| Component/module | Purpose and Phase 3 use |
|---|---|
| `frontend/components/common/RoleGuard.tsx` | Confirms hydration, fetches/uses `/auth/me`, redirects to the correct role workspace; keep backend checks on every API |
| `frontend/components/common/WorkspaceShell.tsx` | Shared top bar, role navigation, health badge, and sign-out |
| `frontend/components/common/BackendHealthBadge.tsx` | Polls the backend health endpoint every 15 seconds |
| `frontend/components/common/LoadingState.tsx` | Consistent pending state for pages and panels |
| `frontend/components/common/ErrorState.tsx` | Accessible error message; show actionable text without leaking credentials |
| `frontend/components/common/EmptyState.tsx` | Consistent no-results state with optional action |
| `frontend/services/api/client.ts` | Base URL selection, bearer header, `ApiError`, auth queries, and health query |
| `frontend/services/websocket/client.ts` | Ticketed socket hook, envelope parsing, reconnect/backoff, and subscription replay |
| `frontend/store/useAuthStore.ts` | Persisted token/profile and role-home map; clear session on invalid auth |
| `frontend/store/useCartStore.ts` | Minimal menu-item selection only; extend with coordinated item quantities, not authoritative prices |
| `frontend/types/api.ts` | Named types derived from generated OpenAPI types |
| `frontend/types/websocket.ts` | Zod event envelope and typed subscription/event unions |

The WebSocket manager and tickets are in memory for one backend instance. A reconnect obtains a
fresh ticket and resends subscriptions. WebSocket events are best-effort notifications, not a
durable record; refetch authoritative API state after reconnect.

### Contracts and docs tooling

`scripts/export-openapi.py` exports REST OpenAPI from the FastAPI app to
`contracts/openapi/openapi.json`. From `frontend/`, `npm run generate:api-types` uses the pinned
`openapi-typescript` tool to produce `frontend/types/generated-api.ts`. The generated spec does not
describe the WebSocket protocol; event types live in the WebSocket schema and contract.

The current team, responsibility, architecture, and ER docs are indexed in
[`docs/README.md`](../README.md). Coordinate changes to models, schemas, API routes, migrations,
contracts, and generated types under the shared-file rules in [`CONTRIBUTING.md`](../../CONTRIBUTING.md).

## What Phase 3 means

Each member implements one complete feature area: API routes, request/response schemas, service
logic, database access, frontend pages/components, API and WebSocket integration, and tests. The
three features must agree on shared status transitions and payloads, and integrate through the
single backend and frontend. See the [Phase 3 docs index](../README.md),
[Member 1 guide](MEMBER_1_STUDENT_GUIDE.md), [Member 2 guide](MEMBER_2_RESTAURANT_GUIDE.md),
[Member 3 guide](MEMBER_3_OPERATIONS_GUIDE.md), and
[implementation roadmap](IMPLEMENTATION_ROADMAP.md).

## Pending implementation decisions

These are technical gaps, not invitations to change finalized business rules. Resolve each before
implementing the dependent behavior; other feature-owned work may proceed against the documented
contracts.

1. **Per-order fees and payment persistence:** the current model uses `delivery_share`, has no
   platform-fee component, and has no payment service/history or explicit failed state. Agree fee
   sources/composition and payment-result storage; do not split fees or invent failure/retry behavior.
2. **Active-slot refund details:** cancellation is finalized as active-slot-only and paid orders
   require refund handling. Amount, operation, timing, failure/retry, and participation-leave
   interaction remain pending.
3. **Slot close/reminder acceptance:** a managed scheduler closes expired slots and persists final
   10-minute reminders/outbox events. Automated tests cover retry, privacy, and transaction behavior;
   the remaining live multi-account browser scenarios are listed in
   [Integration and testing](INTEGRATION_AND_TESTING.md).
4. **Permanent batch membership:** the current schema links a batch to a slot, not its selected
   orders. A coordinated migration is required before batch member queries can be implemented.
5. **`CREATED` to `SUBMITTED`:** confirm whether `CREATED` is separately persisted or part of the
   same transaction. Publish `batch.created` only after committed membership and restaurant
   availability.
6. **Empty finalized set:** decide whether a slot closing with no paid eligible orders produces no
   batch or an empty batch.
7. **CampusBite Coins:** tiers, values, redemption, credit timing, persistence, duplicate-credit
   protection, and the future integration interface are pending; no coin values are approved.
8. **Menu categories:** `MenuItem` has no category field/table. Do not invent category data; approve
   a model change only if required.
9. **Pickup credentials and completion:** credential creation and an owner-only student response
   are absent; agree the exact batch completion condition across all individual pickups.
10. **API/event retry details:** order detail schemas, mutation idempotency, exact room scopes, event
    versioning, and delivery retry/delay handling need contracts without inventing states.

The finalized no-cap, immediate-payment, active-slot cancellation cutoff, no-shared-fee, batch
membership, reward eligibility basis, lifecycle meanings, and ownership rules are documented in
[Business Rules](BUSINESS_RULES.md); do not reopen them in feature guides.
