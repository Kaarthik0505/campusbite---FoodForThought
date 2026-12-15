# Member 1: student application guide

Member 1 owns the student-facing discovery, slot, individual-order, tracking, and pickup-credential
experience. This guide describes proposed Phase 3 work. Feature routes and screens below are
**NOT IMPLEMENTED** unless explicitly marked as existing.

## 1. What is already built?

- Login and `/auth/me` are implemented. The user profile includes `role` and nullable `campus_id`.
- The existing role-protected placeholder is
  [`frontend/app/(student)/student/home/page.tsx`](../../frontend/app/(student)/student/home/page.tsx).
- `Campus`, `Restaurant`, `MenuItem`, `Slot`, `SlotParticipant`, `Order`, `OrderItem`, and
  `PickupRecord` models exist.
- `create_slot`, `join_slot`, and `create_order` already enforce important ownership and lifecycle
  rules in backend services.
- `calculate_delivery_shares` and `finalize_batch` already perform exact, deterministic delivery-fee
  allocation for confirmed, paid orders.
- No student feature REST endpoints or business pages exist. Existing schemas include
  `SlotCreateRequest`, `SlotRead`, `OrderCreateRequest`, and `OrderRead`, but those schemas are not
  endpoint implementations.

Read [the API ownership plan](API_OWNERSHIP.md),
[the database ownership rules](DATABASE_OWNERSHIP.md), and
[the WebSocket event plan](WEBSOCKET_EVENT_OWNERSHIP.md) before coding.

## 2. Build in this order

### A. Authentication and profile

