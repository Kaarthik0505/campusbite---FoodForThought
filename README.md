# CampusBite

CampusBite coordinates individual student orders from the same campus and restaurant into a
consolidated delivery batch for one central campus pickup point. Orders, food choices, and simulated
payments remain individual. Each student pays their full individual order amount, including the
applicable delivery and platform fees; there is no shared delivery-fee reduction or promotional
subsidy. Successfully paid eligible orders are permanently grouped into a delivery batch.
Restaurant, payment, and delivery-partner operations are simulated; no third-party integrations are
claimed. [Phase 3 Business Rules](docs/phase-3/BUSINESS_RULES.md) are the authoritative source for
the finalized business model and pending implementation details.

## Phase 1 baseline

- Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16
- Docker Compose runs one backend and one PostgreSQL database; it is not a microservices setup.
- Slots belong to one campus and restaurant. Their duration must be 30–60 minutes (45 by default).
- No promotional, restaurant-funded, or third-party discounts are part of the domain.
- A student can initiate payment immediately after placing an individual order; only successfully
  paid eligible orders are included when the slot closes.
- CampusBite Coins are planned group rewards based on finalized paid-order count; tiers, values,
  redemption, and credit timing remain pending.

## Run locally with Docker

1. Copy `.env.example` to `.env` and replace the development secrets.
2. Run `docker compose up --build`.
3. Apply the migration with `docker compose exec backend alembic upgrade head`.
4. Open `http://localhost:8000/docs` or `http://localhost:8000/api/v1/health`.

The database URL in `.env.example` is intended for Compose networking (`db` hostname).
For host-run commands, use `localhost` and the published PostgreSQL port.
Compose publishes the backend and database on localhost only (ports 8000 and 5433). Outside
development, startup rejects placeholder JWT signing secrets and database passwords.

## Backend development

From `backend/`, install `requirements.txt`, set `CAMPUSBITE_DATABASE_URL`, then run:

```powershell
python -m alembic upgrade head
python -m pytest
```

For a disposable local environment, run `python -m app.db.seed` after migrations. The seed script
creates demo accounts with a development-only shared password; never use those credentials in a
deployed environment.

## Authentication

`POST /api/v1/auth/login` returns a bearer access token. Send it as
`Authorization: Bearer <access_token>` to `GET /api/v1/auth/me`. Authorization is enforced by
server-side role dependencies. For WebSockets, request a one-use ticket from
`POST /api/v1/auth/ws-ticket`; do not put the long-lived bearer token in the socket URL.

## Phase 2 frontend and contracts

The shared App Router skeleton is available at `http://localhost:3000`. It includes login and
role-protected placeholder workspaces; student, restaurant, and operations feature pages and REST
endpoints are not implemented. Browser API/WS URLs use localhost. The frontend server uses
`INTERNAL_API_URL=http://backend:8000/api/v1` for container-to-container calls.

See [docs/README.md](docs/README.md) for team, architecture, database, REST, and WebSocket contract
documentation. Generate and check the API contract in the pinned backend container environment:

```powershell
docker compose run --build --rm --no-deps -v "${PWD}:/workspace" -w /workspace backend python /workspace/scripts/export-openapi.py
docker compose run --build --rm --no-deps -v "${PWD}:/workspace" -w /workspace backend python /workspace/scripts/export-openapi.py --check
```

From `frontend/`, run `npm run generate:api-types` to update the TypeScript API types from that
contract.

The [Phase 3 implementation blueprint](docs/phase-3/PHASE_3_OVERVIEW.md) and
[shared implementation contract](docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md) assign feature
ownership and integration boundaries to the student, restaurant, and operations members. Feature
APIs and screens remain plans, not implemented application behavior.
