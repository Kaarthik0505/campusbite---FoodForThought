# Phase 3 integration and testing guide

This guide explains how the three feature branches can work in the same repository without
overwriting shared contracts or weakening authorization. The
[Business Rules](BUSINESS_RULES.md) are authoritative for Phase 3 behavior; the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) documents the contracts required
for integration. Feature-owned implementation may begin against these docs; pending technical
details gate only dependent behavior.

## Branch workflow

Use `main` as the sole integration branch. Batch 3C is implemented on
`feature/student-batch-finalization`; do not create or use `develop` or merge stale feature branches.
A separate shared-backend branch is not required; assign a named author for each shared
contract/model/migration change.

1. Start a feature branch from the agreed, up-to-date `main` branch.
2. Keep commits scoped to the owned feature files.
3. Sync from the integration branch regularly using the team's agreed merge/rebase policy.
4. Open a pull request early when a shared API, model, event, or router change is needed; do not
   wait until the entire feature is built.
5. Ask the other feature owner to review cross-feature behavior. Shared-file changes require review
   from every affected member and the technical lead.
6. Merge through reviewed PRs; do not push directly to `main` or integration.

## Shared files require coordination

Always notify affected members before changing:

- `backend/app/models/`
- `backend/app/schemas/`
- `backend/app/api/v1/router.py`
- `backend/alembic/`
- `backend/app/services/` when behavior is shared
- `backend/app/websocket/` or `backend/app/schemas/websocket.py`
- `contracts/`, OpenAPI output, generated API types
- `frontend/components/common/`, shared API/WebSocket clients, auth store, or common types
- `docker-compose.yml`, environment contracts, or contribution rules

Agree the shape first, name one change owner, and land dependent changes in a clear order. A conflict
in a shared file is not resolved by discarding another feature's behavior; discuss the intended
contract and test both workflows.

### Migration conflicts

- Never edit an already-applied migration.
- Batch 3C migration `h7b3c9d1e4f6` adds nullable `orders.batch_id` with
  slot/campus/restaurant consistency and PostgreSQL membership immutability protection. Queries must
  consume that permanent membership. Never backfill legacy membership by assigning every order in a
  slot to an old batch.
- Batch 3A replaces the legacy `delivery_share` total formula with
  `items_subtotal + direct_item_tax_total + shared_item_charge_amount + delivery_fee + platform_fee`;
  preserve existing totals with zero-default tax/charge migration values. Delivery fee is the
  restaurant's full configured base fee per order; platform fee is configured server-side and
  defaults to ₹0.00.
- Batch 3B preserves failed payment attempts, idempotency, active-slot cancellation, and full-refund
  history. Migration `i8f4c2b9d1a0` adds original-payment association, refund scope, order-time tax/
  shared-charge snapshots, and immutable item allocations. Multiple partial refunds can occur after
  slot closure; only a successful full refund makes the order `CANCELLED` / `REFUNDED`. The simulator
  is backend-controlled; do not introduce a real provider or accept a client-declared outcome. New
  idempotency keys are globally unique; `f5a1d9e7c432` preserves historical duplicate keys in their
  original order/type scopes for exact replay. Only non-cancelled `PAID` orders qualify for Batch 3C;
  fully refunded orders are ineligible.
- No coin ledger or reward interface exists. Keep reward values and tiers pending; reward eligibility
  uses the exact successfully paid members in a finalized batch.
- Coordinate one migration author and one revision branch at a time.
- If independent feature branches both need schema work, agree the merge order and regenerate a new
  migration from the integrated model state.
- Test upgrade, downgrade, and re-upgrade in a disposable PostgreSQL schema. Do not test downgrade
  against the persistent development database.

## Run and test backend independently

From `backend/`, configure `CAMPUSBITE_DATABASE_URL` for local development and run:

```powershell
python -m alembic upgrade head
python -m pytest -q
```

For the full PostgreSQL-specific suite, set `CAMPUSBITE_TEST_DATABASE_URL` to a disposable
PostgreSQL 16 database published on `127.0.0.1:5433`, then run:

```powershell
python -m pytest -q
```

`backend/tests/conftest.py` creates a process-named temporary schema and drops it after the run. Do
not point the test URL at the persistent development database. PostgreSQL is required for partial
indexes, composite constraints, and `SELECT ... FOR UPDATE` behavior.

The managed slot-event scheduler starts with the FastAPI lifespan and polls every
`CAMPUSBITE_SLOT_SCHEDULER_INTERVAL_SECONDS` (default 15 seconds). Tests using `TestClient` disable
the production scheduler unless a lifecycle test explicitly exercises it. The scheduler persists
reminders and expiry events to the same PostgreSQL transaction as the corresponding state change;
the WebSocket dispatcher claims pending outbox rows in short transactions and performs network
broadcasts only after releasing database locks.