Reuse `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `useAuthStore`, `RoleGuard`, and the shared
workspace shell. Do not add a second login flow. Show the campus from the authenticated `UserRead`;
do not let a student choose a different `campus_id` to bypass server ownership checks.

Frontend files:

- Existing shell: `frontend/app/(student)/student/layout.tsx` and `home/page.tsx`.
- Proposed profile content can be added to the home page or a new
  `frontend/app/(student)/student/profile/page.tsx`.
- Proposed UI components belong in `frontend/components/student/`.

### B. Restaurant and menu discovery

Implement active-campus restaurant listing, restaurant details, and available menu items. Current
tables provide restaurant name, cuisine type, base fee, active state, and menu item name,
description, price, and availability. There is no menu category field or table. Start with a flat
menu unless the team approves a model change.

Proposed pages (create only when implementing this feature):

- `frontend/app/(student)/student/restaurants/page.tsx`
- `frontend/app/(student)/student/restaurants/[restaurantId]/page.tsx`

Proposed components under `frontend/components/student/`:

- `RestaurantList` and `RestaurantCard`: show active restaurants for the signed-in campus.
- `RestaurantDetails`: show cuisine and campus/pickup context.
- `MenuList` and `MenuItemCard`: show item description, price, and availability.

The backend must derive the student's campus from the authenticated account and filter restaurants
by that campus. Never trust a client-supplied campus as authorization.

### C. Campus slot management

Use the existing slot service for creation and joining. Rules: a slot belongs to one campus and one
restaurant, defaults to 45 minutes, and allows 30-60 minutes inclusive. Only a student from that
campus can join. Expired, locked, cancelled, or otherwise non-open slots reject joins.

Proposed pages:

- `frontend/app/(student)/student/slots/page.tsx`
- `frontend/app/(student)/student/slots/[slotId]/page.tsx`

Proposed components: `SlotList`, `SlotCard`, `SlotCreateForm`, `SlotCountdown`, and
`ParticipantList`. Show the known `starts_at`, `expires_at`, duration, status, and participant count.
The schema has no capacity field; do not display a maximum or enforce capacity until the team
approves one. Current `join_slot` exists, but leaving does not have a service/API yet.

### D. Individual ordering and cart

Use `frontend/store/useCartStore.ts` as a small selection foundation; extend it to track item
quantities and remove items if needed. Do not put authoritative prices, order totals, or delivery
allocation in Zustand. Server-side `create_order` reads current available menu items and prices and
creates one `Order` with its own `OrderItem` rows for the signed-in student.

Proposed pages:

- `frontend/app/(student)/student/orders/new/page.tsx`
- `frontend/app/(student)/student/orders/page.tsx`
- `frontend/app/(student)/student/orders/[orderId]/page.tsx`

Components: `OrderCart`, `QuantityControl`, `OrderSummary`, `OrderList`, and `OrderStatus`.
Require active participation in the matching slot. Reject unavailable or cross-restaurant menu
items. Keep order identity and line items separate for each student.

### E. Checkout and delivery-fee sharing

Payment is simulated. The database currently stores `payment_status` on each `Order`; there is no
payment-history table or payment HTTP service. Never claim a real payment integration and do not
combine student payments or orders.

The server is authoritative for payment status, item subtotal, total, and delivery share. Use
`Decimal`/`Numeric(10, 2)` on the backend. Reuse
`backend/app/services/delivery_charge.py`; do not recreate its split in the browser. The current
batch service only allocates shares during batch finalization, so the final charge may not be known
at initial order creation. Show the order's latest server-returned values and clearly label any
pre-finalization estimate only if the team explicitly defines one.

Agree on how a simulation confirms or fails, what a refund means, and whether `PaymentStatus` alone
is enough before implementing a payment endpoint. See the unresolved decisions in the
[overview](PHASE_3_OVERVIEW.md).

### F. Tracking and pickup

Track the student's own order status and relevant slot/batch events. The `OrderStatus` lifecycle
already includes `PENDING_PAYMENT`, `CONFIRMED`, `CANCELLED`, `PREPARING`, `READY`, `DISPATCHED`,
`ARRIVED`, and `COLLECTED`.

Display the campus's `pickup_point_name`. A pickup credential must be fetched through an
authenticated, order-specific endpoint only when the order/batch is eligible. The current
`PickupRecordRead` deliberately does not include OTP or QR values; define a narrow owner-only
response contract rather than exposing credentials in ordinary order responses or WebSocket events.
The current pickup verification service already checks one credential against one specific order
after arrival.

## 3. Proposed backend ownership

Member 1 owns student-facing read/write routes listed in
[API ownership](API_OWNERSHIP.md): campus/restaurant/menu discovery, slot listing and participation,
student slot creation, personal orders, simulated payment action, and own pickup credential read.
Every new route is **NOT IMPLEMENTED** today.

Implement endpoint modules/schemas under `backend/app/api/v1/endpoints/` and
`backend/app/schemas/`; reuse `slot_service.py`, `order_service.py`, and read-only model queries.
Register routers in `backend/app/api/v1/router.py` only in coordination, because it is shared.

Authorization requirements:

- Require `STUDENT` for student mutations and personal order endpoints.
- Derive `user_id` and `campus_id` from `get_current_user`.
- Check restaurant campus, slot campus/restaurant, active participant, menu availability, and order
  ownership on the server.
- Return no other student's contact details in participant responses.
- Use the agreed 403/404 policy consistently to prevent resource enumeration.

The existing `SlotCreateRequest` contains `campus_id`; a student API should not trust a submitted
campus. Agree whether to remove/ignore that field in a new request schema and derive campus from the
account. `OrderRead` lacks nested items, and there are no campus/restaurant/menu/participant read
schemas; define those in a coordinated schema change before generating OpenAPI.

## 4. WebSocket work

Reuse `useCampusBiteWebSocket` from `frontend/services/websocket/client.ts` and the existing event
schema. Do not create another socket client. Member 1 publishes slot and student-side participation
events only after the database transaction commits; batch finalization events are shared-backend
work. Consume restaurant, batch, delivery, and pickup status events relevant to the student's own
campus/order.

Follow exact producer/consumer assignments and privacy scopes in
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md). On reconnect, refetch the API. Never
include a pickup credential, password, JWT, or payment secret in a broad event.

## 5. Tests

Add focused tests under `backend/tests/` for:

- Campus-scoped restaurant and menu reads.
- Student-only access and cross-campus isolation.
- Slot duration, active/expired slot, same-campus join, duplicate participation, and leave rules
  after they are agreed.
- Order creation from available menu items in the slot's restaurant; server-side price snapshot and
  one active order per user/slot.
- Payment simulation transitions and failure/refund behavior after those rules are agreed.
- Student order/pickup credential ownership and no credential before arrival.
- Frontend loading, empty, error, role-redirect, quantities, and event-driven refresh.

Test locking/constraints against PostgreSQL, not only SQLite. Do not weaken existing tests.

## 6. Coordinate with the team

- Member 2 depends on batch rows and `OrderItem` quantities after finalization. Agree when a batch is
  visible as submitted and what it means to reject it.
- Member 3 depends on order/batch arrival states and an order-specific pickup credential flow.
- All three members must agree on batch trigger, delivery-fee source, cancellation/refund, and
  event payloads before merging.
- Model/schema/router/OpenAPI changes follow [CONTRIBUTING.md](../../CONTRIBUTING.md) and
  [database ownership](DATABASE_OWNERSHIP.md).

## 7. Completion criteria

- A student can discover only their campus's active restaurants and available items.
- A student can create/join a valid same-campus restaurant slot and see the authoritative expiry.
- A student can create/read only their own individual orders using server-priced items.
- Payment, fee split, and pickup display use backend responses and do not merge identities.
- Authorization, lifecycle, PostgreSQL integration, and frontend state tests pass.
- Proposed routes are added to the reviewed API contract, OpenAPI, generated TypeScript, and docs.
- No unsupported capacity/category/payment-provider behavior is claimed.
