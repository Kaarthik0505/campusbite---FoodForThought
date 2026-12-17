# Member 1: student application guide

Member 1 owns the student-facing discovery, slot, individual-order, tracking, and pickup-credential
experience. This guide distinguishes implemented restaurant and slot workflows from proposed work.
Order, payment, batch-finalization, rewards, tracking, and pickup workflows remain
**NOT IMPLEMENTED** unless explicitly marked as existing.
Follow the [authoritative Business Rules](BUSINESS_RULES.md), especially immediate individual
payment, active-slot cancellation, slot-close finalization, and permanent batch membership.
Use the [shared implementation contract](SHARED_IMPLEMENTATION_CONTRACT.md) for common data,
transaction, event, and reward boundaries.

## 1. What is already built?

- Login and `/auth/me` are implemented. The user profile includes `role` and nullable `campus_id`.
- The existing role-protected student workspace home is
  [`frontend/app/(student)/student/home/page.tsx`](../../frontend/app/(student)/student/home/page.tsx).
- `Campus`, `Restaurant`, `MenuItem`, `Slot`, `SlotParticipant`, `Order`, `OrderItem`, and
  `PickupRecord` models exist, as do `SlotReminder` and `SlotEventOutbox` for scheduled events.
- `create_slot`, `join_slot`, and `create_order` already enforce important ownership and lifecycle
  rules in backend services.
- `calculate_delivery_shares` and `finalize_batch` currently implement the previous shared-fee model.
  They are not valid Phase 3 per-order pricing behavior and must not be reused to reduce delivery
  charges.
- Batch 1 implements platform-wide active restaurant discovery, restaurant details, and menu reads,
  plus the student restaurant discovery and menu pages. Batch 2 implements campus-scoped slot
  discovery, creation, joining, leaving, expiry, and reminders. Order, payment, batch, reward,
  tracking, and pickup workflows remain **NOT IMPLEMENTED**.
- `SlotCreateRequest` and `SlotRead` back the implemented slot routes. `OrderCreateRequest` and
  `OrderRead` describe order foundations only; they do not imply that order endpoints exist.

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
are implemented. Duplicate joins return `409`; repeated leaves are idempotent. Order cancellation
is not implemented. Agree how leaving interacts with an existing order; a paid order cancelled
during the active slot requires refund handling, whose technical details remain pending.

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

### E. Checkout and individual payment

Students can initiate simulated payment immediately after placing their own order, while the slot is
still active. Each student pays the complete amount for that order: normal item price, applicable
delivery fee, and platform fee. Do not share delivery fees, use `delivery_share` to discount a
student, or combine payment records. No real payment integration is present.

The backend is authoritative for each order's item snapshots, fee components, total, and payment
result. Use `Decimal`/`Numeric(10, 2)`. The current `Order` model has only `items_subtotal`,
`delivery_share`, and `total_amount`; it has no platform fee and its total constraint encodes the
old shared-fee formula. A coordinated contract/schema change is needed before implementing the full
individual amount. `PaymentStatus` currently lacks an explicit failed state and there is no payment
service/history table; exact payment request/result, persistence, and retry details are pending.

At slot closure, Member 1 selects successfully paid, eligible, non-cancelled orders and finalizes the
batch. Failed, pending, unpaid, and cancelled orders are excluded. There is no post-closure payment
window. Persist exact batch membership before making the batch `SUBMITTED` and publishing
`batch.created` after commit. The current finalizer applies delivery splitting, takes a caller-supplied
fee, and does not persist membership; it must be coordinated with the shared backend and migration.

Paid-order cancellation is permitted only while the slot is active and requires refund handling.
The refund operation, amount, timing, failure, and retry behavior remain pending; after slot closure
the API must reject cancellation.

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

Display the campus's `pickup_point_name`. A pickup credential must be fetched through an
authenticated, order-specific endpoint only when the order/batch is eligible. The current
`PickupRecordRead` deliberately does not include OTP or QR values; define a narrow owner-only
response contract rather than exposing credentials in ordinary order responses or WebSocket events.
The current pickup verification service already checks one credential against one specific order
after arrival.

