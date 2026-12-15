# Team structure

CampusBite has three feature owners working in one repository and one modular FastAPI application.
The branch split is a collaboration boundary, not a deployment boundary.

| Member | Feature ownership | Frontend ownership | Backend ownership |
|---|---|---|---|
| Member 1 | Student discovery, menus, slots, individual orders, checkout state, tracking, pickup credential display | `frontend/app/(student)/student/`, student-owned common components | Proposed student APIs in `contracts/api/API_CONTRACT.md`; student-owned services/routes after contract review |
| Member 2 | Restaurant batch review and food preparation updates | `frontend/app/(restaurant)/restaurant/` | Proposed restaurant batch APIs; enforce assigned-restaurant ownership |
| Member 3 | Operations overview, simulated delivery assignment/dispatch/arrival, pickup verification | `frontend/app/(operations)/operations/` | Proposed operations APIs; enforce Operations role on every write |

## Shared ownership

The shared baseline owner is `feature/shared-backend`. It maintains authentication, database
migrations, shared models/schemas, API and WebSocket contracts, OpenAPI/type generation, Docker,
and shared frontend infrastructure. Feature owners propose changes to shared files rather than
independently redefining the same model or status enum.

The `develop` branch is the integration point. Feature work starts from it and reaches it through
reviewed PRs. `main` remains releaseable. See [CONTRIBUTING.md](../../CONTRIBUTING.md) for branch
and migration procedures.

## Collaboration cadence

Before feature implementation, each member reviews the proposed API/WebSocket contract and records
any shape changes in a contract PR. For cross-feature workflows (batch finalization, restaurant
acceptance, and pickup arrival), the producing owner and consuming owner agree on event timing,
visibility, and error semantics before implementation.

All payment handling, restaurant operations, and delivery-partner activity remain simulated.
