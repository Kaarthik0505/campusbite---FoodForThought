# Contributing to CampusBite

CampusBite is a single FastAPI modular monolith, a single PostgreSQL database, and a Next.js
frontend. Feature branches should add modules to this shared system; do not introduce service
boundaries, brokers, caches, or independently deployed backend applications without an architecture
decision.

## Branches and ownership

- `main`: reviewed, releaseable baseline.
- `develop`: integration branch for the current phase.
- `feature/student-app`: Member 1's student-facing work.
- `feature/restaurant-dashboard`: Member 2's restaurant workflows.
- `feature/operations-dashboard`: Member 3's operations workflows.
- `feature/shared-backend`: shared infrastructure, contracts, migrations, and cross-cutting work.

Start feature branches from `develop`, keep them focused, and merge through pull requests. Avoid
committing directly to `main` or `develop`. Rebase or merge the current `develop` branch before
requesting integration when shared schema or contract work has landed.

## Commit and pull-request rules

Use Conventional Commit prefixes, for example `feat(student): add slot discovery`,
`fix(ws): remove disconnected subscribers`, `docs(api): clarify proposed batch routes`, and
`test(db): cover order-slot constraints`.

Every pull request must describe scope, role/ownership implications, schema/API changes, and local
verification. Include screenshots only for changed user-facing presentation. Do not mix feature UI,
schema migrations, and unrelated cleanup. At least one other member reviews cross-cutting changes;
the owner of a changed feature reviews its behavior.

## Shared-file coordination

Changes to `backend/app/models/`, `backend/alembic/`, `backend/app/schemas/`, `contracts/`, or the
central API router affect multiple feature branches. Before editing these areas:

1. Agree on the data/API shape in the relevant contract document and notify all three feature owners.
2. Coordinate one migration author for a schema change. Never edit an already-applied migration;
   add a new revision and test upgrade, downgrade, and re-upgrade in a disposable PostgreSQL schema.
3. Keep model, Pydantic, OpenAPI, generated TypeScript, and service changes in one coordinated
   change set or in explicitly ordered pull requests.
4. Regenerate `contracts/openapi/openapi.json` with `python scripts/export-openapi.py`, then run
   `npm run generate:api-types` from `frontend/`.
5. Do not resolve migration conflicts by dropping, rewriting, or deleting data.

Feature owners should own their endpoint modules and frontend route groups. Shared changes belong
in `feature/shared-backend`; avoid simultaneous edits to the router, shared shell, or common
schemas where a small contract-first PR can prevent conflicts.

## Local checks

From the repository root, start the stack with `docker compose up --build`; apply migrations with
`docker compose exec backend alembic upgrade head`. The browser-facing services bind to loopback:
frontend `localhost:3000`, backend `localhost:8000`, and PostgreSQL `localhost:5433`.

Run backend tests from `backend/` with PostgreSQL configured through
`CAMPUSBITE_TEST_DATABASE_URL`. Run `npm run lint`, `npx tsc --noEmit`, and `npm run build` from
`frontend/`. Do not replace PostgreSQL integration checks with SQLite when validating PostgreSQL
constraints or locking.

Development demo accounts and local fallback credentials are for isolated local use only. Never
deploy with sample credentials or placeholder secrets.
