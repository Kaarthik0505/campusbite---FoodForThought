from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import AssignmentStatus, BatchStatus, OrderStatus, PaymentStatus
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.batch import DeliveryBatch
    from app.models.campus import Campus
    from app.models.payment import PaymentAttempt
    from app.models.pickup import PickupRecord
    from app.models.restaurant import MenuItem, Restaurant
    from app.models.slot import Slot
    from app.models.user import User


class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("items_subtotal >= 0", name="items_subtotal_nonnegative"),
        CheckConstraint(
            "direct_item_tax_total >= 0",
            name="direct_item_tax_total_nonnegative",
        ),
        CheckConstraint(
            "shared_item_charge_amount >= 0",
            name="shared_item_charge_amount_nonnegative",
        ),
        CheckConstraint("delivery_fee >= 0", name="delivery_fee_nonnegative"),
        CheckConstraint("platform_fee >= 0", name="platform_fee_nonnegative"),
        CheckConstraint("total_amount >= 0", name="total_amount_nonnegative"),
        CheckConstraint(
            "total_amount = round(items_subtotal + direct_item_tax_total + "
            "shared_item_charge_amount + delivery_fee + platform_fee, 2)",
            name="total_amount_matches_components",
        ),
        ForeignKeyConstraint(
            ["slot_id", "campus_id", "restaurant_id"],
            ["slots.id", "slots.campus_id", "slots.restaurant_id"],
            name="fk_orders_slot_campus_restaurant_slots",
        ),
        ForeignKeyConstraint(
            ["batch_id", "slot_id", "campus_id", "restaurant_id"],
            [
                "delivery_batches.id",
                "delivery_batches.slot_id",
                "delivery_batches.campus_id",
                "delivery_batches.restaurant_id",
            ],
            name="fk_orders_batch_slot_campus_restaurant_delivery_batches",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    slot_id: Mapped[int] = mapped_column(nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), nullable=False, index=True
    )
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id"), nullable=False, index=True)
    status: Mapped[OrderStatus] = mapped_column(
        SqlEnum(
            OrderStatus,
            name="order_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=OrderStatus.PENDING_PAYMENT,
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        SqlEnum(
            PaymentStatus,
            name="payment_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=PaymentStatus.PENDING,
    )
    items_subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    direct_item_tax_total: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    shared_item_charge_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00")
    )
    platform_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    slot: Mapped["Slot"] = relationship(back_populates="orders", foreign_keys=[slot_id])
    batch: Mapped["DeliveryBatch | None"] = relationship(
        back_populates="orders",
        foreign_keys=[batch_id],
    )
    user: Mapped["User"] = relationship(back_populates="orders")
    restaurant: Mapped["Restaurant"] = relationship(back_populates="orders")
    campus: Mapped["Campus"] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order")
    payment_attempts: Mapped[list["PaymentAttempt"]] = relationship(back_populates="order")
    pickup_record: Mapped["PickupRecord | None"] = relationship(back_populates="order")

    @property
    def batch_status(self) -> BatchStatus | None:
        return self.batch.status if self.batch is not None else None

    @property
    def delivery_status(self) -> AssignmentStatus | None:
        if self.batch is None or self.batch.assignment is None:
            return None
        return self.batch.assignment.status

    @property
    def pickup_point_name(self) -> str:
        return self.campus.pickup_point_name


class OrderItem(TimestampMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "load_units_snapshot >= 1",
            name="load_units_snapshot_positive",
        ),
        CheckConstraint("unit_price >= 0", name="unit_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="line_total_nonnegative"),
        CheckConstraint("direct_tax_amount >= 0", name="direct_tax_amount_nonnegative"),
        CheckConstraint(
            "(rejected_at IS NULL) = (rejection_reason IS NULL)",
            name="rejection_fields_match",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    menu_item_id: Mapped[int] = mapped_column(
        ForeignKey("menu_items.id"), nullable=False, index=True
    )
    menu_item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False)
    load_units_snapshot: Mapped[int] = mapped_column(nullable=False, default=1)
    special_instructions: Mapped[str | None] = mapped_column(String(500))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    direct_tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )

    order: Mapped[Order] = relationship(back_populates="items")
    menu_item: Mapped["MenuItem"] = relationship(back_populates="order_items")
