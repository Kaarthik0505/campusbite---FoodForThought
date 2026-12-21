# CampusBite Phase 3 overview

Phase 3 turns the shared CampusBite foundation into a usable student, restaurant, and operations
application. The work is split by feature, but it remains one application: one Next.js frontend,
one FastAPI backend, and one PostgreSQL database. Follow the
[authoritative business rules](BUSINESS_RULES.md) whenever another Phase 3 proposal differs.

This overview distinguishes the implemented student workflows from remaining proposed work.

## What exists today

| Area | Implemented baseline |
|---|---|
| Backend | FastAPI app, Pydantic v2 schemas, role dependency, SQLAlchemy 2 models, PostgreSQL 16, Alembic |
| Authentication | Password login, bearer JWT, current-user endpoint, server-side role guard |
| Domain services | Slot create/join/expiry, server-priced individual order creation, atomic slot finalization with permanent membership, pickup verification |
| Database | Repository migration head is `h7b3c9d1e4f6`; the shared development database revision is not asserted here |
| Frontend | Next App Router, login, shared API/WebSocket clients, student restaurant discovery/menu, campus slots, cart/order submission and order history/detail pages, guarded restaurant/operations workspaces |
| Real-time | One-use WebSocket tickets, subscription authorization, in-memory connection manager; slot expiry/reminders and `batch.created` use a PostgreSQL outbox |
| Phase 3 feature work | Member 1 Batch 1/2, Batch 3A orders, Batch 3B simulated payment/refunds, and Batch 3C finalization/membership are implemented in code; restaurant operations and delivery workflows remain unimplemented |

The [repository README](../../README.md), [system overview](../architecture/SYSTEM_OVERVIEW.md),
[API contract](../../contracts/api/API_CONTRACT.md), and
[WebSocket contract](../../contracts/websocket/WS_CONTRACT.md) are useful starting points.

## Phase 1: backend foundation

### Backend and database

The backend is a modular monolith under `backend/app/`. `app/main.py` creates the FastAPI
application and mounts the versioned router at `/api/v1`. SQLAlchemy models are registered in
`backend/app/models/`; Alembic history is in `backend/alembic/`. PostgreSQL is the source of truth
for persistent state. The Compose database uses PostgreSQL 16.

The table below summarizes repository application models. The development database was separately
observed at `b7d5f3a2c841`; do not infer that current repository migrations have been applied there. The
[ER diagram](../database/ER_DIAGRAM.md) documents the repository model target.

| Table | Purpose |
|---|---|
| `campuses` | Campus name, code, active flag, and central pickup-point name |
| `users` | Login identity, password hash, role, and optional campus/restaurant association |
| `restaurants` | Legacy campus association, cuisine, active flag, and base delivery fee; discovery is platform-wide |
| `menu_items` | Restaurant menu entries, price, description, and availability |
| `slots` | A campus-and-restaurant-specific group window and lifecycle |
| `slot_participants` | Student participation history, including join and leave times |
| `slot_reminders` | One persisted reminder per slot participant |
| `slot_event_outbox` | Retryable slot expiry, reminder, and batch-created events |
| `orders` | One student's order, payment state, permanent nullable batch membership, per-order fee/tax snapshots, totals, and lifecycle |
| `order_items` | Menu item, name/price/direct-tax snapshots, quantity, optional special instructions, and line total for one order |
| `payment_attempts` | Immutable individual simulated payment/refund attempts, original-payment association, refund scope, and retry/idempotency history |
| `refund_attempt_items` | Append-only item associations and saved item/shared-charge allocation for each refund attempt |
| `delivery_batches` | One consolidated batch per slot with permanent individual-order membership and lifecycle |
| `delivery_assignments` | Simulated partner details and assignment/dispatched/arrival timestamps |
| `pickup_records` | One OTP/QR record and collection state for one order |

The relationships and database constraints are shown in the
[ER diagram](../database/ER_DIAGRAM.md). `orders.payment_status` remains `PENDING`, `PAID`, or
`REFUNDED`, while `payment_attempts` preserves per-attempt success/failure/refund history. There is
no menu-category table. The app has no real payment provider. A menu category requires a
team-approved model/migration change.

### Business rules already implemented in services

Services are reusable backend functions, not HTTP endpoints. Existing service files include:

- `backend/app/services/slot_service.py`: `create_slot` validates 30-60 minutes (45 by default),
  derives campus/creator from the authenticated student, accepts active platform restaurants, and
  makes the creator the first participant. Join/leave enforce same-campus and active-slot rules.
  The managed scheduler closes expired slots and queues one reminder per active participant in the
  final 10-minute window. There is no participant limit.
- `backend/app/services/order_service.py`: `create_order` requires active slot participation,
  available items from that slot's restaurant, positive quantities, and creates an individual order
  using server-read prices and immutable item name/price/tax snapshots. It calculates the full
  per-order restaurant delivery fee and configured platform fee, marks payment pending, and does
  not initiate payment. New direct-tax/shared-charge snapshots currently default to zero.
- `backend/app/services/payment_service.py`: derives simulated payment/refund amounts from persisted
  order-time snapshots, records append-only attempts/allocations, associates every refund with its
  original successful payment, and serializes cumulative refunds against the order/payment locks.
  Member 2 invokes `refund_rejected_items`; it is not a public endpoint.
