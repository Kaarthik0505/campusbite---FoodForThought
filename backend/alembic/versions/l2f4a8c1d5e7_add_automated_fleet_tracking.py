"""Add automated fleet allocation and delivery tracking.

Revision ID: l2f4a8c1d5e7
Revises: k1f3a5c7e9b2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "l2f4a8c1d5e7"
down_revision: str | None = "k1f3a5c7e9b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fleet_class_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "vehicle_type",
            sa.Enum(
                "BIKE",
                "SCOOTER",
                "ELECTRIC_VEHICLE",
                "VAN",
                "TWO_WHEELER",
                "MINI_TRUCK",
                "CARGO_VAN",
                name="vehicle_type",
            ),
            nullable=False,
        ),
        sa.Column("maximum_fleet_count", sa.Integer(), nullable=False),
        sa.Column("minimum_vehicle_capacity", sa.Integer(), nullable=False),
        sa.Column("maximum_vehicle_capacity", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("maximum_fleet_count >= 0", name="fleet_class_max_count_nonnegative"),
        sa.CheckConstraint("minimum_vehicle_capacity >= 1", name="fleet_class_min_capacity_positive"),
        sa.CheckConstraint(
            "maximum_vehicle_capacity >= minimum_vehicle_capacity",
            name="fleet_class_capacity_range",
        ),
        sa.UniqueConstraint("vehicle_type", name="uq_fleet_class_configs_vehicle_type"),
    )

    with op.batch_alter_table("campuses") as batch:
        batch.add_column(sa.Column("latitude", sa.Numeric(9, 6), nullable=True))
        batch.add_column(sa.Column("longitude", sa.Numeric(9, 6), nullable=True))
        batch.add_column(sa.Column("operation_hub_latitude", sa.Numeric(9, 6), nullable=True))
        batch.add_column(sa.Column("operation_hub_longitude", sa.Numeric(9, 6), nullable=True))

    with op.batch_alter_table("restaurants") as batch:
        batch.add_column(sa.Column("latitude", sa.Numeric(9, 6), nullable=True))
        batch.add_column(sa.Column("longitude", sa.Numeric(9, 6), nullable=True))

    with op.batch_alter_table("menu_items") as batch:
        batch.add_column(
            sa.Column(
                "load_units",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )
        batch.create_check_constraint(
            "ck_menu_items_load_units_positive",
            "load_units >= 1",
        )

    op.create_table(
        "fleet_vehicles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column(
            "vehicle_type",
            sa.Enum(
                "BIKE",
                "SCOOTER",
                "ELECTRIC_VEHICLE",
                "VAN",
                "TWO_WHEELER",
                "MINI_TRUCK",
                "CARGO_VAN",
                name="vehicle_type",
            ),
            nullable=False,
        ),
        sa.Column("campus_id", sa.Integer(), nullable=False),
        sa.Column("min_item_capacity", sa.Integer(), nullable=False),
        sa.Column("max_item_capacity", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_operational", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("min_item_capacity >= 1", name="fleet_vehicle_min_capacity_positive"),
        sa.CheckConstraint(
            "max_item_capacity >= min_item_capacity",
            name="fleet_vehicle_capacity_range",
        ),
        sa.ForeignKeyConstraint(["campus_id"], ["campuses.id"]),
        sa.UniqueConstraint("code", name="uq_fleet_vehicles_code"),
    )
    op.create_index("ix_fleet_vehicles_campus_id", "fleet_vehicles", ["campus_id"])

    op.create_table(
        "delivery_partners",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("campus_id", sa.Integer(), nullable=False),
        sa.Column("vehicle_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["campus_id"], ["campuses.id"]),
        sa.ForeignKeyConstraint(["vehicle_id"], ["fleet_vehicles.id"]),
        sa.UniqueConstraint("phone", name="uq_delivery_partners_phone"),
    )
    op.create_index("ix_delivery_partners_campus_id", "delivery_partners", ["campus_id"])
    op.create_index("ix_delivery_partners_vehicle_id", "delivery_partners", ["vehicle_id"])

    with op.batch_alter_table("delivery_assignments") as batch:
        batch.add_column(sa.Column("partner_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("vehicle_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("item_count", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_delivery_assignments_partner_id_delivery_partners",
            "delivery_partners",
            ["partner_id"],
            ["id"],
        )
        batch.create_foreign_key(
            "fk_delivery_assignments_vehicle_id_fleet_vehicles",
            "fleet_vehicles",
            ["vehicle_id"],
            ["id"],
        )
        batch.create_index("ix_delivery_assignments_partner_id", ["partner_id"])
        batch.create_index("ix_delivery_assignments_vehicle_id", ["vehicle_id"])

    op.create_table(
        "delivery_tracking",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("vehicle_id", sa.Integer(), nullable=True),
        sa.Column("partner_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "AWAITING_ALLOCATION",
                "VEHICLE_ALLOCATED",
                "PARTNER_ASSIGNED",
                "AWAITING_PICKUP",
                "IN_TRANSIT",
                "ARRIVED",
                "ALLOCATION_FAILED",
                name="delivery_tracking_status",
            ),
            nullable=False,
        ),
        sa.Column(
            "allocation_status",
            sa.Enum("PENDING", "ALLOCATED", "FAILED", name="fleet_allocation_status"),
            nullable=False,
        ),
        sa.Column("allocation_reason", sa.String(500), nullable=True),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("order_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("order_items", sa.JSON(), nullable=True),
        sa.Column("used_capacity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("remaining_capacity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "route_milestone",
            sa.Enum(
                "AT_HUB",
                "HUB_TO_RESTAURANT",
                "AT_RESTAURANT",
                "RESTAURANT_TO_CAMPUS",
                "AT_CAMPUS",
                name="fleet_route_milestone",
            ),
            nullable=False,
            server_default="AT_HUB",
        ),
        sa.Column("hub_latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("hub_longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("pickup_latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("pickup_longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("destination_latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("destination_longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("current_latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("current_longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("route_waypoints", sa.JSON(), nullable=True),
        sa.Column("route_progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_location_update_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "route_progress >= 0 AND route_progress <= 100",
            name="tracking_progress_range",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["delivery_batches.id"]),
        sa.ForeignKeyConstraint(["vehicle_id"], ["fleet_vehicles.id"]),
        sa.ForeignKeyConstraint(["partner_id"], ["delivery_partners.id"]),
        sa.UniqueConstraint("batch_id", name="uq_delivery_tracking_batch_id"),
    )
    op.create_index("ix_delivery_tracking_vehicle_id", "delivery_tracking", ["vehicle_id"])
    op.create_index("ix_delivery_tracking_partner_id", "delivery_tracking", ["partner_id"])


def downgrade() -> None:
    op.drop_index("ix_delivery_tracking_partner_id", table_name="delivery_tracking")
    op.drop_index("ix_delivery_tracking_vehicle_id", table_name="delivery_tracking")
    op.drop_table("delivery_tracking")
    sa.Enum(name="fleet_route_milestone").drop(op.get_bind(), checkfirst=True)
    with op.batch_alter_table("delivery_assignments") as batch:
        batch.drop_index("ix_delivery_assignments_vehicle_id")
        batch.drop_index("ix_delivery_assignments_partner_id")
        batch.drop_constraint(
            "fk_delivery_assignments_vehicle_id_fleet_vehicles",
            type_="foreignkey",
        )
        batch.drop_constraint(
            "fk_delivery_assignments_partner_id_delivery_partners",
            type_="foreignkey",
        )
        batch.drop_column("item_count")
        batch.drop_column("vehicle_id")
        batch.drop_column("partner_id")
    op.drop_index("ix_delivery_partners_vehicle_id", table_name="delivery_partners")
    op.drop_index("ix_delivery_partners_campus_id", table_name="delivery_partners")
    op.drop_table("delivery_partners")
    op.drop_index("ix_fleet_vehicles_campus_id", table_name="fleet_vehicles")
    op.drop_table("fleet_vehicles")
    op.drop_table("fleet_class_configs")
    sa.Enum(name="delivery_tracking_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="fleet_allocation_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="vehicle_type").drop(op.get_bind(), checkfirst=True)
    with op.batch_alter_table("menu_items") as batch:
        batch.drop_constraint("ck_menu_items_load_units_positive", type="check")
        batch.drop_column("load_units")
    with op.batch_alter_table("restaurants") as batch:
        batch.drop_column("longitude")
        batch.drop_column("latitude")
    with op.batch_alter_table("campuses") as batch:
        batch.drop_column("longitude")
        batch.drop_column("latitude")
        batch.drop_column("operation_hub_longitude")
        batch.drop_column("operation_hub_latitude")
