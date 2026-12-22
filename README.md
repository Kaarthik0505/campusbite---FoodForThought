# CampusBite

CampusBite is a campus-based group food ordering and batch delivery coordination platform. Students on the same campus can create or join restaurant-specific ordering slots, place and pay for their own individual orders, and have successfully paid orders automatically consolidated into a single delivery batch for central campus pickup.

> **Note:** Restaurant, payment, and delivery-fleet operations are simulated for academic/development use. Authoritative domain rules are documented in [docs/phase-3/BUSINESS_RULES.md](docs/phase-3/BUSINESS_RULES.md).

---

## Student Survey & Validation (324 Responses)

A campus survey of **324 students** validated strong demand for scheduled group ordering:
- **Group / Batch Ordering:** 269 (83%)
- **Reduced Delivery Charges / Batch Incentives:** 221 (68.2%)
- **Scheduled Food Delivery Slots:** 218 (67.3%)
- **Likelihood to use scheduled group ordering:** **4.64 / 5** average rating (97.5% rated 4 or 5)

![CampusBite Student Survey Results](docs/assets/student-survey-results.jpg)

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16, WebSockets
- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, TanStack Query, Zustand
- **Testing:** `pytest` (backend), Vitest & Playwright (frontend)
- **Infrastructure:** Docker Compose (PostgreSQL, FastAPI backend, Next.js frontend)

---

## Workspaces

| Role | Workspace | Key Capabilities |
| :--- | :--- | :--- |
| **Student** | `/student/home` | Browse platform-wide restaurants, create/join campus slots, add per-item special instructions, pay individually, track orders, and view pickup QR/OTP & CampusBite Coins |
| **Restaurant** | `/restaurant/dashboard` | Review finalized batches, accept/reject batches, reject unavailable items (triggering item-level refunds), and update preparation status (`PREPARING` → `READY`) |
| **Operations** | `/operations/dashboard` | Allocate fleet vehicles, dispatch batches, track simulated delivery routes, mark arrival at campus pickup points, and verify student pickup via QR scan or OTP |

---

## Quick Start (Docker)

1. Copy `.env.example` to `.env` and update secrets if needed:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Build and start all services:
   ```powershell
   docker compose up -d --build
   ```
3. Run database migrations and seed development demo data:
   ```powershell
   docker compose exec backend alembic upgrade head
   docker compose exec backend python -m app.db.seed
   ```
4. Open the application:
   - **Frontend:** `http://localhost:3000`
   - **Backend API Docs (Swagger):** `http://localhost:8000/docs` (or `http://localhost:8001/docs` if mapped to `8001`)
   - **Health Check:** `http://localhost:8000/api/v1/health`

> **Development Demo Accounts:** The seed script creates demo accounts for Student, Restaurant, and Operations (available via the quick-fill buttons on `/login`). Never use development demo credentials in a deployed environment.

---

## Local Development & Testing

### Backend
From `backend/`:
```powershell
pip install -r requirements.txt
python -m alembic upgrade head
python -m pytest
```

### Frontend
From `frontend/`:
```powershell
npm ci
npm run lint
npm test -- --run
```

---

## Contracts & Documentation

- **Documentation Index:** [docs/README.md](docs/README.md)
- **Business Rules:** [docs/phase-3/BUSINESS_RULES.md](docs/phase-3/BUSINESS_RULES.md)
- **Shared Implementation Contract:** [docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md](docs/phase-3/SHARED_IMPLEMENTATION_CONTRACT.md)
- **OpenAPI Contract:** [contracts/openapi/openapi.json](contracts/openapi/openapi.json)

Regenerate or verify the OpenAPI schema and TypeScript types:
```powershell
docker compose run --build --rm --no-deps -v "${PWD}:/workspace" -w /workspace backend python /workspace/scripts/export-openapi.py --check
cd frontend; npm run generate:api-types
```
