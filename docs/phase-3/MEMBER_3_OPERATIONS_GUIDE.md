# Member 3: operations dashboard guide

Member 3 owns the global operations dashboard, simulated delivery assignment and progress, and
order-specific pickup verification. Operations consumes finalized batches through permanent
`orders.batch_id` membership. Restaurant `READY` means packed and available for partner pickup; it
does not mean the batch has arrived at campus.

See the [authoritative Business Rules](BUSINESS_RULES.md), the [shared implementation
contract](SHARED_IMPLEMENTATION_CONTRACT.md), and the [API ownership reference](API_OWNERSHIP.md).

## 1. Current implementation

- Every operations API route requires the `OPERATIONS` role. Operations users are global; filters
  are not authorization boundaries.
- The dashboard and batch queue are under
  [`frontend/app/(operations)/operations/`](../../frontend/app/(operations)/operations/).
- Assignment is simulated and stored in `DeliveryAssignment`; there is no external delivery
  provider.
- Dispatch and arrival update only permanent batch members. Arrival creates pickup records for the
  batch's orders.
- Pickup verification checks exactly one OTP or QR credential against the order ID in the path.
  Successful verification collects that order; when it is the last uncollected member, the batch
  and assignment are completed in that same transaction.
- The owner-only pickup credential read API is outside Member 3's operations endpoints. The
  `pickup.available` event is a credential-free notification, not credential delivery.
 - Fleet allocation is backend-owned. A READY batch is prepared automatically once, based on active
  fulfillable item count, vehicle item capacity, campus, vehicle/partner availability and partner
  vehicle association. Operations sees the selected vehicle and partner and confirms them with
  `Assign partner`.
 - Confirmation atomically reserves the selected vehicle and partner, creates the existing
  one-assignment-per-batch record, moves the batch to `ASSIGNED`, and initializes tracking.
  Allocation is retried safely after failures and confirmation does not create duplicate assignments.
 - The movement scheduler advances only backend tracking sessions; route completion sets tracking
  ARRIVED and does not bypass pickup verification or batch completion.

## 2. Operations API and lifecycle

All paths below are under `/api/v1` and require the `OPERATIONS` role.

| Endpoint | Behavior |
|---|---|
| `GET /operations/overview` | Global persisted totals and status counts for campuses, batches, assignments, and orders |
| `GET /operations/batches` | Batch-summary array; supports optional `status`, `page` (default 1), and `page_size` (default 20, maximum 100). The response does not include a total-count envelope. |
| `GET /operations/batches/{batch_id}` | Batch detail, assignment details, and pickup-point context; unknown IDs return 404. |
| `POST /operations/batches/{batch_id}/assignment` | Accepts `partner_name` and `partner_phone`; requires a `READY` batch and creates or updates its single simulated assignment. |
| `POST /operations/batches/{batch_id}/dispatch` | Requires an `ASSIGNED` batch; sets the batch to `DISPATCHED`, assignment to `PICKED_UP`, and member orders to `DISPATCHED`. |
| `PATCH /operations/batches/{batch_id}/assignment/status` | Accepts only `{ "status": "IN_TRANSIT" }`; requires dispatch and valid assignment progress. |
| `POST /operations/batches/{batch_id}/arrival` | Requires a `DISPATCHED` batch with a picked-up or in-transit assignment; marks the batch, assignment, and eligible member orders arrived and creates pickup records. |
| `POST /operations/orders/{order_id}/pickup/verify` | Accepts exactly one of `otp_code` or `qr_token`; verifies and collects the specific arrived order; invalid credentials return 403. |

Lifecycle conflicts return 409 and request validation errors return 422. Dispatch, arrival, and
pickup use dedicated actions; the assignment-status PATCH is not a general lifecycle update.

## 3. Frontend and live updates

The operations dashboard, batch list, and batch detail live in the operations route group. The
operations API client is `frontend/services/api/operations.ts`; generated API contracts are kept
in sync through the commands below.

`OperationsEventsBridge` subscribes operations users to the role room and relevant batch, campus,
and restaurant rooms. It refreshes operations queries for `batch.created`, `batch.updated`,
`batch.ready`, `delivery.assigned`, `delivery.dispatched`, `delivery.arrived`, and
`pickup.completed`. `pickup.available` is sent privately to the order owner and does not contain a
credential. `batch.ready` also targets the operations role room so newly ready batches trigger a
refresh even before the operations client has subscribed to that batch's entity room.

## 4. Events and shared ownership

Delivery and batch events are published after the corresponding database commit to batch,
restaurant, campus, and operations rooms. `pickup.available` is private to the order owner;
`pickup.completed` is sent to the order room. Event payloads must not include OTPs, QR tokens, or
partner contact details.

Member 1 owns student order display, payment, and the owner-only pickup credential retrieval API.
Member 2 owns restaurant acknowledgement, preparation, and readiness. Coordinate changes to shared
schemas, lifecycle rules, membership, migrations, and WebSocket authorization with their owners;
do not infer batch membership from a shared slot or treat global operations access as campus-scoped.

## 5. Validation and regeneration

Run the backend operations, lifecycle, and pickup regression tests from `backend/`:

```powershell
pytest tests/test_operations.py tests/test_operations_api.py tests/test_business_rules.py
```

Run the operations UI tests, lint, and production build from `frontend/`:

```powershell
npm test
npm run lint
npm run build
```

For row-locking and concurrency coverage, configure `CAMPUSBITE_TEST_DATABASE_URL` with a
dedicated PostgreSQL 16 test database before running:

```powershell
pytest tests/test_postgres_integration.py
```

PostgreSQL-only cases are skipped when the test database URL is not configured.

From the repository root, export the backend OpenAPI schema and regenerate the frontend API types:

```powershell
python scripts/export-openapi.py
cd frontend
npm run generate:api-types
```

The API contract, generated OpenAPI, generated TypeScript, and this guide must describe the same
routes, request/response shapes, and lifecycle rules.