Add focused tests with each behavior:

- Service/unit tests for transitions and validation.
- API tests for status codes, response schemas, role guards, and owner scoping.
- Batch 3A order creation/read ownership, price/name snapshots, fee calculation, and multiple orders
  per participant/slot.
- Batch 3B payment attempt/refund history, idempotency, active-slot cancellation, and closure races.
- Batch 3B idempotency key binding across user/order/type/amount, unexpected client-field rejection,
  same-key concurrency, and concurrent refund serialization. Verify that migration downgrade
  refuses failed, successful, or refund history without changing rows; exercise empty-history
  downgrade and re-upgrade only in a disposable PostgreSQL database. Verify cross-column current/
  legacy key reservation with direct SQL and ORM inserts, concurrent mismatched requests, and
  concurrent replay of duplicate legacy keys in separate valid scopes. Include legacy duplicate keys
  across orders and attempt types, replay each original scope, and verify a new key remains globally
  unique.
- Item refund service tests: one and multiple item refunds; direct-tax and shared-charge snapshots;
  integer-paise largest-remainder allocation and stable ties; all-items-rejected full refund;
  duplicate operation replay; failed-refund retry with a new key; original successful-payment
  association; cumulative refund cap; concurrent different-item refunds; and existing student
  cancellation/full-refund regression. Run locking, migration, and concurrency cases on PostgreSQL;
  SQLite results are not a substitute.
- Batch 3C slot-close finalization with immutable exact membership; unpaid, failed, pending, and
  cancelled orders must not appear as batch members; zero eligible orders close without a batch.
  Finalization persists `batch.created` in the same transaction and submits the batch before
  post-commit delivery through the outbox.
- Full per-order Decimal amount composition with no delivery-fee split, and reward eligibility from
  finalized paid eligible orders without assuming pending coin values.
- Restaurant acknowledgement (no rejection), preparation, and `READY` as restaurant pickup readiness,
  distinct from operations arrival at campus.
- PostgreSQL integration tests for constraints, locking, and transactions.
- PostgreSQL concurrency tests for reminder creation, outbox claims, join/leave locking, and retry
  behavior; test migration downgrade/re-upgrade only in a dedicated disposable schema, never the
  persistent development schema.
- WebSocket tests for envelope, recipient rooms, no pre-commit publish, and dead-socket cleanup.

## Run frontend independently

From `frontend/`:

```powershell
npm test
npm run lint
npx tsc --noEmit
npm run build
```

Use the shared `apiRequest`/`authApi`, `useAuthStore`, `RoleGuard`, common state components, and
`useCampusBiteWebSocket`. Do not build a feature's private duplicate of shared infrastructure.

## Test full system with Compose

From the repository root, copy `.env.example` to `.env` for local development and then:

```powershell
docker compose config
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

Check `http://localhost:3000`, `http://localhost:8000/api/v1/health`, and the protected API using
valid development accounts. Compose binds database/backend/frontend to `127.0.0.1`; do not change
bindings to all interfaces. Use demo seed accounts only in development. Run the PostgreSQL test
suite from the host with `CAMPUSBITE_TEST_DATABASE_URL` pointed at a disposable test database, as
described above; do not run it against the Compose development database.

Stop only the CampusBite services when finished with `docker compose down`. Do not use
`docker compose down -v` on a database with data unless the owner explicitly approved deleting that
data.

## OpenAPI and TypeScript types

When backend routes/schemas change:

1. Implement and test the actual API first.
2. From repository root, export the application's generated schema inside the pinned backend
   container environment. `backend/requirements.lock` pins the runtime used by both the app image
   and this export command:

   ```powershell
   docker compose run --build --rm --no-deps -v "${PWD}:/workspace" -w /workspace backend python /workspace/scripts/export-openapi.py
   ```

3. From `frontend/`, regenerate API types:

   ```powershell
   npm run generate:api-types
   ```

4. From repository root, run the structural consistency check in the same pinned environment:

   ```powershell
   docker compose run --build --rm --no-deps -v "${PWD}:/workspace" -w /workspace backend python /workspace/scripts/export-openapi.py --check
   ```

5. Review the OpenAPI diff to ensure it includes only implemented routes.
6. Commit source schemas/routes, OpenAPI, generated types, tests, and contract documentation
   together or in explicitly ordered PRs.

Do not manually add planned routes to OpenAPI. WebSocket is not a REST path in OpenAPI; keep its
message and event contract in `contracts/websocket/WS_CONTRACT.md`.

