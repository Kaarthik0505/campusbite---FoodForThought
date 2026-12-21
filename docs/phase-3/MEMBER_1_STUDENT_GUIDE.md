# Member 1: student application guide

Member 1 owns the student-facing discovery, slot, individual-order, tracking, and pickup-credential
experience. This guide distinguishes implemented restaurant and slot workflows from proposed work.
Batch 3A covers cart and individual orders. Batch 3B covers simulated payments, attempt/refund
history, and active-slot cancellation. Batch 3C covers slot-close finalization and permanent batch
membership. Member 1 also owns the shared item-refund accounting service and original-payment
association; restaurant rejection remains Member 2's responsibility. Rewards, tracking, and pickup workflows remain **NOT IMPLEMENTED** unless explicitly
marked as existing.
Follow the [authoritative Business Rules](BUSINESS_RULES.md), especially independent individual
pricing/payment, active-slot cancellation, slot-close finalization, and permanent batch membership.
Use the [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) for common data,
transaction, event, and reward boundaries.

## 1. What is already built?

- Login and `/auth/me` are implemented. The user profile includes `role` and nullable `campus_id`.
- The existing role-protected student workspace home is
  [`frontend/app/(student)/student/home/page.tsx`](../../frontend/app/(student)/student/home/page.tsx).
- `Campus`, `Restaurant`, `MenuItem`, `Slot`, `SlotParticipant`, `Order`, `OrderItem`,
  `PaymentAttempt`, and `PickupRecord` models exist, as do `SlotReminder` and `SlotEventOutbox` for
  scheduled events.
- `create_slot`, `join_slot`, and `create_order` already enforce important ownership and lifecycle
  rules in backend services.
- Batch 3A removed `calculate_delivery_shares`. The existing `finalize_batch` is still incomplete:
  it does not persist membership or coordinate slot closure and must be replaced in Batch 3C.
- Batch 1 implements platform-wide active restaurant discovery, restaurant details, and menu reads.
  Batch 2 implements campus-scoped slot discovery, creation, joining, leaving, expiry, and reminders.
- Batch 3A implements individual cart/order creation and owner-scoped order history/detail. Batch
  3B implements simulated payments, attempt history, full-refund cancellation, and retry rules.
  Migration `i8f4c2b9d1a0` adds order-time direct-tax/shared-charge snapshots and append-only item
  refund allocations; `refund_rejected_items` is the internal Member 1 service for Member 2 to call.
  Finalization/membership remains Batch 3C work.
- `SlotCreateRequest` and `SlotRead` back implemented slot routes. Order schemas include item
  snapshots and the per-order fee breakdown.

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

Restaurant discovery is platform-wide. All participating active restaurants are visible to
authenticated students across campuses. Campus association applies to fulfilment workflows, not
restaurant ownership or discovery.

Implemented in Batch 1: active participating restaurant listing, restaurant details, and menu items with
their availability state. Current tables provide restaurant name, cuisine type, base fee, active
state, campus pickup context, and menu item name, description, price, and availability. The API
returns unavailable items with `is_available=false` so the UI can keep them visible and clearly
mark them unavailable. They are display-only; future order creation must re-check availability on
the server and reject unavailable items. There is no menu category field or table; keep the menu
flat unless the team approves a model change. Restaurant descriptions are presentation text derived
from cuisine and pickup-point data; no restaurant bio or image column was added.

Implemented discovery page:

- `frontend/app/(student)/student/home/page.tsx`

Implemented restaurant menu page:

- `frontend/app/(student)/student/restaurants/[restaurantId]/page.tsx`

Implemented discovery component under `frontend/components/student/`:

- `RestaurantCard`: show active restaurants across the platform.

The detail page currently renders restaurant and menu-item sections directly. Extracted
`RestaurantDetails`, `MenuList`, and `MenuItemCard` components can be considered only if later
feature work needs them; they are not current exported components.

The backend must derive the student's campus from the authenticated account for future fulfilment
context, but must not use it to filter restaurant discovery. Never trust a client-supplied campus
as authorization.

### C. Campus slot management

