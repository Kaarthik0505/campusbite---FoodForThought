# Member 3: operations dashboard guide

Member 3 owns the global operations dashboard, simulated delivery assignment and progress, and
order-specific pickup verification. Operations consumes finalized batches through permanent
`orders.batch_id` membership. Restaurant `READY` means packed and available for fleet-vehicle pickup; it
does not mean the batch has arrived at campus.

See the [authoritative Business Rules](BUSINESS_RULES.md), the [shared implementation
contract](SHARED_IMPLEMENTATION_CONTRACT.md), and the [API ownership reference](API_OWNERSHIP.md).

## 1. Current implementation

- Every operations API route requires the `OPERATIONS` role. Operations users are global; filters
  are not authorization boundaries.
- The dashboard and batch queue are under
  [`frontend/app/(operations)/operations/`](../../frontend/app/(operations)/operations/).
- Fleet assignment is simulated and stored in `DeliveryAssignment` and `DeliveryTracking`; there is
  no external delivery provider or live GPS integration.
- Dispatch and arrival update only permanent batch members. Arrival creates pickup records for the
  batch's orders.
- Pickup verification checks exactly one OTP or QR credential against the order ID in the path.
  Successful verification collects that order; when it is the last uncollected member, the batch
  and assignment are completed in that same transaction.
- The owner-only pickup credential read API is outside Member 3's operations endpoints. The
  `pickup.available` event is a credential-free notification, not credential delivery.
- A `READY` batch exposes a read-only manifest. Capacity uses positive abstract load units:
  menu-item mappings are configurable and snapshotted onto new order items. Existing orders retain
  their original snapshots.
- Operations configures global vehicle-class count limits and capacity ranges, while fleet vehicles
  are associated with individual campuses. The dashboard recommends the smallest compatible
  available vehicle but requires an operator to select and confirm it.
- Assignment rechecks the committed order load, class configuration and vehicle availability under
  row locks. The transaction reserves the vehicle, creates the one-assignment-per-batch record,
  moves the batch to `ASSIGNED` and snapshots route/tracking state. Repeating the same assignment is
  idempotent; a competing or stale vehicle selection conflicts.
- The simulator advances the vehicle from the operations hub to the restaurant. Dispatch is rejected
  until the vehicle reaches the restaurant; operations then marks it in transit and the simulator
  advances it to campus. Campus arrival remains a separate operation and releases the vehicle.
  Schematic fallback locations are identified as simulated; they do not represent live GPS or road
  routing.
- The movement scheduler advances only backend tracking sessions; route completion does not bypass
  pickup verification or batch completion.

## 2. Operations API and lifecycle

All paths below are under `/api/v1` and require the `OPERATIONS` role.

| Endpoint | Behavior |
|---|---|
| `GET /operations/overview` | Global persisted totals and status counts for campuses, batches, assignments, and orders |
| `GET /operations/batches` | Batch-summary array; supports optional `status`, `page` (default 1), and `page_size` (default 20, maximum 100). The response does not include a total-count envelope. |
| `GET /operations/batches/{batch_id}` | Batch detail, assignment details, and pickup-point context; unknown IDs return 404. |
| `GET /operations/fleet/campuses`, `/fleet/classes`, `/fleet/vehicles`, `/fleet/menu-items` | Read configuration choices, class limits/counts, vehicle inventory, and menu-item load mapping. |
| `POST /operations/fleet/classes`, `PATCH /operations/fleet/classes/{vehicle_type}` | Create or update global class fleet-count and load-capacity limits; reject limits that conflict with active inventory. |
| `POST /operations/fleet/vehicles`, `PATCH /operations/fleet/vehicles/{vehicle_id}` | Add or configure campus vehicles inside class limits; reserved vehicles cannot be modified. |
| `PATCH /operations/menu-items/{menu_item_id}/load` | Update a positive abstract load-unit mapping for future orders only. |
| `GET /operations/batches/{batch_id}/fleet-manifest` | Read-only item manifest, load aggregation, route source, and currently compatible vehicle options; requires `READY`. |
| `POST /operations/batches/{batch_id}/allocation/assign` | Accepts `{ "vehicle_id": n }`; explicitly confirms one currently available fitting vehicle and atomically initializes assignment/tracking. |
| `GET /operations/batches/{batch_id}/tracking` | Read committed vehicle, capacity and route progression. |
| `POST /operations/batches/{batch_id}/tracking/advance` | Advance one simulation step; normal progress is driven by the background scheduler. |
| `POST /operations/batches/{batch_id}/dispatch` | Requires an `ASSIGNED` batch and a vehicle at the restaurant; sets the batch to `DISPATCHED`, assignment to `PICKED_UP`, and member orders to `DISPATCHED`. |
| `PATCH /operations/batches/{batch_id}/assignment/status` | Accepts only `{ "status": "IN_TRANSIT" }`; requires dispatch and valid assignment progress. |
| `POST /operations/batches/{batch_id}/arrival` | Requires a `DISPATCHED` batch and a vehicle that has reached campus; marks the batch, assignment, and eligible member orders arrived and creates pickup records. |
| `POST /operations/orders/{order_id}/pickup/verify` | Accepts exactly one of `otp_code` or `qr_token`; verifies and collects the specific arrived order; invalid credentials return 403. |

Lifecycle conflicts return 409 and request validation errors return 422. Dispatch, arrival, and
pickup use dedicated actions; the assignment-status PATCH is not a general lifecycle update.

## 3. Frontend and live updates

The operations dashboard, batch list, and batch detail live in the operations route group. The
operations API client is `frontend/services/api/operations.ts`; generated API contracts are kept
in sync through the commands below.

`OperationsEventsBridge` subscribes operations users to the role room and relevant batch, campus,
and restaurant rooms. It refreshes operations queries for `batch.created`, `batch.updated`,
`batch.ready`, `fleet.allocated`, `fleet.progress`, `delivery.assigned`, `delivery.dispatched`,
`delivery.arrived`, and `pickup.completed`. `pickup.available` is sent privately to the order owner
and does not contain a credential. `batch.ready` also targets the operations role room so newly
ready batches trigger a refresh even before the operations client has subscribed to that batch's
entity room.

## 4. Events and shared ownership

Delivery and batch events are published after the corresponding database commit to batch,
restaurant, campus, and operations rooms. `pickup.available` is private to the order owner;
`pickup.completed` is sent to the order room. Event payloads must not include OTPs, QR tokens, or
partner contact details.

Fleet allocation is vehicle-only: selecting a vehicle does not assign or reserve a named delivery
partner. Nullable partner fields and the partner directory remain only for compatibility with the
legacy assignment model and are not used by the capacity-aware allocation flow.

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
