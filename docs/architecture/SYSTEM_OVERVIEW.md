# System overview

CampusBite is a modular monolith: one Next.js application, one FastAPI application, and one
PostgreSQL database. The restaurant, payment, and delivery partner activities are simulated.
There are no microservices, Redis, Kafka, or external provider SDKs.

## Runtime shape

```mermaid
flowchart LR
  Browser[Browser: Next.js App Router]
  Frontend[Frontend container<br/>port 3000]
  Backend[FastAPI modular monolith<br/>REST + WebSocket]
  DB[(PostgreSQL 16)]
  TicketStore[In-memory one-use<br/>WebSocket ticket store]
  RoomManager[In-memory room manager]

  Browser -->|localhost:3000| Frontend
  Browser -->|NEXT_PUBLIC_API_URL<br/>localhost:8000/api/v1| Backend
  Browser -->|NEXT_PUBLIC_WS_URL<br/>ws://localhost:8000/api/v1/ws| Backend
  Frontend -->|INTERNAL_API_URL<br/>http://backend:8000/api/v1| Backend
  Backend --> DB
  Backend --> TicketStore
  Backend --> RoomManager
```

Compose binds frontend, backend, and PostgreSQL to `127.0.0.1`. Browser-facing URLs use localhost;
server-side frontend calls inside Compose use the `backend` service hostname. Only `NEXT_PUBLIC_*`
configuration is exposed to browser code. Database URLs and internal service URLs remain server-side.

## Authentication and real-time transport

REST login returns a short-lived JWT used as a bearer token. The browser requests
`POST /api/v1/auth/ws-ticket` with that bearer token, then connects to `/api/v1/ws?ticket=...`.
The opaque ticket expires after 30 seconds and is consumed once. The ticket store is process-local:
this design is intentionally for the current single-backend-instance deployment. Multiple worker
processes or replicas require a shared ticket/session design before scaling.

The WebSocket manager uses in-memory room membership. Every requested campus, restaurant, slot,
batch, or order subscription is checked against the current user's role and database ownership.
Student role rooms are partitioned by campus and restaurant role rooms by assigned restaurant.
Operations subscriptions still validate that requested entities exist. Event publishers must route
only to the authorized rooms documented in the [WebSocket contract](../../contracts/websocket/WS_CONTRACT.md).

The manager is not a distributed event bus. Delivery is best-effort; a dead socket is removed
without interrupting other recipients. Sensitive payment data and credentials must never be included
in broad room events.

## Backend module boundaries

- `app/api`: HTTP/WebSocket transport and auth dependencies.
- `app/schemas`: request/response and event envelope validation.
- `app/models`: SQLAlchemy mappings and domain enums.
- `app/services`: business rules and transaction operations.
- `app/db`: engine/session and development seed.
- `app/websocket`: process-local single-use ticket store and connection/room manager.

Student restaurant/menu, slot, individual order, simulated payment/history, cancellation/refund,
and owner-only pickup credential REST routes are implemented. Batch finalization, restaurant and
operations workflows, and delivery lifecycle routes are implemented; reward routes remain
unimplemented.

## Slot and order lifecycles

```mermaid
stateDiagram-v2
  [*] --> OPEN: create (30–60 min; default 45)
  OPEN --> LOCKED: slot closes at expires_at
```

```mermaid
stateDiagram-v2
  [*] --> PENDING_PAYMENT: individual order created
  PENDING_PAYMENT --> CONFIRMED: immediate simulated payment succeeds
  PENDING_PAYMENT --> CANCELLED: student cancels while slot active
  CONFIRMED --> CANCELLED: student cancels while slot active; refund handling required
  CONFIRMED --> PREPARING: restaurant begins preparation
  PREPARING --> READY: restaurant marks ready
  READY --> DISPATCHED: operations dispatches batch
  DISPATCHED --> ARRIVED: operations records arrival
  ARRIVED --> COLLECTED: order-specific OTP/QR verified
```

```mermaid
stateDiagram-v2
  [*] --> CREATED: slot closes; eligible paid orders finalized
  CREATED --> SUBMITTED: available in restaurant dashboard
  SUBMITTED --> ACCEPTED: restaurant acknowledges
  ACCEPTED --> PREPARING: restaurant starts preparation
  PREPARING --> READY: packed at restaurant
  READY --> ASSIGNED: operations assigns partner
  ASSIGNED --> DISPATCHED: partner collects and departs
  DISPATCHED --> ARRIVED: reaches campus pickup point
  ARRIVED --> COMPLETED: pickup verification completes batch
```

The order payment and active-slot cancellation/refund transitions are implemented through a
backend-controlled simulator. Pickup credentials are created on batch arrival, fetched only by the
owning student before collection, and verified by operations for that exact order. Cancellation
and payment retry are disabled after slot closure. There is no fixed
participant limit. The scheduler sends a private in-app slot reminder during the final 10-minute
window. Member 1 publishes `batch.created` only after committed permanent membership and
restaurant-visible submission. The batch lifecycle is documented in the authoritative
[Business Rules](../phase-3/BUSINESS_RULES.md).

## Monetary invariants

Currency is represented with PostgreSQL `Numeric(10, 2)` and Python `Decimal`. Each order remains
individual and includes applicable item, full delivery, and platform fees. Delivery charges are not
shared between orders, and there are no group-order discounts or promotional subsidies. Batch 3A
implements server-side order pricing and snapshots; Batch 3B records attempts and full refunds
independently per order. Batch 3C persists exact membership for successfully paid, non-cancelled
orders at slot closure. The repository migration head is `h7b3c9d1e4f6`; this does not assert the
shared development database revision. See the
[shared implementation contract](../phase-3/SHARED_IMPLEMENTATION_CONTRACT.md).