## Batch 3A implementation validation — 2026-12-17

These results apply to the current uncommitted Batch 3A worktree and do not imply live browser
acceptance or payment/finalization implementation.

### Automated validation

- Backend suite against PostgreSQL 16 using the test harness's temporary schema: **99 passed**.
- SQLite fallback suite: **93 passed, 6 PostgreSQL-only tests skipped**.
- Order API tests cover server-derived pricing, fee arithmetic, immutable item snapshots, active
  participation, locked/expired slots, cross-campus access, unavailable/mixed-restaurant items,
  owner-only reads, multiple orders, role guards, and rollback.
- Frontend ESLint, TypeScript check, and production build passed.
- OpenAPI export and generated TypeScript API types passed.
- Migration `d3c7b9a2e615` upgrade, legacy-data backfill, downgrade, re-upgrade, and `alembic check`
  passed in a disposable PostgreSQL schema. The shared development schema was not migrated or
  downgraded.
- The development database remains at `b7d5f3a2c841`; code head is `d3c7b9a2e615`. It contains
  10 slots, 0 orders, 0 batches, 3 reminder rows, and 7 outbox rows. Expired slot #39 remains.
- Docker Compose validation and `git diff --check` passed.

### Live browser acceptance

- Batch 3A order/cart workflows were not tested in a live browser.
- No live order creation or fee display should be reported as passed.

Batch 1/2 live-browser observations and their unverified multi-account scenarios remain in the
separate acceptance snapshot below; automated PostgreSQL/WebSocket coverage does not replace them.

## Keep one feature from breaking another

- Keep route ownership clear using [API ownership](API_OWNERSHIP.md).
- Filter reads and writes by authenticated ownership on the backend, not just frontend navigation.
- Use service functions for business rules; do not calculate authoritative fees in React.
- Preserve per-student order/payment state when grouping deliveries; charge each complete individual
  amount and do not split delivery fees.
- Member 1 owns refund calculation, payment association, append-only refund history, idempotency,
  and cumulative accounting. Member 2 stages item rejection/reason and calls the internal service;
  its student notification requires a separately agreed order-scoped event contract.
- Persist finalized batch membership and use it in restaurant/operations queries; never substitute
  slot-wide order reads.
- Treat restaurant `READY` as packed and ready for delivery-partner collection at the restaurant;
  campus arrival is the later operations `ARRIVED` state.
- Member 1 owns Batch 3A individual orders, Batch 3B simulated payment/active-slot cancellation,
  full and item-level refund accounting, and Batch 3C slot-close finalization, permanent membership, reward eligibility, and
  post-commit `batch.created`; Member 2 owns
  restaurant acknowledgement/preparation events; Member 3 owns delivery/pickup events.
- Make batch/order status changes transactional and cover rollback behavior.
- Publish WebSocket messages only after commit; subscribers refetch the server state.
- Add regression tests for existing slot, order, batch, campus, restaurant, and pickup invariants.
- Review the full changed-file list before merge. Avoid broad formatting or unrelated refactors.
- If a dependency is not merged, keep the page in an explicit placeholder/unavailable state instead
  of inventing a fake success response.

## Member 1 Batch 1/2 acceptance snapshot — 2026-12-17

This status distinguishes automated coverage from live browser acceptance. A passing test suite is
not full multi-account website acceptance.

### Automated validation

- Full backend suite against PostgreSQL 16 in a disposable test schema: **87 passed**, with one
  Starlette/httpx deprecation warning.
- Coverage includes platform-wide restaurant/menu access, availability and role checks; campus
  slot isolation, duration bounds, creator participation, duplicate/concurrent membership,
  active-slot leave/expiry, campus-scoped event routing, transactional expiry/reminder persistence,
  private reminder delivery, retry/idempotency, and concurrent outbox claims.
- Frontend ESLint, `npx tsc --noEmit`, and production build passed.
- OpenAPI export and generated TypeScript regeneration passed.
- Alembic current/head: `b7d5f3a2c841`; `alembic check` reported no new upgrade operations.
- The reminder/outbox migration upgrade, downgrade, and re-upgrade were tested in a disposable
  PostgreSQL schema; the persistent development database was not downgraded.
- Docker Compose configuration and `git diff --check` passed.

### Live browser observations

- The North Student browser session showed both active restaurant cards. The development database
  contains 24 menu items for each demo restaurant; this is not a full item-by-item multi-account
  menu acceptance.
- A live slot detail showed the final-window reminder. For slot #41, the scheduler persisted the
  reminder/outbox row while the browser was on the home page and no slot API request followed the
  test-window start. The pending event survived a backend restart and was delivered after the
  North Student reconnected; the reminder and outbox target IDs matched. Slot #39 remains preserved
  as `EXPIRED`.

