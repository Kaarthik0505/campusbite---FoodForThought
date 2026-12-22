from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    AssignmentStatus,
    DeliveryTrackingStatus,
    FleetAllocationStatus,
    FleetRouteMilestone,
    VehicleType,
)
from app.models.mixins import TimestampMixin


class DeliveryAssignment(TimestampMixin, Base):
    __tablename__ = "delivery_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("delivery_batches.id"), nullable=False, unique=True
    )
    partner_name: Mapped[str | None] = mapped_column(String(160))
    partner_phone: Mapped[str | None] = mapped_column(String(32))
    partner_id: Mapped[int | None] = mapped_column(
        ForeignKey("delivery_partners.id"), index=True, nullable=True
    )
    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey("fleet_vehicles.id"), index=True, nullable=True
    )
    item_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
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
    partner: Mapped["DeliveryPartner | None"] = relationship(back_populates="assignments")
    vehicle: Mapped["FleetVehicle | None"] = relationship(back_populates="assignments")


class FleetVehicle(TimestampMixin, Base):
    __tablename__ = "fleet_vehicles"
    __table_args__ = (
        CheckConstraint("min_item_capacity >= 1", name="fleet_vehicle_min_capacity_positive"),
        CheckConstraint(
            "max_item_capacity >= min_item_capacity",
            name="fleet_vehicle_capacity_range",
        ),
        UniqueConstraint("code", name="uq_fleet_vehicles_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    vehicle_type: Mapped[VehicleType] = mapped_column(
        SqlEnum(VehicleType, name="vehicle_type", values_callable=lambda item: [x.value for x in item]),
        nullable=False,
    )
    campus_id: Mapped[int] = mapped_column(
        ForeignKey("campuses.id"), nullable=False, index=True
    )
    min_item_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    max_item_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_operational: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)

    campus: Mapped["Campus"] = relationship()
    partners: Mapped[list["DeliveryPartner"]] = relationship(back_populates="vehicle")
    assignments: Mapped[list["DeliveryAssignment"]] = relationship(back_populates="vehicle")


class FleetClassConfig(TimestampMixin, Base):
    __tablename__ = "fleet_class_configs"
    __table_args__ = (
        CheckConstraint("maximum_fleet_count >= 0", name="fleet_class_max_count_nonnegative"),
        CheckConstraint("minimum_vehicle_capacity >= 1", name="fleet_class_min_capacity_positive"),
        CheckConstraint(
            "maximum_vehicle_capacity >= minimum_vehicle_capacity",
            name="fleet_class_capacity_range",
        ),
        UniqueConstraint("vehicle_type", name="uq_fleet_class_configs_vehicle_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_type: Mapped[VehicleType] = mapped_column(
        SqlEnum(VehicleType, name="vehicle_type", values_callable=lambda item: [x.value for x in item]),
        nullable=False,
    )
    maximum_fleet_count: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_vehicle_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    maximum_vehicle_capacity: Mapped[int] = mapped_column(Integer, nullable=False)


class DeliveryPartner(TimestampMixin, Base):
    __tablename__ = "delivery_partners"
    __table_args__ = (UniqueConstraint("phone", name="uq_delivery_partners_phone"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    campus_id: Mapped[int] = mapped_column(
        ForeignKey("campuses.id"), nullable=False, index=True
    )
    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey("fleet_vehicles.id"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    campus: Mapped["Campus"] = relationship()
    vehicle: Mapped["FleetVehicle | None"] = relationship(back_populates="partners")
    assignments: Mapped[list["DeliveryAssignment"]] = relationship(back_populates="partner")


class DeliveryTracking(TimestampMixin, Base):
    __tablename__ = "delivery_tracking"
    __table_args__ = (
        UniqueConstraint("batch_id", name="uq_delivery_tracking_batch_id"),
        CheckConstraint("route_progress >= 0 AND route_progress <= 100", name="tracking_progress_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("delivery_batches.id"), nullable=False, unique=True
    )
    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey("fleet_vehicles.id"), index=True, nullable=True
    )
    partner_id: Mapped[int | None] = mapped_column(
        ForeignKey("delivery_partners.id"), index=True, nullable=True
    )
    status: Mapped[DeliveryTrackingStatus] = mapped_column(
        SqlEnum(
            DeliveryTrackingStatus,
            name="delivery_tracking_status",
            values_callable=lambda item: [x.value for x in item],
        ),
        nullable=False,
        default=DeliveryTrackingStatus.AWAITING_ALLOCATION,
    )
    allocation_status: Mapped[FleetAllocationStatus] = mapped_column(
        SqlEnum(
            FleetAllocationStatus,
            name="fleet_allocation_status",
            values_callable=lambda item: [x.value for x in item],
        ),
        nullable=False,
        default=FleetAllocationStatus.PENDING,
    )
    allocation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    order_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    order_items: Mapped[list | None] = mapped_column(JSON, nullable=True)
    hub_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    hub_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    pickup_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    pickup_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    destination_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    destination_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    current_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    current_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    route_waypoints: Mapped[list | None] = mapped_column(JSON, nullable=True)
    route_progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    used_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remaining_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    route_milestone: Mapped[FleetRouteMilestone] = mapped_column(
        SqlEnum(
            FleetRouteMilestone,
            name="fleet_route_milestone",
            values_callable=lambda item: [x.value for x in item],
        ),
        nullable=False,
        default=FleetRouteMilestone.AT_HUB,
    )
    used_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remaining_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    route_milestone: Mapped[FleetRouteMilestone] = mapped_column(
        SqlEnum(
            FleetRouteMilestone,
            name="fleet_route_milestone",
            values_callable=lambda item: [x.value for x in item],
        ),
        nullable=False,
        default=FleetRouteMilestone.AT_HUB,
    )
    last_location_update_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    batch: Mapped["DeliveryBatch"] = relationship(back_populates="tracking")
    vehicle: Mapped["FleetVehicle | None"] = relationship()
    partner: Mapped["DeliveryPartner | None"] = relationship()
