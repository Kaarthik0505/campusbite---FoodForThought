# Database ER diagram

This diagram reflects the repository model through Batch 3C migration `h7b3c9d1e4f6`; it is not a
claim about the live development database. The last documented read-only development revision was
`b7d5f3a2c841`, before these migrations. See the [database ownership contract](../phase-3/DATABASE_OWNERSHIP.md)
and do not infer that repository migrations have been applied to the development database.

```mermaid
erDiagram
  campuses ||--o{ users : "student campus"
  campuses ||--o{ restaurants : "legacy association"
  campuses ||--o{ slots : owns
  restaurants ||--o{ users : "restaurant membership"
  restaurants ||--o{ menu_items : offers
  restaurants ||--o{ slots : serves
  restaurants ||--o{ orders : receives
  restaurants ||--o{ delivery_batches : batches
  users ||--o{ slots : creates
  users ||--o{ slot_participants : joins
  users ||--o{ slot_reminders : receives
  users o|--o{ slot_event_outbox : targeted_event
  slots ||--o{ slot_participants : contains
  slots ||--o{ slot_reminders : reminder_for
  slots ||--o{ slot_event_outbox : queues
  slots ||--o{ orders : groups
  users ||--o{ orders : places
  delivery_batches o|--o{ orders : "permanent members"
  orders ||--o{ order_items : contains
  orders ||--o{ payment_attempts : records
  menu_items ||--o{ order_items : selected_as
  slots ||--o| delivery_batches : finalizes_to
  delivery_batches ||--o| delivery_assignments : simulates
  orders ||--o| pickup_records : pickup_for
  users ||--o{ pickup_records : verifies

  campuses {
    int id PK
    string name
    string code UK
    string pickup_point_name
    bool is_active
    datetime created_at
    datetime updated_at
  }
  users {
    int id PK
    string email UK_lower
    string full_name
    string hashed_password
    enum role
    int campus_id FK "nullable for non-students"
    int restaurant_id FK "nullable"
    datetime created_at
    datetime updated_at
  }
  restaurants {
    int id PK
    int campus_id FK
    string name
    string cuisine_type
    decimal base_delivery_fee
    bool is_active
    datetime created_at
    datetime updated_at
  }
  menu_items {
    int id PK
    int restaurant_id FK
    string name
    string description
    decimal price
    bool is_available
    datetime created_at
    datetime updated_at
  }
  slots {
    int id PK
    int campus_id FK
    int restaurant_id FK
    int creator_id FK
    enum status
    int duration_minutes
    datetime starts_at
    datetime expires_at
    datetime created_at
    datetime updated_at
  }
  slot_participants {
    int id PK
    int slot_id FK
    int user_id FK
    datetime joined_at
    datetime left_at
    datetime created_at
    datetime updated_at
  }
  slot_reminders {
    int id PK
    int slot_id FK
    int user_id FK
    datetime reminded_at
    datetime created_at
    datetime updated_at
  }
  slot_event_outbox {
    int id PK
    uuid event_id UK
    string dedupe_key UK
    string event_type
    string entity_id
    datetime occurred_at
    json payload
    int slot_id FK
    int campus_id FK
    int restaurant_id FK
    int batch_id FK "nullable for batch events"
    int target_user_id FK "nullable"
    int attempt_count
    datetime next_attempt_at
    string claimed_by
    datetime claim_expires_at
    datetime delivered_at
    datetime discarded_at
    datetime created_at
    datetime updated_at
  }
  orders {
    int id PK
    int batch_id FK "nullable; finalized membership"
    int slot_id FK "composite consistency FK"
    int user_id FK
    int restaurant_id FK "composite consistency FK"
    int campus_id FK "composite consistency FK"
    enum status
    enum payment_status
    decimal items_subtotal
    decimal delivery_fee
    decimal platform_fee
    decimal total_amount
    datetime created_at
    datetime updated_at
  }
  order_items {
    int id PK
    int order_id FK
    int menu_item_id FK
    int quantity
    string special_instructions "nullable"
    decimal unit_price
    decimal line_total
    datetime created_at
    datetime updated_at
  }
  payment_attempts {
    uuid id PK
    int order_id FK
    enum attempt_type
    decimal amount
    enum status
    uuid idempotency_key UK "nullable for legacy attempts"
    uuid legacy_idempotency_key "nullable; scoped legacy uniqueness"
    string request_fingerprint
    string simulation_reference UK
    datetime completed_at
    datetime created_at
    datetime updated_at
  }
  delivery_batches {
    int id PK
    int slot_id FK_UK "composite consistency FK"
    int campus_id FK "composite consistency FK"
    int restaurant_id FK "composite consistency FK"
    enum status
    decimal total_delivery_charge "nullable; legacy only"
    datetime finalized_at
    datetime created_at
    datetime updated_at
  }
  delivery_assignments {
    int id PK
    int batch_id FK_UK
    string partner_name
    string partner_phone
    enum status
    datetime assigned_at
    datetime dispatched_at
    datetime arrived_at
    datetime created_at
    datetime updated_at
  }
  pickup_records {
    int id PK
    int order_id FK_UK
    string otp_code
    string qr_token UK
    bool is_collected
    datetime collected_at
    int verified_by_id FK
    datetime created_at
    datetime updated_at
  }
```

`slots(id, campus_id, restaurant_id)` is unique to support composite foreign keys from orders and
delivery batches. The Batch 3A migration removes the one-order-per-user/slot restriction and
replaces legacy `delivery_share` with individual fee components while preserving existing totals.
Batch 3B adds attempt history; `orders.payment_status` remains `PENDING`, `PAID`, or `REFUNDED`.
New attempts use the globally unique `idempotency_key`; the `f5a1d9e7c432` migration stores
historical scoped keys in `legacy_idempotency_key` so duplicate historical keys remain intact and
replayable only in their original order/type scope.
There is no credential or real-provider payment data in `payment_attempts`. Batch 3C migration
`h7b3c9d1e4f6` persists exact order membership through `orders.batch_id`, adds composite consistency
constraints, and protects membership from reassignment/removal in PostgreSQL. It also adds optional
order-item instructions and links batch-created outbox events to their batch. The legacy
`restaurants.campus_id` association does not restrict platform-wide discovery. Reminder timestamp
defaults are provided by revision `b7d5f3a2c841`; reminder/outbox records are not deleted by that
migration.
