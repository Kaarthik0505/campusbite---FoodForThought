# CampusBite

CampusBite coordinates individual student orders from the same campus and restaurant into a
consolidated delivery batch for one central campus pickup point. Orders, food choices, and simulated
payments remain individual. Delivery charges are shared equally, with cent remainders assigned
deterministically to the earliest confirmed order. Restaurant, payment, and delivery-partner
operations are simulated; no third-party integrations are claimed.

## Phase 1 baseline

- Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16
- Docker Compose runs one backend and one PostgreSQL database; it is not a microservices setup.
- Slots belong to one campus and restaurant. Their duration must be 30–60 minutes (45 by default).
- No promotional, restaurant-funded, or third-party discounts are part of the domain.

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
server-side role dependencies.
