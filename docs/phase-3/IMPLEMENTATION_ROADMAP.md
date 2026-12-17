# Phase 3 implementation roadmap

This sequence keeps the three feature branches independent until their shared API, database, and
event boundaries are agreed. Phase 3 remains one FastAPI application and one Next.js application.
The [Business Rules](BUSINESS_RULES.md) are authoritative for lifecycle and ownership decisions.

## Stage 0 - Team preparation

Each member:

1. Read the [Phase 3 overview](PHASE_3_OVERVIEW.md), assigned guide, [API ownership](API_OWNERSHIP.md),
   [database ownership](DATABASE_OWNERSHIP.md), and
   [WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md).
2. Use `develop` as the integration branch and `main` as stable. If `develop` is absent, have the
   project lead establish it from the selected stable `main` baseline before feature branches are
   created. Start on `feature/student-app`, `feature/restaurant-dashboard`, or
   `feature/operations-dashboard`. These instructions do not create or claim the branches exist.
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
- Students initiate individual simulated payment immediately after placing an order; full
  per-order item, delivery, and platform fees apply. Do not split delivery fees.
- Member 1 owns active-slot cancellation/refund integration, slot closure, finalization, permanent
  order membership, reward eligibility/integration, and `batch.created`.
- Confirm per-order delivery/platform fee composition and payment/refund persistence where marked
  pending; do not invent fee values or failure/retry behavior.
- Confirm slot closure/reminder mechanics, while preserving the finalized expiry and final
  5–10-minute reminder requirement. Do not introduce a participant cap.
- Define whether `CREATED` is separately persisted before the batch becomes `SUBMITTED`. Only
  `SUBMITTED` is available to Member 2; publish `batch.created` only after that state is retrievable.
- Confirm the coordinated order-to-batch migration and backfill policy before feature queries are
  written. No member may substitute slot-wide queries for membership.
- Implementation of active-slot participant leave/order cancellation and paid-order refunds; the
  active-only cutoff is finalized, but refund mechanics and leave/order coupling remain pending.
- Pickup credential creation, owner-only response, verification path/body, and retry protection.
- Which existing WebSocket event fires after each committed operation, payload fields, and recipient
  rooms.
- Whether unresolved needs such as menu categories, payment attempt history, reward ledger, or delay
  status truly require model changes.

The [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md), member guides, API
ownership, and WebSocket contract document the shared boundaries. Feature owners may begin their
owned work from those contracts; unresolved technical details block only dependent behavior. The
checked-in OpenAPI currently describes implemented REST routes only.

## Stage 2 - Independent development

Each owner creates a focused feature branch from the agreed integration base:

- Member 1: student discovery, slots, individual orders/payment simulation, active-slot cancellation,
  tracking/pickup display, finalization, and reward eligibility/integration.
- Member 2: submitted-batch queue, restaurant acknowledgement, preparation.
- Member 3: operations queue, simulated delivery, pickup verification.

On each branch:

- Add request/response schemas and tests with the API route.
- Reuse existing services and models; add only contract-approved service logic.
- Keep each member's pages/components under their route and component ownership.
- Use common API/WebSocket clients, auth store, and state components instead of clones.
- Publish WebSocket events only after successful commits.
- Use PostgreSQL integration tests for database-specific invariants and concurrency.

Members may work independently on their feature files while a named shared owner coordinates router
registration, model/migration changes, OpenAPI, and generated types. Assign one author/reviewer for
each shared change; a fourth shared-backend feature branch is not required.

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
4. Each student initiates payment for their complete individual amount immediately after ordering.
   The amount includes applicable item, delivery, and platform fees; there is no shared delivery-fee
   reduction. Paid-order cancellation is possible only while the slot is active and requires refund
   handling.
5. At slot closure, Member 1 selects successfully paid eligible orders; pending, failed, unpaid, and
   cancelled orders are excluded. Member 1 persists one batch with permanent membership and makes it
   `SUBMITTED`.
6. Member 1 publishes `batch.created` after the committed batch is retrievable by the restaurant.
7. The restaurant acknowledges the valid submitted batch; rejection is not part of the workflow.
8. The restaurant prepares finalized member orders and marks the batch `READY` when packed for
   delivery-partner collection at the restaurant.
