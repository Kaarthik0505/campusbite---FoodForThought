from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class PickupRecord(TimestampMixin, Base):
    __tablename__ = "pickup_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id"), nullable=False, unique=True
    )
    otp_code: Mapped[str] = mapped_column(String(16), nullable=False)
    qr_token: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    is_collected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)

    order: Mapped["Order"] = relationship(back_populates="pickup_record")
    verified_by: Mapped["User | None"] = relationship(
        back_populates="verified_pickups", foreign_keys=[verified_by_id]
    )
