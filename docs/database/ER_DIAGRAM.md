# Database ER diagram

This diagram reflects the development database schema through Alembic revision
`b7d5f3a2c841`; it is the pre-Batch-3A schema snapshot. It does not imply that missing feature routes
or payment records exist. In particular, the diagram has no order-to-batch membership relationship;
Batch 3C must persist exact membership before restaurant/operations batch queries are implemented.
The displayed `delivery_share` field and total constraint are legacy storage only, not the current
pricing rule. The Batch 3A migration adds per-order `delivery_fee` and `platform_fee` components and
immutable menu-name snapshots, and removes the old one-order-per-slot index. The development
database has not yet been migrated. See the
[shared implementation contract](../phase-3/SHARED_IMPLEMENTATION_CONTRACT.md) before proposing a
migration; do not treat Batch 3B/3C fields or relationships as already present.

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
  orders ||--o{ order_items : contains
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
    int slot_id FK "composite consistency FK"
    int user_id FK
    int restaurant_id FK "composite consistency FK"
    int campus_id FK "composite consistency FK"
    enum status
    enum payment_status
    decimal items_subtotal
    decimal delivery_share
    decimal total_amount
    datetime created_at
    datetime updated_at
  }
  order_items {
    int id PK
    int order_id FK
    int menu_item_id FK
    int quantity
    decimal unit_price
    decimal line_total
    datetime created_at
    datetime updated_at
  }
  delivery_batches {
    int id PK
    int slot_id FK_UK "composite consistency FK"
    int campus_id FK "composite consistency FK"
    int restaurant_id FK "composite consistency FK"
    enum status
    decimal total_delivery_charge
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
delivery batches. This pre-Batch-3A revision permits only one non-cancelled order per user and slot;
the Batch 3A migration removes that restriction. The database has no separate payment-history table;
payment is currently represented by `orders.payment_status`. The legacy `delivery_share` column is
not permission to split delivery fees under the finalized Phase 3 rules. The legacy
`restaurants.campus_id` association does not restrict platform-wide discovery. Reminder timestamp
defaults are provided by revision `b7d5f3a2c841`; reminder/outbox records are not deleted by that
migration.
