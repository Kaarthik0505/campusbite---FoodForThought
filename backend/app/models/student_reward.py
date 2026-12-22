from sqlalchemy import CheckConstraint, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin


class StudentRewardLedger(TimestampMixin, Base):
    __tablename__ = "student_reward_ledger"
    __table_args__ = (
        CheckConstraint("coins > 0", name="coins_positive"),
        CheckConstraint("participant_count > 0", name="participant_count_positive"),
        UniqueConstraint("slot_id", "user_id", name="uq_student_reward_ledger_slot_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_student_reward_ledger_user_id_users"),
        nullable=False,
        index=True,
    )
    slot_id: Mapped[int] = mapped_column(
        ForeignKey("slots.id", name="fk_student_reward_ledger_slot_id_slots"),
        nullable=False,
        index=True,
    )
    participant_count: Mapped[int] = mapped_column(Integer, nullable=False)
    coins: Mapped[int] = mapped_column(Integer, nullable=False)