- `backend/app/services/batch_service.py`: Batch 3C locks slot → orders → payment attempts, checks
  successful persisted payment and full-refund history, persists exact membership, submits one
  batch, and inserts transactional outbox events. Empty eligible sets expire without a batch.
- `backend/app/services/pickup_service.py`: `verify_pickup` requires exactly one credential,
  matches it to the specified order after both order and batch have arrived, and prevents repeat
  collection.

Do not duplicate business rules in frontend code or build a competing service. Batch 3A creates
orders without processing payment; Batch 3B processes independent simulated payments; when the slot
closes, Member 1 selects successfully paid eligible orders and finalizes their permanent batch
membership in Batch 3C. See the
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
| `POST /api/v1/orders` | Student role | Creates a server-priced order for an active slot participant |
| `GET /api/v1/orders/me` | Student role | Returns the authenticated student's paginated order history |
| `GET /api/v1/orders/{order_id}` | Student role | Returns only the authenticated student's order and item snapshots |
| `POST /api/v1/orders/{order_id}/payments` | Student role | Initiates or replays an individual simulated payment attempt |
| `GET /api/v1/orders/{order_id}/payments` | Student role | Returns the authenticated student's attempt history |
| `POST /api/v1/orders/{order_id}/cancel` | Student role | Cancels an unpaid order or simulates a full refund before cancelling a paid order |
| `GET /api/v1/operations/health` | Operations role | Role-protected health check only |

The WebSocket transport is `/api/v1/ws?ticket=...`; it is not an HTTP REST endpoint. The only
operations HTTP route is the health check. Order and payment routes are implemented for Batch 3A/3B.
Restaurant dashboard, batch finalization, delivery workflows, rewards, and pickup HTTP routes are
not implemented. Remaining proposed routes are in
[API ownership](API_OWNERSHIP.md).

### Authentication and roles

`Role` is `STUDENT`, `RESTAURANT`, or `OPERATIONS`. A student has a `campus_id`; a restaurant
account has a `restaurant_id`; operations has neither. The backend's `get_current_user` validates
the JWT and reloads the account. `require_role(Role.X)` enforces role permissions on the server.
The browser's `RoleGuard` only protects navigation and is not an authorization boundary.

The development seed is repeatable and contains demo accounts. Those credentials and local
placeholder secrets must never be used outside development.

### Backend tests

`backend/tests/` contains health, business-rule, order API, targeted-security/database, PostgreSQL
integration, and WebSocket tests. They exercise slot duration and ownership, server-priced order
creation/read ownership, Decimal fee composition, item snapshots, authorization, pickup
credentials, PostgreSQL locking/constraints, and ticketed WebSocket behavior. Continue running
against PostgreSQL for PostgreSQL-specific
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
| `frontend/store/useCartStore.ts` | User/slot/restaurant-bound quantities and item selection only; never authoritative prices |
| `frontend/types/api.ts` | Named types derived from generated OpenAPI types |
| `frontend/types/websocket.ts` | Zod event envelope and typed subscription/event unions |

The WebSocket manager and tickets are in memory for one backend instance. A reconnect obtains a
fresh ticket and resends subscriptions. WebSocket events are best-effort notifications, not a
durable record; refetch authoritative API state after reconnect.

### Contracts and docs tooling

`scripts/export-openapi.py` exports REST OpenAPI from the FastAPI app to
`contracts/openapi/openapi.json`. Run export and `--check` through the Docker backend image so
generation uses the exact versions in `backend/requirements.lock`; this keeps Decimal schema
metadata consistent with the deployed application runtime. From `frontend/`,
`npm run generate:api-types` uses the pinned `openapi-typescript` tool to produce
`frontend/types/generated-api.ts`. The generated spec does not describe the WebSocket protocol;
event types live in the WebSocket schema and contract.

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

## Remaining implementation decisions and acceptance

The pricing, payment, cancellation, empty-slot, and permanent-membership rules are finalized in
[Business Rules](BUSINESS_RULES.md). Remaining work is implementation and verification, not policy
selection.

1. **Slot close/reminder acceptance:** a managed scheduler closes expired slots and persists final
   10-minute reminders/outbox events. Automated tests cover retry, privacy, and transaction behavior;
   the remaining live multi-account browser scenarios are listed in
   [Integration and testing](INTEGRATION_AND_TESTING.md).
2. **Payments and refunds (Batch 3B):** implemented as durable attempts/refunds and
    retry/idempotency under the finalized rules; no real payment gateway.
3. **Permanent batch membership (Batch 3C):** add nullable `orders.batch_id` with slot/campus/
    restaurant consistency, make membership immutable, coordinate slot closure, and emit events only
    after commit. Zero eligible orders close without a batch.
4. **CampusBite Coins:** tiers, values, redemption, credit timing, persistence, duplicate-credit
   protection, and the future integration interface are pending; no coin values are approved.
5. **Menu categories:** `MenuItem` has no category field/table. Do not invent category data; approve
   a model change only if required.
6. **Pickup credentials and completion:** credential creation and an owner-only student response
   are absent; agree the exact batch completion condition across all individual pickups.
7. **API/event retry details:** mutation idempotency, exact room scopes, event
    versioning, and delivery retry/delay handling need contracts without inventing states.

The finalized no-cap, independent-payment, active-slot cancellation cutoff, no-shared-fee, batch
membership, reward eligibility basis, lifecycle meanings, and ownership rules are documented in
[Business Rules](BUSINESS_RULES.md); do not reopen them in feature guides.
