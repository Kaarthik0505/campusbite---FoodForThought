from sqlalchemy import Enum as SqlEnum
from sqlalchemy import ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base
from app.models.enums import Role
from app.models.mixins import TimestampMixin


def normalize_email(email: str) -> str:
    return email.strip().lower()


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(
        SqlEnum(Role, name="user_role", values_callable=lambda enum: [item.value for item in enum]),
        nullable=False,
    )
    campus_id: Mapped[int | None] = mapped_column(ForeignKey("campuses.id"), index=True)
    restaurant_id: Mapped[int | None] = mapped_column(
        ForeignKey("restaurants.id"), index=True
    )

    campus: Mapped["Campus | None"] = relationship(back_populates="students")
    restaurant: Mapped["Restaurant | None"] = relationship(back_populates="users")
    slots_created: Mapped[list["Slot"]] = relationship(
        back_populates="creator", foreign_keys="Slot.creator_id"
    )
    participants: Mapped[list["SlotParticipant"]] = relationship(back_populates="user")
    orders: Mapped[list["Order"]] = relationship(back_populates="user")
    verified_pickups: Mapped[list["PickupRecord"]] = relationship(
        back_populates="verified_by", foreign_keys="PickupRecord.verified_by_id"
    )

    @validates("email")
    def normalize_email_on_assignment(self, _key: str, email: str) -> str:
        return normalize_email(email)


Index("uq_users_email_lower", func.lower(User.email), unique=True)