Use the existing slot service for creation and joining. Rules: any student can create a
restaurant-specific slot for their campus; other students from that campus can join. A slot defaults
to 45 minutes and allows 30-60 minutes inclusive. There is no fixed participant limit. The slot is
active while its status is `OPEN` and it has not expired; at expiry it closes and locks participation
and cancellation. A managed backend scheduler checks expiry and the final 10-minute reminder
window without relying on slot-page requests. The reminder and its outbox event commit together,
are delivered only to the participant's authenticated private WebSocket room, and are retried with
a stable event ID after failure or restart. A unique reminder row prevents duplicate logical
reminders. Leaving before reminder processing removes eligibility.

Implemented pages:

- `frontend/app/(student)/student/slots/page.tsx`
- `frontend/app/(student)/student/slots/[slotId]/page.tsx`

Proposed components: `SlotList`, `SlotCard`, `SlotCreateForm`, `SlotCountdown`, and
`ParticipantList`. Show the known `starts_at`, `expires_at`, duration, status, and participant count.
The schema has no capacity field; do not invent a limit or add a cap. `join_slot` and the leave API
are implemented. Duplicate joins return `409`; repeated leaves are idempotent. Batch 3A blocks
leaving while an uncancelled order exists. Batch 3B owns cancellation and full simulated refunds;
never delete order/payment history or bypass the active-slot cutoff.

### D. Individual ordering and cart

Batch 3A extends `frontend/store/useCartStore.ts` to track quantities, removal, and the selected
slot/restaurant context. Prevent mixing items across slots or restaurants and isolate/clear cart
state on account changes. Do not store authoritative prices or totals in Zustand. Server-side
`create_order` reads current available menu items and prices, snapshots item names/prices, and
creates one `Order` with its own `OrderItem` rows for the signed-in student. Multiple separate
orders per participant/slot are allowed.

Batch 3A pages:

- `frontend/app/(student)/student/slots/[slotId]/order/page.tsx` (menu selection, cart, review, submit)
- `frontend/app/(student)/student/orders/page.tsx`
- `frontend/app/(student)/student/orders/[orderId]/page.tsx`

The current UI keeps the cart and summary in the slot-bound ordering page and renders order history
and detail in their respective student pages.
Require active participation in the matching slot. Reject unavailable or cross-restaurant menu
items. Keep order identity and line items separate for each student. Display the server-returned
subtotal, full restaurant base delivery fee, configured platform fee (default ₹0.00), and total.
Batch 3A has no payment UI.

### E. Checkout and individual payment

Batch 3B provides `POST /api/v1/orders/{order_id}/payments`,
`GET /api/v1/orders/{order_id}/payments`, and `POST /api/v1/orders/{order_id}/cancel`. Every
mutation carries an `Idempotency-Key` UUID header and no amount or outcome in the request. The
backend derives the persisted order total and controls the simulated outcome. The student UI labels
the action as simulated, renders payment-attempt history, and only displays success after the
backend response confirms it. No real payment integration is permitted.

The backend is authoritative for immutable item name/price/direct-tax snapshots, `items_subtotal`,
`direct_item_tax_total`, `shared_item_charge_amount`, `delivery_fee`, `platform_fee`, and total.
Tax/charge snapshots currently default to zero. Use `Decimal`/`Numeric(10, 2)`. The delivery fee is the
restaurant's full `base_delivery_fee`; the platform fee is server-configured and defaults to
₹0.00. Failed attempts remain in history and can be retried with a new key only while the slot is
active. Repeated keys replay the original attempt, and successful payments are not duplicated.
New UUID `Idempotency-Key` values are globally unique and bound server-side to the authenticated
user, order, operation type, and server-derived amount. Exact retries replay the original result;
reusing a key for another operation or amount returns `409 Conflict`. Legacy keys that collided
under the old per-order/type rule are preserved and replay only within their original order/type
scope. Send no `amount`, `success`, or `outcome` fields; unexpected fields are rejected.
Payment/refund attempts are append-only, including failed attempts, and concurrent requests
serialize with slot closure.
The demonstration outcome is a backend setting; failure mode is allowed only in development. It is
never an input to the public API.

Batch 3C selects only successfully paid, eligible, non-cancelled orders at slot closure and stores
exact membership in nullable `orders.batch_id`. Publish `batch.created` only after commit with the
batch available as `SUBMITTED`. Zero eligible orders close/expire without a batch. Payment after
closure cannot add membership. Restaurant/operations queries use `batch_id`, never all slot orders.
The lifecycle persists `CREATED` then `SUBMITTED`.

