# Responsibility matrix

R = responsible for implementation; A = accountable for behavior and acceptance; C = consulted;
I = informed. Shared contracts and database changes require consultation with every affected owner.

| Area | Member 1 | Member 2 | Member 3 | Shared backend |
|---|---:|---:|---:|---:|
| Student discovery, slots, individual orders/payment, and active-slot cancellation | A/R | I | I | C |
| Slot-close finalization, permanent membership, and `batch.created` | A/R | C | C | C/schema support |
| CampusBite Coins eligibility and future reward integration | A/R | I | I | C/schema support |
| Restaurant submitted-batch queue, acknowledgement, and preparation | I | A/R | C | C |
| Operations, delivery, and pickup verification | I | C | A/R | C |
| Auth, settings, and common API client | C | C | C | A/R |
| Models, migrations, and shared schemas | C | C | C | A/R |
| OpenAPI and TypeScript contract generation | C | C | C | A/R |
| WebSocket ticketing, authorization, manager | C | C | C | A/R |
| Feature event publishing after commit | A/R for slot, finalization/`batch.created`, and future reward integration if approved | A/R for restaurant acknowledgement/preparation/readiness | A/R for delivery/pickup | C |
| Student route group | A/R | I | I | C |
| Restaurant route group | I | A/R | I | C |
| Operations route group | I | I | A/R | C |
| System/ER/team documentation | C | C | C | A/R |

## Planned endpoint and route ownership

All feature endpoints listed here are **proposed Phase 3 work**, not implemented Phase 1/2 routes.
Route owners must align with the reviewed [API contract](../../contracts/api/API_CONTRACT.md).

| Owner | Proposed endpoints | Frontend routes |
|---|---|---|
| Member 1 | `GET /campuses`, `GET /restaurants`, `GET /restaurants/{id}/menu`, slot discovery/create/join/leave, individual order creation/read/cancel, own pickup credential read | `/student/home` and future student child routes |
| Member 2 | Assigned-restaurant submitted-batch queue/read, acknowledgement, preparation status updates, mark ready | `/restaurant/dashboard` and future batch detail routes |
| Member 3 | Operations overview, simulated delivery assignment/dispatch/arrival, pickup verification | `/operations/dashboard` and future delivery/pickup routes |

The implemented endpoints are `GET /api/v1/health`, `POST /api/v1/auth/login`,
`GET /api/v1/auth/me`, and `POST /api/v1/auth/ws-ticket`, plus the Operations-role-only
`GET /api/v1/operations/health` check. The shared WebSocket transport is `/api/v1/ws`. The role
layouts in Phase 2 are protected placeholders, not feature screens.

Restaurants acknowledge valid `SUBMITTED` batches and cannot reject finalized batches. `READY`
means packed and ready for delivery-partner collection at the restaurant, not arrival at campus.
Only Member 1's post-commit finalization workflow publishes `batch.created`.
Members 1/2/3 follow the branches and integration boundaries in the
[shared implementation contract](../phase-3/SHARED_IMPLEMENTATION_CONTRACT.md). Members may start
feature-owned work; shared database/API/event changes remain coordinated and must not be redefined
independently.

## Shared-file protocol

Only one change set should own a new migration revision. Changes to models, schemas, API routes,
event types, or generated contracts require a short coordination message and review by affected
members. Commit the generated OpenAPI and TypeScript outputs with their source contract updates.
