# Phase 3 development checklist

Check items as they are actually completed. A checked box is a team commitment, not a claim that a
Phase 3 feature is already implemented. Follow the [authoritative Business Rules](BUSINESS_RULES.md)
and [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md).

## Common setup

- [ ] Read the [Phase 3 overview](PHASE_3_OVERVIEW.md) and your member guide.
- [ ] Read [Business Rules](BUSINESS_RULES.md); do not implement a pending value as approved.
- [ ] Read API, database, and WebSocket ownership plans.
- [ ] Read the shared implementation contract; proceed with feature-owned work while respecting
      pending decisions and coordinating shared files.
- [ ] Use `develop` as integration and `main` as stable; create `feature/student-app`,
      `feature/restaurant-dashboard`, or `feature/operations-dashboard` from latest `develop`.
- [ ] Copy `.env.example` to a local `.env`; keep secrets local and development-only.
- [ ] Validate Compose configuration and confirm all ports are loopback-bound.
- [ ] Apply migrations to the local development database.
- [ ] Run backend tests against PostgreSQL 16.
- [ ] Run frontend lint, strict typecheck, and production build.
- [ ] Confirm which proposed routes, statuses, schemas, and event payloads are approved.

## Member 1 - student application

- [ ] Reuse existing login, `/auth/me`, role guard, auth store, and shared workspace shell.
- [x] Build platform-wide restaurant discovery and active menu-item listing.
- [ ] Do not invent menu categories; use a flat menu or obtain an approved schema change.
- [x] Build slot discovery/create/join and show the actual 30-60 minute expiry.
- [ ] Enforce no fixed participant limit; do not add a capacity field or cap.
- [x] Implement the in-app reminder during the final 5–10 minutes using the managed scheduler and outbox.
- [x] Implement participant leave only while the slot is active.
- [x] Implement active-slot unpaid cancellation and paid cancellation only after a full simulated refund.
- [ ] Extend the cart only for item selection/quantity; keep prices and fee calculations on the backend.
- [ ] Create and display the student's individual order and server-priced item details.
- [x] Allow immediate simulated payment after order placement; each student pays their full individual
      item, delivery, and platform fees.
- [ ] Exclude failed, pending, unpaid, and cancelled orders at slot closure.
- [ ] Own slot-close finalization, permanent order membership, reward eligibility/integration, and
      post-commit `batch.created`.
- [x] Coordinate full per-order fee composition, payment failure representation, and paid-order
      refund mechanics; do not split the delivery fee or invent pending details.
- [ ] Calculate reward eligibility from finalized paid eligible orders; do not implement pending
      reward tiers/values/redemption/credit timing.
- [ ] Read only the current student's order and pickup credential.
- [ ] Publish/consume assigned events after commits and refetch authoritative state after reconnect.
- [ ] Add API, service, PostgreSQL, frontend, role, and cross-campus tests.
- [ ] Add tests for cancellation cutoff, payment/finalization races, and reward eligibility count.
- [ ] Update route/schema/API docs and generated types in the coordinated PR.

## Member 2 - restaurant dashboard

- [ ] Reuse existing login, restaurant `RoleGuard`, shell, API client, and socket hook.
- [ ] Scope all backend queries to authenticated `restaurant_id`.
- [ ] Build overview, incoming batch list, and assigned-restaurant batch detail.
- [ ] Aggregate `OrderItem` quantities without merging student orders.
- [ ] Show only `SUBMITTED` and later batches; acknowledge only a submitted batch.
- [ ] Query permanent finalized batch members, never all orders associated with its slot.
- [ ] Implement acknowledgement, preparation, and ready transitions; do not add batch rejection.
- [ ] Define `READY` as packed and ready for delivery-partner collection at the restaurant, not campus arrival.
- [ ] Publish `restaurant.*` and agreed `batch.updated` events after commit.
- [ ] Add cross-restaurant isolation, transition, PostgreSQL, and UI tests.
- [ ] Update API contract, OpenAPI, generated types, and member docs through review.

## Member 3 - operations dashboard