Batch 3B cancellation is permitted only while the slot is active. An unpaid order is cancelled
without deleting it; a paid order requires a successful full simulated refund before it becomes
cancelled or the participant may leave. A failed refund leaves the order confirmed and paid.
After slot closure, cancellation and payment retries are rejected. Only `PAID`, non-cancelled
orders are eligible for Batch 3C; pending, failed, refunded, and cancelled orders are excluded.

Member 1's `refund_rejected_items` internal service accepts
`RejectedItemsRefundRequest` and returns `ItemRefundAction`; it adds no public refund route. The
exact request fields, exception behavior, locking/commit boundary, idempotency, append-only refund
history, and item allocation policy are in the
[shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md). Partial refunds leave the
order `PAID` and active. Only the successful all-items-rejected full refund changes it to
`CANCELLED` / `REFUNDED`. Do not bypass this service or directly update payment status.

### CampusBite Coins

Member 1 owns reward eligibility calculation and future reward integration. The eligibility input is
the exact finalized batch membership: count successfully paid eligible orders, not slot participants.
Every eligible order receives the same approved reward amount; coins are not divided from a pool.
Coins are intended for future CampusBite orders. Tiers, values, redemption, credit timing, persistence,
and integration API are pending. Do not invent reward values or credit coins until these decisions
are approved. See the [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md).

### F. Tracking and pickup

Track the student's own order status and relevant slot/batch events. The `OrderStatus` lifecycle
already includes `PENDING_PAYMENT`, `CONFIRMED`, `CANCELLED`, `PREPARING`, `READY`, `DISPATCHED`,
`ARRIVED`, and `COLLECTED`.

Student order list/detail views display the current order, batch, and delivery assignment statuses
and the campus `pickup_point_name`. They refresh owner-scoped REST state after lifecycle events and
reconnect. The student fetches a pickup credential through the authenticated
`GET /api/v1/orders/{order_id}/pickup` route only while both the order and batch are `ARRIVED` and
the order is uncollected. `PickupCredentialRead` is separate from the operations
`PickupRecordRead`, which deliberately excludes OTP/QR values. Never expose credentials in ordinary
order responses or events. Operations verifies each credential against its specific order.

## 3. Proposed backend ownership

Member 1 owns student-facing read/write routes listed in
[API ownership](API_OWNERSHIP.md): platform-wide restaurant/menu discovery, campus-scoped slot
listing and participation, student slot creation, personal orders, simulated payment action, and
own pickup credential read. Restaurant reads, the five slot routes, Batch 3A order routes, Batch 3B
payment/cancellation, Batch 3C finalization, and owner-only pickup credential retrieval are
implemented. Student order tracking is integrated with the existing WebSocket client and
owner-scoped order reads. Reward crediting remains separate work; reward terms must not be invented.

Implement endpoint modules/schemas under `backend/app/api/v1/endpoints/` and
`backend/app/schemas/`; reuse `slot_service.py`, `order_service.py`, and read-only model queries.
Register routers in `backend/app/api/v1/router.py` only in coordination, because it is shared.

Authorization requirements:

- Require `STUDENT` for student mutations and personal order endpoints.
- Derive `user_id` and `campus_id` from `get_current_user`.
- Require an active restaurant for discovery and slot creation; derive the student's campus and
  enforce campus ownership for slots. Do not treat the legacy restaurant campus association as an
  ownership or discovery filter. Check active participation, menu availability, and order ownership
  on the server.
- Return no other student's contact details in participant responses.
- Use the agreed 403/404 policy consistently to prevent resource enumeration.

The implemented `SlotCreateRequest` accepts only `restaurant_id` and optional duration. Campus,
creator, start, and expiry are derived server-side from the authenticated student and current time.
Do not add client-supplied campus authorization. Restaurant/menu read schemas now exist;
Order response schemas include the order's item snapshots and per-order fee breakdown.

## 4. WebSocket work

