# Phase 3 integration and testing guide

This guide explains how the three feature branches can work in the same repository without
overwriting shared contracts or weakening authorization. The
[Business Rules](BUSINESS_RULES.md) are authoritative for Phase 3 behavior; the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) documents the contracts required
for integration. Feature-owned implementation may begin against these docs; pending technical
details gate only dependent behavior.

## Branch workflow

Use `develop` as the integration branch, `main` as stable, and the feature branches
`feature/student-app`, `feature/restaurant-dashboard`, and `feature/operations-dashboard`. These
instructions do not create or claim the branches exist. A separate shared-backend branch is not
required; assign a named author for each shared contract/model/migration change.

1. Start a feature branch from the agreed, up-to-date integration branch.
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
- Current models do not persist exact order-to-batch membership. This is a required coordinated
  migration before feature queries rely on finalized membership.
- `Order` currently stores `delivery_share` and constrains total to item subtotal plus that share;
  this is the prior fee-sharing model. Coordinate a reviewed order amount/payment schema for full
  per-order item, delivery, and platform fees.
- There is no failed payment state/history, refund service, coin persistence, or reward interface.
  Keep payment/refund implementation and coin crediting behind the pending decisions in the shared
  contract.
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

Add focused tests with each behavior:

- Service/unit tests for transitions and validation.
- API tests for status codes, response schemas, role guards, and owner scoping.
- Immediate individual payment result, active-slot cancellation/refund, and slot-close finalization
  with immutable exact membership; unpaid, failed, pending, and cancelled orders must not appear as
  batch members.
- Full per-order Decimal amount composition with no delivery-fee split, and reward eligibility from
  finalized paid eligible orders without assuming pending coin values.
- Restaurant acknowledgement (no rejection), preparation, and `READY` as restaurant pickup readiness,
  distinct from operations arrival at campus.
- PostgreSQL integration tests for constraints, locking, and transactions.
- WebSocket tests for envelope, recipient rooms, no pre-commit publish, and dead-socket cleanup.

## Run frontend independently

From `frontend/`:

```powershell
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
2. From repository root, export the running application's generated schema:

   ```powershell
   python scripts/export-openapi.py
   ```

3. From `frontend/`, regenerate API types:

   ```powershell
   npm run generate:api-types
   ```

4. Review the OpenAPI diff to ensure it includes only implemented routes.
5. Commit source schemas/routes, OpenAPI, generated types, tests, and contract documentation
   together or in explicitly ordered PRs.

Do not manually add planned routes to OpenAPI. WebSocket is not a REST path in OpenAPI; keep its
message and event contract in `contracts/websocket/WS_CONTRACT.md`.

## Keep one feature from breaking another

- Keep route ownership clear using [API ownership](API_OWNERSHIP.md).
- Filter reads and writes by authenticated ownership on the backend, not just frontend navigation.
- Use service functions for business rules; do not calculate authoritative fees in React.
- Preserve per-student order/payment state when grouping deliveries; charge each complete individual
  amount and do not split delivery fees.
- Persist finalized batch membership and use it in restaurant/operations queries; never substitute
  slot-wide order reads.
- Treat restaurant `READY` as packed and ready for delivery-partner collection at the restaurant;
  campus arrival is the later operations `ARRIVED` state.
- Member 1 owns immediate individual payment, active-slot cancellation/refund integration,
  slot-close finalization, permanent membership, reward eligibility/integration, and post-commit
  `batch.created`; Member 2 owns
  restaurant acknowledgement/preparation events; Member 3 owns delivery/pickup events.
- Make batch/order status changes transactional and cover rollback behavior.
- Publish WebSocket messages only after commit; subscribers refetch the server state.
- Add regression tests for existing slot, order, batch, campus, restaurant, and pickup invariants.
- Review the full changed-file list before merge. Avoid broad formatting or unrelated refactors.
- If a dependency is not merged, keep the page in an explicit placeholder/unavailable state instead
  of inventing a fake success response.

For complete stage-by-stage work see the [roadmap](IMPLEMENTATION_ROADMAP.md) and
[development checklist](DEVELOPMENT_CHECKLIST.md).
