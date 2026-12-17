from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import SlotStatus
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.batch import DeliveryBatch
    from app.models.campus import Campus
    from app.models.order import Order
    from app.models.restaurant import Restaurant
    from app.models.user import User


class Slot(TimestampMixin, Base):
    __tablename__ = "slots"
    __table_args__ = (
        CheckConstraint(
            "duration_minutes >= 30 AND duration_minutes <= 60",
            name="duration_minutes_range",
        ),
        CheckConstraint("starts_at < expires_at", name="valid_time_range"),
        UniqueConstraint(
            "id",
            "campus_id",
            "restaurant_id",
            name="uq_slots_id_campus_restaurant",
        ),
        Index("ix_slots_status_expires_at", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id"), nullable=False, index=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), nullable=False, index=True
    )
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[SlotStatus] = mapped_column(
        SqlEnum(
            SlotStatus,
            name="slot_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=SlotStatus.OPEN,
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    campus: Mapped["Campus"] = relationship(back_populates="slots")
    restaurant: Mapped["Restaurant"] = relationship(back_populates="slots")
    creator: Mapped["User"] = relationship(
        back_populates="slots_created",
        foreign_keys=[creator_id],
    )
    participants: Mapped[list["SlotParticipant"]] = relationship(back_populates="slot")
    orders: Mapped[list["Order"]] = relationship(
        back_populates="slot",
        foreign_keys="Order.slot_id",
    )
    delivery_batch: Mapped["DeliveryBatch | None"] = relationship(
        back_populates="slot",
        foreign_keys="DeliveryBatch.slot_id",
    )


class SlotParticipant(TimestampMixin, Base):
    __tablename__ = "slot_participants"
    __table_args__ = (
        Index(
            "uq_slot_participants_active_slot_user",
            "slot_id",
            "user_id",
            unique=True,
            postgresql_where=text("left_at IS NULL"),
            sqlite_where=text("left_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    slot: Mapped[Slot] = relationship(back_populates="participants")
    user: Mapped["User"] = relationship(back_populates="participants")


class SlotReminder(TimestampMixin, Base):
    __tablename__ = "slot_reminders"
    __table_args__ = (
        UniqueConstraint("slot_id", "user_id", name="uq_slot_reminders_slot_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    reminded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SlotEventOutbox(TimestampMixin, Base):
    __tablename__ = "slot_event_outbox"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_slot_event_outbox_dedupe_key"),
        Index(
            "ix_slot_event_outbox_pending",
            "next_attempt_at",
            "claim_expires_at",
            postgresql_where=text("delivered_at IS NULL AND discarded_at IS NULL"),
            sqlite_where=text("delivered_at IS NULL AND discarded_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        unique=True,
        default=uuid4,
    )
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), nullable=False, index=True)
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id"), nullable=False)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("delivery_batches.id", ondelete="RESTRICT"),
        index=True,
    )
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    claimed_by: Mapped[str | None] = mapped_column(String(36))
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
