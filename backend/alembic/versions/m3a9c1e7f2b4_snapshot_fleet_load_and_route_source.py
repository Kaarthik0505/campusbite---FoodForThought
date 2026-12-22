"""Snapshot item load requirements and identify schematic routes.

Revision ID: m3a9c1e7f2b4
Revises: l2f4a8c1d5e7
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = "m3a9c1e7f2b4"
down_revision: str | None = "l2f4a8c1d5e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("order_items") as batch:
        batch.add_column(
            sa.Column("load_units_snapshot", sa.Integer(), nullable=True)
        )

    op.execute(
        """
        UPDATE order_items
        SET load_units_snapshot = menu_items.load_units
        FROM menu_items
        WHERE order_items.menu_item_id = menu_items.id
        """
    )
    op.execute(
        "UPDATE order_items SET load_units_snapshot = 1 "
        "WHERE load_units_snapshot IS NULL"
    )
    with op.batch_alter_table("order_items") as batch:
        batch.alter_column(
            "load_units_snapshot",
            existing_type=sa.Integer(),
            nullable=False,
        )
        batch.create_check_constraint(
            "load_units_snapshot_positive",
            "load_units_snapshot >= 1",
        )

    with op.batch_alter_table("delivery_tracking") as batch:
        batch.add_column(
            sa.Column(
                "route_is_schematic",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("delivery_tracking") as batch:
        batch.drop_column("route_is_schematic")
    with op.batch_alter_table("order_items") as batch:
        batch.drop_constraint(
            "load_units_snapshot_positive",
            type_="check",
        )
        batch.drop_column("load_units_snapshot")