Reuse `useCampusBiteWebSocket` from `frontend/services/websocket/client.ts` and the existing event
schema. Do not create another socket client. Slot create/join/leave events are published after their
database commits; expiry and reminder events use the transactional outbox. Student order list/detail
views subscribe to the authenticated campus and their own order/batch rooms, refetch after
`batch.created` and lifecycle events, and refetch authoritative API state after reconnect.
`OrderRead` carries the permanent batch ID/status, delivery assignment status, and campus pickup
point needed for tracking. The student reads their order-specific pickup credential from
`GET /api/v1/orders/{order_id}/pickup` only after both the order and batch are `ARRIVED`; access
ends when the order is collected. Ordinary order responses and WebSocket events never contain
credentials.

Follow exact producer/consumer assignments and privacy scopes in
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md). On reconnect, refetch the API. Never
include a pickup credential, password, JWT, or payment secret in a broad event.

## 5. Tests

Add focused tests under `backend/tests/` for:

- Platform-wide restaurant/menu reads and campus-scoped slot reads.
- Student-only access and cross-campus isolation.
- Slot duration, same-campus join, no participant cap, active/closed boundary, final-window reminder,
  and cancellation rules.
- Batch 3A order creation from available menu items in the slot's restaurant; server-side immutable
  item name/price snapshots, Decimal fee totals, multiple orders per user/slot, and ownership checks.
- Batch 3B payment-attempt history, idempotent success, failed/pending exclusion, and active-slot
  full-refund behavior.
- Finalized batch membership and reward eligibility based only on paid eligible members.
- Student order/pickup credential ownership and no credential before arrival.
- Frontend loading, empty, error, role-redirect, quantities, and event-driven refresh.

Test locking/constraints against PostgreSQL, not only SQLite. Do not weaken existing tests.

## 6. Coordinate with the team

- Member 2 depends on finalized batch rows, permanent `orders.batch_id` membership, and `OrderItem`
  quantities/name/price snapshots. Only `SUBMITTED` batches are actionable; restaurants acknowledge
  valid batches and cannot reject finalized batches.
- Member 3 depends on order/batch arrival states and an order-specific pickup credential flow;
  operational order reads must be restricted to the persisted batch members.
- Follow the finalized slot-close batch trigger and shared event payload. Coordinate the batch
  membership migration and order lifecycle propagation with Members 2/3 and the shared backend
  owner. Batch 3A fee rules are finalized. Payment/refund is implemented in Batch 3B; finalization
  remains Batch 3C only.
- Model/schema/router/OpenAPI changes follow [CONTRIBUTING.md](../../CONTRIBUTING.md) and
  [database ownership](DATABASE_OWNERSHIP.md).

## 7. Completion criteria

- A student can discover all active participating restaurants and their available/unavailable menu
  items across campuses.
- A student can create/join a valid same-campus restaurant slot and see the authoritative expiry.
- A student can create/read only their own individual orders using server-priced item snapshots and
  see the server-calculated fee breakdown.
- Batch 3A has no payment UI. Batch 3B enables individual simulated payment. Batch 3C admits only
  successfully paid eligible orders to immutable batch membership; unpaid, failed, pending,
  cancelled, and later-paid orders are excluded.
- Authorization, lifecycle, PostgreSQL integration, and frontend state tests pass.
- Proposed routes are added to the reviewed API contract, OpenAPI, generated TypeScript, and docs.
- No unsupported capacity/category/payment-provider behavior is claimed.

## 8. Branch and shared-file boundary

Work on the team-approved student feature branch based on `main`; `main` is the sole integration
branch. Do not create or use `develop`. Batch 3C is implemented on
`feature/student-batch-finalization`. Member 1 owns student pages/components and student API/service
modules, slot-close finalization, permanent membership writes, the `batch.created` publisher, and
reward eligibility/integration. Consume the restaurant, delivery, pickup, and slot events required
for the student's own campus/orders; use the existing `api/client.ts`, auth store, `RoleGuard`,
common workspace components, and ticketed WebSocket client.

Do not independently modify shared models, Alembic revisions, shared schemas, router registration,
WebSocket definitions/authorization, common frontend components, API/OpenAPI/generated types, or
the shared reward/payment contract. Agree the shape with Members 2/3 and the shared backend owner,
assign one migration author, and submit coordinated changes for review. Tests must cover student/
campus ownership, active-slot cancellation/payment, payment eligibility, finalization races,
permanent membership, reward eligibility boundaries, and post-commit event behavior.
