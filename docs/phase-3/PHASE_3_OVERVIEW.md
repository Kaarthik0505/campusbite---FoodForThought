# CampusBite Phase 3 overview

Phase 3 turns the shared CampusBite foundation into a usable student, restaurant, and operations
application. The work is split by feature, but it remains one application: one Next.js frontend,
one FastAPI backend, and one PostgreSQL database.

This is a plan, not a feature release. Anything described below as proposed is **NOT IMPLEMENTED**
until a reviewed pull request adds it.

## What exists today

| Area | Implemented baseline |
|---|---|
| Backend | FastAPI app, Pydantic v2 schemas, role dependency, SQLAlchemy 2 models, PostgreSQL 16, Alembic |
| Authentication | Password login, bearer JWT, current-user endpoint, server-side role guard |
| Domain services | Slot create/join, individual order creation, batch finalization, exact delivery-fee split, pickup verification |
| Database | Eleven tables; revision `6d37725dbbfa` is the current Phase 1 head |
| Frontend | Next App Router, login, guarded placeholder workspaces for the three roles, shared API and WebSocket clients |
| Real-time | One-use WebSocket tickets, subscription authorization, event envelope and constants, in-memory connection manager |
| Feature APIs and screens | Not implemented; Phase 3 work |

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
| `restaurants` | Restaurant campus, cuisine, active flag, and base delivery fee |
| `menu_items` | Restaurant menu entries, price, description, and availability |
| `slots` | A campus-and-restaurant-specific group window and lifecycle |
| `slot_participants` | Student participation history, including join and leave times |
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
  active campus/restaurant, same-campus ownership, and joining only an open, unexpired slot.
- `backend/app/services/order_service.py`: `create_order` requires active slot participation,
  available items from that slot's restaurant, positive quantities, and creates a separate order
  using server-read item prices.
- `backend/app/services/batch_service.py`: `finalize_batch` locks the slot and eligible paid,
  confirmed orders, allocates delivery shares, and locks the slot by creating one batch.
- `backend/app/services/delivery_charge.py`: `calculate_delivery_shares` uses `Decimal`, allocates
  remainder cents deterministically, and checks that shares sum exactly to the batch total.
- `backend/app/services/pickup_service.py`: `verify_pickup` requires exactly one credential,
  matches it to the specified order after both order and batch have arrived, and prevents repeat
  collection.

Do not duplicate these rules in frontend code or build a competing service. Important missing
workflows are called out under [decisions](#decisions-to-agree-before-feature-work).

### Existing HTTP API

All paths below are implemented under the `/api/v1` prefix:

| Endpoint | Authentication | Current behavior |
|---|---|---|
| `GET /api/v1/health` | Public | Checks database connectivity |
| `POST /api/v1/auth/login` | Public | Checks email/password and returns a JWT |
| `GET /api/v1/auth/me` | Bearer JWT | Returns the signed-in user's profile and role |
| `POST /api/v1/auth/ws-ticket` | Bearer JWT | Issues a single-use ticket, valid for 30 seconds |
| `GET /api/v1/operations/health` | Operations role | Role-protected health check only |

The WebSocket transport is `/api/v1/ws?ticket=...`; it is not an HTTP REST endpoint. The only
operations HTTP route is the health check. Restaurant listings, slots, orders, batch workflows,
delivery workflows, and pickup HTTP routes are not implemented. Proposed routes are in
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

These are role-protected placeholder workspaces, not feature screens. The login page uses the
implemented login and `/auth/me` APIs. The root route sends a signed-in user to their role home.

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

## Decisions to agree before feature work

These are real gaps in the current code, not implemented assumptions:

1. **Batch trigger and delivery fee:** `finalize_batch` accepts a caller-supplied total charge, but
   no route/job calls it. `Restaurant.base_delivery_fee` exists, but the service does not read it.
   Agree whether the base fee is the batch total and what triggers finalization. Never accept a
   client-provided authoritative fee.
2. **Submitted/rejected batches:** finalization creates `BatchStatus.CREATED`; there is no
   `REJECTED` status or rejection-reason column. Define the hand-off into `SUBMITTED`, and whether
   rejection becomes `CANCELLED`, before building the restaurant queue.
3. **Slot expiry:** joins/orders reject expired slots, but no background worker marks them
   `EXPIRED` or triggers finalization. Agree how the status transition and outstanding orders are
   handled.
4. **Capacity:** no slot capacity field or capacity rule exists. Decide whether slots are unlimited
   or approve a schema change before showing/enforcing capacity.
5. **Leave/cancel/refund:** participant leave and order cancellation services are absent. Agree
   when leaving is allowed, what happens to a participant's order, and how simulated refunds work.
6. **Payment simulation:** `PaymentStatus` lives on `Order`; there is no payment-history model or
   payment service. Decide whether the current state field is sufficient or a migration is needed.
7. **Menu categories:** `MenuItem` has no category field/table. Use a flat menu for Phase 3 or agree
   a model change; do not invent category data.
8. **Pickup credentials:** the model stores OTP/QR fields and verification exists, but a creation
   flow and student response schema are absent. Agree how credentials are generated, protected,
   returned only to the owner, and made available after arrival.
9. **Prepared item totals:** `OrderRead` has totals/statuses but no nested items; agree the response
   schema used for student detail and restaurant aggregation.
10. **Delivery delays and retries:** no delayed status, SLA, or idempotency store exists. Decide how
    delayed deliveries and duplicate mutation requests should be presented/handled without
    inventing lifecycle states.

Record decisions in a reviewed contract/documentation change before different branches implement
incompatible behavior.
