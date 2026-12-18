from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import AssignmentStatus
from app.models.mixins import TimestampMixin


class DeliveryAssignment(TimestampMixin, Base):
    __tablename__ = "delivery_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("delivery_batches.id"), nullable=False, unique=True
    )
    partner_name: Mapped[str | None] = mapped_column(String(160))
    partner_phone: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[AssignmentStatus] = mapped_column(
        SqlEnum(
            AssignmentStatus,
            name="assignment_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=AssignmentStatus.UNASSIGNED,
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    batch: Mapped["DeliveryBatch"] = relationship(back_populates="assignment")
