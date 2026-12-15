# Phase 3 implementation roadmap

This sequence keeps the three feature branches independent until their shared API, database, and
event boundaries are agreed. Phase 3 remains one FastAPI application and one Next.js application.

## Stage 0 - Team preparation

Each member:

1. Read the [Phase 3 overview](PHASE_3_OVERVIEW.md), assigned guide, [API ownership](API_OWNERSHIP.md),
   [database ownership](DATABASE_OWNERSHIP.md), and
   [WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).
2. Pull the latest `develop` branch and verify the current `main`/integration branch policy with the
   team. The repository currently exposes only `main` and `origin/main`; `develop` and the feature
   branches are planned names, not currently present in this checkout.
3. Set up `.env` from `.env.example` for local Compose, and use non-placeholder secrets for any
   non-development environment.
4. Check `docker compose config`, then start the local stack with `docker compose up --build`.
5. Apply migrations with `docker compose exec backend alembic upgrade head`.
6. Run backend tests against PostgreSQL and frontend lint/typecheck/build before changing code.
7. Learn the assigned route group and its dependencies; do not edit shared models, schemas, API
   router, contracts, or common UI without coordination.

## Stage 1 - Contract agreement

Before feature code is merged, agree on:

- API paths, method, auth role, request/response fields, pagination, status/error semantics.
- Which IDs are derived from the bearer-authenticated user rather than accepted from the client.
- Batch finalization trigger, the delivery-charge source, and when `CREATED` becomes `SUBMITTED`.
- Restaurant rejection behavior and how order/payment statuses are affected.
- Slot expiry, participant leave, order cancellation, and simulated refund rules.
- Pickup credential creation, owner-only response, verification path/body, and retry protection.
- Which existing WebSocket event fires after each committed operation, payload fields, and recipient
  rooms.
- Whether unresolved needs such as slot capacity, menu categories, payment ledger, rejection reason,
  or delay status truly require model changes.

Capture the agreed contract in a reviewed Markdown/OpenAPI change before parallel implementation.
The checked-in OpenAPI currently describes implemented REST routes only.

## Stage 2 - Independent development

Each owner creates a focused feature branch from the agreed integration base:

- Member 1: student discovery, slots, individual orders/payment simulation, tracking/pickup display.
- Member 2: restaurant queue, batch decisions, preparation.
- Member 3: operations queue, simulated delivery, pickup verification.

On each branch:

- Add request/response schemas and tests with the API route.
- Reuse existing services and models; add only contract-approved service logic.
- Keep each member's pages/components under their route and component ownership.
- Use common API/WebSocket clients, auth store, and state components instead of clones.
- Publish WebSocket events only after successful commits.
- Use PostgreSQL integration tests for database-specific invariants and concurrency.

Members may work independently on their feature files while a separately assigned shared owner
coordinates router registration, model/migration changes, OpenAPI, and generated types.

## Stage 3 - Integration

The intended end-to-end logical sequence is:

```mermaid
flowchart LR
  Student[Student: discover and order]
  Slot[Campus + restaurant slot]
  Batch[Shared service: finalize eligible individual orders]
  Restaurant[Restaurant: accept and prepare]
  Operations[Operations: assign, dispatch, arrive]
  Pickup[Student: collect own order]

  Student --> Slot
  Slot --> Batch
  Batch --> Restaurant
  Restaurant --> Operations
  Operations --> Pickup
```

1. Student discovers an active restaurant and its available menu.
2. Student creates or joins a restaurant-specific slot at their own campus.
3. Each student places their own individual order.
4. Orders are individually confirmed and eligible paid/confirmed orders are grouped into a
   delivery batch according to the agreed slot/batching rules.
5. Restaurant receives the submitted batch.
6. Restaurant accepts or rejects it under the agreed state policy.
7. Restaurant prepares accepted items.
8. Restaurant marks the batch ready.
9. Operations assigns a simulated delivery partner.
10. Operations dispatches the batch.
11. Delivery arrives at the central campus pickup point.
12. Each student collects their own order using its own pickup credential.
13. Each pickup record/order is updated independently.

The current service supports individual order creation, shared batch finalization for paid,
confirmed orders, exact Decimal fee splitting, and order-specific pickup verification. It does not
yet implement the API trigger, payment simulation, restaurant actions, delivery state service, pickup
credential creation, or event publishing. Resolve those boundaries before connecting the whole flow.

### Edge cases to decide and implement

| Situation | What the current code does | Team decision / safe integration behavior |
|---|---|---|
| Restaurant rejects a batch | No `REJECTED` enum value or reason field; `CANCELLED` exists | Agree status mapping, reason persistence, and order/payment consequences before route implementation |
| Slot expires | Join/order service rejects after `expires_at`; no worker marks `EXPIRED` | Agree lazy update vs scheduled job and what happens to eligible orders/finalization |
| Student leaves a slot | Participant model has `left_at`; no leave service/API | Agree cutoff, duplicate history behavior, and whether an existing order blocks leaving |
| Order is cancelled | `CANCELLED` exists and the active-order index excludes it; no cancellation service | Agree eligible states, post-finalization handling, delivery-share recalculation, and simulated refund |
| Delivery is delayed | No delay status/SLA field exists | Keep valid persisted state and show elapsed time only, or agree a model/API change; do not fabricate status |
| Invalid pickup credential | `verify_pickup` rejects wrong order credential and does not collect it | Return a clear error; keep record/order unchanged; agree attempt throttling without weakening order check |
| Duplicate event/request | Event has UUID; manager is best-effort; frontend hook does not persist dedupe state | Refetch authoritative state and make mutations safe; decide idempotency keys for retry-prone writes |
| A member feature is not integrated | Role landing remains a placeholder in Phase 2 | Keep route guarded and show explicit unavailable/empty state; do not call a fake endpoint or claim the feature exists |

## Stage 4 - System testing

Test individual features and the full workflow:

- Authentication, role guard, and server-side role authorization.
- Cross-campus student and cross-restaurant access denial.
- Concurrent slot join vs finalization on PostgreSQL.
- Slot lifecycle, capacity only if approved, participant leave, and expiry.
- Individual order identity, saved item prices, simulated payment, and cancellation/refund.
- Batch eligibility, status transitions, exact Decimal fee split, and transaction rollback.
- Restaurant isolation, accepted/rejected/preparation/ready actions.
- Delivery assignment, dispatch, arrival, and order status consistency.
- Correct WebSocket envelope, scope, publish-after-commit, cleanup, reconnect, and no secret fields.
- Pickup credential owner, order match, arrival requirement, duplicate collection denial, and audit.
- Frontend loading/error/empty states, role routes, API errors, and event refresh.

## Stage 5 - Final stabilization

1. Resolve integration conflicts and review migration upgrade/downgrade in a disposable PostgreSQL
   schema.
2. Run the complete backend suite against PostgreSQL.
3. Run frontend lint, `npx tsc --noEmit`, and production build.
4. Validate `docker compose config` and build/start the agreed local stack.
5. Export the real OpenAPI document and regenerate frontend API types after API changes.
6. Update API, database, WebSocket, and member docs to match the merged behavior.
7. Confirm no secrets, demo-only assumptions, unapproved endpoints, or migrations are included.
8. Prepare an end-to-end demo from fresh seed/migrations and document any remaining limitations.

## Phase completion

Phase 3 is ready for demonstration when the full student-to-pickup workflow runs using the actual
database, APIs, role authorization, and event contract; all tests and frontend quality gates pass;
and proposed features are no longer described as unimplemented where they have shipped.
