# Team structure

CampusBite has three feature owners working in one repository and one modular FastAPI application.
The branch split is a collaboration boundary, not a deployment boundary.

| Member | Feature ownership | Frontend ownership | Backend ownership |
|---|---|---|---|
| Member 1 | Student discovery, menus, slots, individual orders/payments, active-slot cancellation, tracking, pickup credential display, slot-close finalization, permanent membership, reward eligibility/integration | `frontend/app/(student)/student/`, student-owned components | Proposed student APIs and shared finalization workflow; owns `batch.created` publisher after commit |
| Member 2 | Submitted batch queue/details, restaurant acknowledgement, preparation, and READY; no rejection | `frontend/app/(restaurant)/restaurant/` | Proposed restaurant batch APIs; enforce assigned-restaurant ownership and query permanent members |
| Member 3 | Operations monitoring, simulated delivery assignment/dispatch/arrival, pickup verification/completion | `frontend/app/(operations)/operations/` | Proposed operations APIs; enforce Operations role on every write |

## Shared ownership

Shared backend responsibility covers authentication, database migrations, shared models/schemas,
API and WebSocket contracts, OpenAPI/type generation, Docker, and shared frontend infrastructure.
The team assigns one named author for each shared change; a separate `feature/shared-backend` branch
is not required. Feature owners propose shared-file changes rather than independently redefining the
same model or status enum.

`main` is the sole integration branch. Feature work starts from the agreed current `main` baseline
and reaches it through reviewed PRs. The current Batch 3C implementation is on
`feature/student-batch-finalization`; do not create or use `develop` or merge stale feature branches.
Feature branch names define code ownership, not separate services. See
[CONTRIBUTING.md](../../CONTRIBUTING.md) for branch and migration procedures.

## Collaboration cadence

Members may begin feature-owned work against the documented Business Rules and shared implementation
contract. Before implementing dependent API mutations, each member reviews the proposed API/WebSocket
shapes and records required changes in a contract PR. For cross-feature workflows (batch
finalization, restaurant acknowledgement, and pickup arrival), producing and consuming owners
coordinate timing, visibility, and error semantics before integration.

All payment handling, restaurant operations, and delivery-partner activity remain simulated.