### Live multi-account scenarios not verified

- A second same-campus student joining and leaving a slot.
- Browser-level duplicate-join behavior.
- Live notification isolation for nonparticipants.
- Full multi-account reminder visibility.
- Duplicate-notification behavior after reconnect beyond the single verified reminder delivery
  case.

The corresponding authorization, duplicate/concurrency, private-room, retry, and idempotency
behaviors have automated PostgreSQL/WebSocket coverage, but these tests do not replace the live
browser checks above. No standalone acceptance report was present; this section is the current
record. Do not mark the unverified scenarios as passed.

For complete stage-by-stage work see the [roadmap](IMPLEMENTATION_ROADMAP.md) and
[development checklist](DEVELOPMENT_CHECKLIST.md).

## Batch 3B implementation validation

These results cover individual simulated payment, attempt history, active-slot cancellation/refunds,
and Batch 3A regressions. They do not cover Batch 3C membership/finalization or live browser
acceptance.

- Full backend suite against an isolated disposable PostgreSQL 16 instance: **108 passed**.
- SQLite fallback: **100 passed, 8 PostgreSQL-only tests skipped**.
- PostgreSQL coverage includes successful/failed attempts, retries and idempotent replay, server
  amount derivation, owner checks, closed-slot denial, unpaid cancellation/leave, full and failed
  refunds, refund replay, eligibility, concurrent payment serialization, and payment/finalization
  row-lock ordering.
- Migration `e4b8c6d1a930` upgraded from the prior head, downgraded to `d3c7b9a2e615`, re-upgraded,
  and passed `alembic check` in a disposable PostgreSQL database. The append-only trigger was
  verified to reject an attempt update. No migration was run against the development database.
- Frontend ESLint, TypeScript check, and production build passed. No frontend test runner is
  configured in this repository.
- OpenAPI export, generated TypeScript API types, Docker Compose configuration, and `git diff
  --check` passed.
- Live browser verification was not performed.
- The development database's read-only Alembic revision was `b7d5f3a2c841`; repository migration
  head is `e4b8c6d1a930`. They must not be treated as the same state.

## Batch 3B idempotency and downgrade follow-up

Validation for the idempotency binding, safe downgrade, and concurrent-refund fixes:

- Full backend suite on a disposable PostgreSQL 16 instance: **124 passed**.
- SQLite fallback: **109 passed, 15 PostgreSQL-only tests skipped**.
- PostgreSQL concurrency coverage includes two independent sessions using the same payment key and
  two simultaneous full-refund cancellations; each race records at most one successful attempt.
  The refund test verifies the original payment amount, final `CANCELLED`/`REFUNDED` state, same
  successful refund result for the second request, and append-only trigger behavior.
- Migration tests cover an empty-history downgrade/re-upgrade and refused downgrades with failed
  payment, successful payment, and successful refund history. Refused operations leave every
  attempt field and the append-only trigger unchanged. The idempotency migration backfill was
  exercised with an existing failed payment attempt and preserved its history and trigger.
- Alembic upgraded the disposable schema through `f5a1d9e7c432`, downgraded the empty payment
  history to `d3c7b9a2e615`, re-upgraded to head, and passed `alembic check`. The actual repository
  head is `f5a1d9e7c432`.
- Ruff, frontend ESLint, TypeScript, production build, OpenAPI export, TypeScript API generation,
  Docker Compose validation, and `git diff --check` passed.
- A read-only check of the shared development database returned `b7d5f3a2c841`. No migration or
  other database mutation was run against it.
- Live browser verification was not performed. The work remains on `feature/student-app` at
  `47d30cd`; no commit or push was made.

## Legacy idempotency compatibility follow-up

- The PostgreSQL backend suite passed: **127 passed**. SQLite fallback passed: **109 passed,
  18 PostgreSQL-only tests skipped**.
- Migration tests preserve and replay scoped legacy key collisions across different orders and
  attempt types, verify fingerprint backfill and global uniqueness for new attempts, and retain the
  existing downgrade-history guard. The complete upgrade → downgrade to `d3c7b9a2e615` → re-upgrade
  cycle and `alembic check` passed against a disposable PostgreSQL 16 container.
- Ruff, frontend ESLint, TypeScript, production build, OpenAPI export, generated TypeScript API
  types, Docker Compose validation, and `git diff --check` passed.
- A read-only check of the shared development database returned `b7d5f3a2c841`; no migration or
  other database mutation was run against it. Repository migration head is `f5a1d9e7c432`. Live
  browser verification was not performed.
