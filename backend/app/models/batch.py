from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import BatchStatus
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.campus import Campus
    from app.models.delivery import DeliveryAssignment
    from app.models.delivery import DeliveryTracking
    from app.models.order import Order
    from app.models.restaurant import Restaurant
    from app.models.slot import Slot


class DeliveryBatch(TimestampMixin, Base):
    __tablename__ = "delivery_batches"
    __table_args__ = (
        CheckConstraint("total_delivery_charge >= 0", name="delivery_charge_nonnegative"),
        ForeignKeyConstraint(
            ["slot_id", "campus_id", "restaurant_id"],
            ["slots.id", "slots.campus_id", "slots.restaurant_id"],
            name="fk_delivery_batches_slot_campus_restaurant_slots",
        ),
        UniqueConstraint(
            "id",
            "slot_id",
            "campus_id",
            "restaurant_id",
            name="uq_delivery_batches_membership_context",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(nullable=False, unique=True)
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id"), nullable=False, index=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), nullable=False, index=True
    )
    status: Mapped[BatchStatus] = mapped_column(
        SqlEnum(
            BatchStatus,
            name="batch_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=BatchStatus.CREATED,
    )
    total_delivery_charge: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    slot: Mapped["Slot"] = relationship(back_populates="delivery_batch", foreign_keys=[slot_id])
    campus: Mapped["Campus"] = relationship()
    restaurant: Mapped["Restaurant"] = relationship(back_populates="delivery_batches")
    assignment: Mapped["DeliveryAssignment | None"] = relationship(back_populates="batch")
    tracking: Mapped["DeliveryTracking | None"] = relationship(
        back_populates="batch",
        uselist=False,
        foreign_keys="DeliveryTracking.batch_id",
    )
    orders: Mapped[list["Order"]] = relationship(
        back_populates="batch",
        foreign_keys="Order.batch_id",
    )