9. Operations assigns a simulated delivery partner.
10. Operations dispatches the batch.
11. Delivery arrives at the central campus pickup point.
12. Each student collects their own order using its own pickup credential.
13. Each pickup record/order is updated independently.

Batch 3A implements individual order creation/read APIs, cart/order UI, server-derived item prices,
full per-order delivery/platform fee composition, and immutable item snapshots. Its forward
migration is pending on the development database. Payment simulation and active-slot
cancellation/refunds belong to Batch 3B. Batch 3C must replace the incomplete finalizer with
slot-close selection and permanent exact membership; the current finalizer does not persist order
membership and accepts a caller-supplied delivery charge. Reward calculation/crediting, delivery
state service, pickup credential creation, and feature event publishing also remain unimplemented.

### Edge cases to decide and implement

| Situation | What the current code does | Team decision / safe integration behavior |
|---|---|---|
| Unpaid, failed, or pending payment | The finalizer selects paid/confirmed orders but cannot persist the exact selected set; payment service is absent | Exclude any order not successfully paid and eligible at slot closure; persist exact membership |
| Individual amount | Existing `Order` total is subtotal plus legacy delivery share; platform fee is absent | Agree full individual delivery/platform fee composition and payment-result persistence; never split delivery fees |
| CampusBite Coins | No reward model/service/API exists | Count only finalized paid eligible orders; tier/value/redemption/credit timing and interface are pending |
| Restaurant rejects a batch | Rejection is prohibited by the authoritative business rules | Do not implement a reject action; any exception requires explicit future approval |
| Batch becomes visible to restaurant | The current finalizer creates `CREATED`; no code transitions to `SUBMITTED` or publishes `batch.created` | Member 1 owns slot-close finalization, membership, `SUBMITTED`, and post-commit event |
| Slot closes | Managed scheduler closes slots at/after `expires_at` and persists `slot.expired`; a final-window reminder and outbox event commit together and are privately dispatched | Automated PostgreSQL tests cover persistence, retry, recipient scoping, and concurrent claims; see the live acceptance limitations in the integration guide |
| Student leaves/cancels | Active-slot leave service/API exists; order cancellation/refunds do not | Leave only while active; agree interaction with an existing order and refund mechanics for paid orders |
| Slot closes with no eligible orders | Current code does not define this case | Decide whether there is no batch or an empty batch |
| Order is cancelled | `CANCELLED` exists and the active-order index excludes it; no cancellation/refund service | Disable after closure; paid-order refund handling during active slot remains technically pending |
| Delivery is delayed | No delay status/SLA field exists | Keep valid persisted state and show elapsed time only, or agree a model/API change; do not fabricate status |
| Invalid pickup credential | `verify_pickup` rejects wrong order credential and does not collect it | Return a clear error; keep record/order unchanged; agree attempt throttling without weakening order check |
| Duplicate event/request | Event has UUID; manager is best-effort; frontend hook does not persist dedupe state | Refetch authoritative state and make mutations safe; decide idempotency keys for retry-prone writes |
| A member feature is not integrated | Role landing remains a placeholder in Phase 2 | Keep route guarded and show explicit unavailable/empty state; do not call a fake endpoint or claim the feature exists |

## Stage 4 - System testing

Test individual features and the full workflow:

- Authentication, role guard, and server-side role authorization.
- Cross-campus student and cross-restaurant access denial.
- Concurrent slot join vs finalization on PostgreSQL.
- Slot lifecycle with no participant cap, active cancellation, expiry closure, and final-window
  reminder.
- Individual order identity, saved item prices, immediate simulated payment, and active-slot
  cancellation/refund.
- Payment eligibility at slot closure, immutable batch membership, individual Decimal amount
  composition without a shared delivery-fee reduction, and transaction rollback.
- Reward eligibility count based on finalized paid eligible members without asserting pending coin
  values.
- Restaurant isolation, acknowledgement, preparation, and ready actions; no rejection workflow.
- Delivery assignment, dispatch, arrival, and order status consistency.
- Restaurant `READY` distinct from delivery `ARRIVED`; batch `COMPLETED` after the agreed
  individual-pickup completion condition.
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