- [ ] Reuse existing login, operations `RoleGuard`, shell, API client, and socket hook.
- [ ] Confirm operations remains global or agree a campus-scope model change.
- [ ] Build overview and batch/delivery queues using persisted statuses.
- [ ] Implement simulated assignment with one assignment per batch.
- [ ] Assign only batches in restaurant `READY`; do not interpret READY as arrival.
- [ ] Implement only agreed `PICKED_UP` / `IN_TRANSIT` progress transitions.
- [ ] Implement valid dispatch and arrival transitions in one transaction.
- [ ] Propagate delivery statuses to related individual orders as agreed.
- [ ] Coordinate pickup credential creation/read with Member 1; never include credential in events.
- [ ] Reuse `verify_pickup` for order-specific, after-arrival credential verification.
- [ ] Publish delivery/pickup events only after successful commits.
- [ ] Add role, invalid transition, duplicate assignment, cross-order pickup, PostgreSQL, and UI tests.
- [ ] Update API contract, OpenAPI, generated types, and member docs through review.

## API integration

- [ ] Mark all proposed routes as NOT IMPLEMENTED until code is merged.
- [ ] Agree method/path/auth/request/response/error behavior before implementation and follow Business Rules.
- [ ] Derive owner IDs from the authenticated user; do not trust request owner IDs.
- [ ] Add Pydantic request/response schemas and endpoint tests.
- [ ] Confirm route registration has no conflicts in the shared router.
- [ ] Export OpenAPI from real application routes and inspect the diff.
- [ ] Regenerate TypeScript types from the exported OpenAPI.
- [ ] Keep API ownership and member guides in sync with actual implementation.

## Database integration

- [ ] Use existing models and services unless a documented gap requires a change.
- [ ] Get agreement before changing a shared model or schema.
- [ ] Add a coordinated persistent batch-to-order membership relation before any feature relies on finalized membership.
- [x] Add forward-only order pricing and payment-attempt migrations; preserve existing order totals
      and snapshots. Add globally bound payment idempotency fingerprints and guarded history
      downgrade. Repository head is `f5a1d9e7c432`; the development database remains at
      `b7d5f3a2c841` and has not been migrated.
- [ ] Agree the future reward persistence/interface before any coin credit is implemented; values
      and credit timing remain pending.
- [ ] Assign one migration author and avoid editing applied revisions.
- [ ] Review constraints, backfill, upgrade, downgrade, and re-upgrade behavior.
- [x] Test migrations and PostgreSQL-specific behavior in a disposable database/schema.
- [x] Run `alembic check` and PostgreSQL tests.
- [ ] Preserve individual orders, items, payment state, assignment, and pickup records.

## WebSocket integration

- [ ] Reuse the Phase 2 ticket store, endpoint, manager, envelope, and frontend hook.
- [ ] Agree producer, consumer, event fields, and room scopes for each event.
- [ ] Member 1 publishes `batch.created` only after membership and `SUBMITTED` state commit, with payload `slot_id`, `campus_id`, `restaurant_id`, `eligible_order_count`; envelope `entity_id` is the batch ID.
- [ ] Publish after commit only; assert no event is sent on rollback.
- [ ] Do not include passwords, JWTs, OTP/QR values, or unnecessary personal/payment details.
- [ ] Test cross-campus, cross-restaurant, and order ownership authorization.
- [ ] Test dead-socket cleanup, reconnect, and refetch behavior.

## Final system testing

- [x] Run the complete backend suite against PostgreSQL 16.
- [ ] Test the student-to-restaurant-to-operations-to-pickup workflow end to end.
- [ ] Test concurrent slot membership/finalization and invalid status transitions.
- [ ] Test full individual Decimal amounts with no delivery-fee splitting or reduction.
- [ ] Test reward eligibility against paid eligible batch membership without assuming pending values.
- [ ] Test individual pickup credentials and duplicate collection rejection.
- [x] Run frontend lint, `npx tsc --noEmit`, and production build.
- [x] Run `docker compose config`.
- [ ] Build/start the agreed Compose stack and verify live browser workflows.
- [ ] Check all service ports remain bound to `127.0.0.1`.
- [ ] Review OpenAPI, generated TypeScript, docs, changed files, and migration rollback.
- [ ] Confirm no feature route is described as implemented before it is merged and tested.
- [ ] Prepare a demonstration and list any remaining limitations or team decisions.

## Member 1 Batch 1/2 acceptance record

Automated PostgreSQL tests, live single-account browser observations, and multi-account acceptance
are separate evidence. See [Integration and testing](INTEGRATION_AND_TESTING.md) for the dated
verification snapshot and the live scenarios that remain unverified. Do not treat the checked
implementation items above as full multi-account browser acceptance.
