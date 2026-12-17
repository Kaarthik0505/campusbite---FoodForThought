"""Use individual order fees and preserve menu item name snapshots.

Revision ID: d3c7b9a2e615
Revises: b7d5f3a2c841
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d3c7b9a2e615"
down_revision: str | None = "b7d5f3a2c841"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("delivery_fee", sa.Numeric(precision=10, scale=2), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("platform_fee", sa.Numeric(precision=10, scale=2), nullable=True),
    )
    op.execute(
        "UPDATE orders "
        "SET delivery_fee = delivery_share, platform_fee = 0.00"
    )
    op.alter_column(
        "orders",
        "delivery_fee",
        existing_type=sa.Numeric(precision=10, scale=2),
        nullable=False,
    )
    op.alter_column(
        "orders",
        "platform_fee",
        existing_type=sa.Numeric(precision=10, scale=2),
        nullable=False,
    )

    op.add_column(
        "order_items",
        sa.Column("menu_item_name", sa.String(length=160), nullable=True),
    )
    op.execute(
        "UPDATE order_items AS order_item "
        "SET menu_item_name = menu_item.name "
        "FROM menu_items AS menu_item "
        "WHERE order_item.menu_item_id = menu_item.id"
    )
    op.alter_column(
        "order_items",
        "menu_item_name",
        existing_type=sa.String(length=160),
        nullable=False,
    )

    op.drop_constraint(
        op.f("ck_orders_total_amount_matches_components"),
        "orders",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_orders_delivery_share_nonnegative"),
        "orders",
        type_="check",
    )
    op.drop_index("uq_orders_active_slot_user", table_name="orders")
    op.drop_column("orders", "delivery_share")

    op.create_check_constraint(
        op.f("ck_orders_delivery_fee_nonnegative"),
        "orders",
        "delivery_fee >= 0",
    )
    op.create_check_constraint(
        op.f("ck_orders_platform_fee_nonnegative"),
        "orders",
        "platform_fee >= 0",
    )
    op.create_check_constraint(
        op.f("ck_orders_total_amount_matches_components"),
        "orders",
        "total_amount = round(items_subtotal + delivery_fee + platform_fee, 2)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    duplicate_order = connection.execute(
        sa.text(
            "SELECT slot_id, user_id "
            "FROM orders "
            "WHERE status <> 'CANCELLED' "
            "GROUP BY slot_id, user_id "
            "HAVING COUNT(*) > 1 "
            "LIMIT 1"
        )
    ).first()
    if duplicate_order is not None:
        raise RuntimeError(
            "Cannot downgrade: multiple active orders per user/slot cannot fit the old schema"
        )

    op.drop_constraint(
        op.f("ck_orders_total_amount_matches_components"),
        "orders",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_orders_platform_fee_nonnegative"),
        "orders",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_orders_delivery_fee_nonnegative"),
        "orders",
        type_="check",
    )
    op.add_column(
        "orders",
        sa.Column("delivery_share", sa.Numeric(precision=10, scale=2), nullable=True),
    )
    op.execute("UPDATE orders SET delivery_share = delivery_fee + platform_fee")
    op.alter_column(
        "orders",
        "delivery_share",
        existing_type=sa.Numeric(precision=10, scale=2),
        nullable=False,
    )
    op.drop_column("orders", "platform_fee")
    op.drop_column("orders", "delivery_fee")
    op.drop_column("order_items", "menu_item_name")

    op.create_check_constraint(
        op.f("ck_orders_delivery_share_nonnegative"),
        "orders",
        "delivery_share >= 0",
    )
    op.create_check_constraint(
        op.f("ck_orders_total_amount_matches_components"),
        "orders",
        "total_amount = round(items_subtotal + delivery_share, 2)",
    )
    op.create_index(
        "uq_orders_active_slot_user",
        "orders",
        ["slot_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'CANCELLED'"),
        sqlite_where=sa.text("status <> 'CANCELLED'"),
    )