## 3. Proposed backend ownership

Member 1 owns student-facing read/write routes listed in
[API ownership](API_OWNERSHIP.md): platform-wide restaurant/menu discovery, campus-scoped slot
listing and participation, student slot creation, personal orders, simulated payment action, and
own pickup credential read. Restaurant reads and the five slot routes are implemented. Personal
orders, payment, cancellation/refunds, finalization, rewards, tracking, and pickup routes remain
**NOT IMPLEMENTED**.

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
`OrderRead` lacks nested items, and campus/participant read schemas are still needed before
implementing those future routes.

## 4. WebSocket work

Reuse `useCampusBiteWebSocket` from `frontend/services/websocket/client.ts` and the existing event
schema. Do not create another socket client. Slot create/join/leave events are published after their
database commits; expiry and reminder events use the transactional outbox. The `batch.created`
publisher and restaurant, delivery, and pickup event consumption remain future work.

Follow exact producer/consumer assignments and privacy scopes in
[WebSocket event ownership](WEBSOCKET_EVENT_OWNERSHIP.md). On reconnect, refetch the API. Never
include a pickup credential, password, JWT, or payment secret in a broad event.

## 5. Tests

Add focused tests under `backend/tests/` for:

- Platform-wide restaurant/menu reads and campus-scoped slot reads.
- Student-only access and cross-campus isolation.
- Slot duration, same-campus join, no participant cap, active/closed boundary, final-window reminder,
  and cancellation rules.
- Order creation from available menu items in the slot's restaurant; server-side price snapshot and
  one active order per user/slot.
- Immediate individual payment amount/result, failed/pending exclusion, and active-slot refund
  behavior after the pending technical rules are agreed.
- Finalized batch membership and reward eligibility based only on paid eligible members.
- Student order/pickup credential ownership and no credential before arrival.
- Frontend loading, empty, error, role-redirect, quantities, and event-driven refresh.

Test locking/constraints against PostgreSQL, not only SQLite. Do not weaken existing tests.

## 6. Coordinate with the team

- Member 2 depends on finalized batch rows, permanent order membership, and `OrderItem` quantities.
  Only `SUBMITTED` batches are actionable; restaurants acknowledge valid batches and cannot reject
  finalized batches.
- Member 3 depends on order/batch arrival states and an order-specific pickup credential flow.
- Follow the finalized slot-close batch trigger and shared event payload. Coordinate the pending
  per-order fee calculation, payment/refund persistence, and event-room/idempotency details with
  Members 2/3 and the shared backend owner.
- Model/schema/router/OpenAPI changes follow [CONTRIBUTING.md](../../CONTRIBUTING.md) and
  [database ownership](DATABASE_OWNERSHIP.md).

## 7. Completion criteria

- A student can discover all active participating restaurants and their available/unavailable menu
  items across campuses.
- A student can create/join a valid same-campus restaurant slot and see the authoritative expiry.
- A student can create/read only their own individual orders using server-priced items.
- Individual payment amount and pickup display use backend responses and do not merge identities.
- Payment is initiated immediately after each order; at slot closure only successfully paid eligible
  orders enter a permanently linked batch. Unpaid, failed, pending, cancelled, and later-paid orders
  never appear in Member 2's preparation data.
- Authorization, lifecycle, PostgreSQL integration, and frontend state tests pass.
- Proposed routes are added to the reviewed API contract, OpenAPI, generated TypeScript, and docs.
- No unsupported capacity/category/payment-provider behavior is claimed.

## 8. Branch and shared-file boundary

Work on `feature/student-app`, based on latest `develop`; `develop` is the integration branch and
`main` is stable. If `develop` does not exist, ask the project lead to establish it from the selected
stable baseline before branching. Member 1 owns student pages/components and student API/service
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
