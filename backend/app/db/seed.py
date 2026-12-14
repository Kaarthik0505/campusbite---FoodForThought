from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.campus import Campus
from app.models.enums import Role, SlotStatus
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User

DEMO_PASSWORD = "CampusBite-Demo-Only-2026!"


def seed_data() -> None:
    settings = get_settings()
    if settings.environment != "development":
        raise RuntimeError("Seed data may only be created in the development environment")

    with SessionLocal() as db:
        north = db.scalar(select(Campus).where(Campus.code == "NORTH"))
        if north is None:
            north = Campus(
                name="North Campus",
                code="NORTH",
                pickup_point_name="North Campus Main Gate",
                is_active=True,
            )
            db.add(north)
            db.flush()

        south = db.scalar(select(Campus).where(Campus.code == "SOUTH"))
        if south is None:
            south = Campus(
                name="South Campus",
                code="SOUTH",
                pickup_point_name="South Campus Library Entrance",
                is_active=True,
            )
            db.add(south)
            db.flush()

        restaurants: list[Restaurant] = []
        for campus, name, cuisine in (
            (north, "Campus Kitchen", "Indian"),
            (south, "Southside Bowl", "Asian"),
        ):
            restaurant = db.scalar(
                select(Restaurant).where(
                    Restaurant.campus_id == campus.id,
                    Restaurant.name == name,
                )
            )
            if restaurant is None:
                restaurant = Restaurant(
                    campus_id=campus.id,
                    name=name,
                    cuisine_type=cuisine,
                    base_delivery_fee=Decimal("50.00"),
                    is_active=True,
                )
                db.add(restaurant)
                db.flush()
            restaurants.append(restaurant)

        password_hash = hash_password(DEMO_PASSWORD)
        demo_users = (
            ("student.north@campusbite.local", "North Student", Role.STUDENT, north, None),
            ("student.south@campusbite.local", "South Student", Role.STUDENT, south, None),
            (
                "restaurant.north@campusbite.local",
                "North Restaurant Operator",
                Role.RESTAURANT,
                None,
                restaurants[0],
            ),
            (
                "restaurant.south@campusbite.local",
                "South Restaurant Operator",
                Role.RESTAURANT,
                None,
                restaurants[1],
            ),
            ("operations@campusbite.local", "CampusBite Operations", Role.OPERATIONS, None, None),
        )
        for email, full_name, role, campus, restaurant in demo_users:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                db.add(
                    User(
                        email=email,
                        full_name=full_name,
                        hashed_password=password_hash,
                        role=role,
                        campus_id=campus.id if campus is not None else None,
                        restaurant_id=restaurant.id if restaurant is not None else None,
                    )
                )
        db.flush()

        for restaurant, item_data in zip(
            restaurants,
            (
                (
                    ("Vegetable Rice Bowl", "Rice, vegetables, and house sauce.", "120.00"),
                    ("Paneer Wrap", "Paneer, salad, and mint dressing.", "95.00"),
                ),
                (
                    ("Tofu Noodle Bowl", "Noodles with tofu and vegetables.", "135.00"),
                    ("Chicken Rice Bowl", "Chicken, rice, and seasonal vegetables.", "155.00"),
                ),
            ),
            strict=True,
        ):
            for name, description, price in item_data:
                menu_item = db.scalar(
                    select(MenuItem).where(
                        MenuItem.restaurant_id == restaurant.id,
                        MenuItem.name == name,
                    )
                )
                if menu_item is None:
                    db.add(
                        MenuItem(
                            restaurant_id=restaurant.id,
                            name=name,
                            description=description,
                            price=Decimal(price),
                            is_available=True,
                        )
                    )

        north_student = db.scalar(
            select(User).where(User.email == "student.north@campusbite.local")
        )
        sample_slot = db.scalar(
            select(Slot).where(
                Slot.campus_id == north.id,
                Slot.restaurant_id == restaurants[0].id,
                Slot.status == SlotStatus.OPEN,
                Slot.expires_at > datetime.now(timezone.utc),
            )
        )
        if sample_slot is None:
            starts_at = datetime.now(timezone.utc) + timedelta(minutes=15)
            db.add(
                Slot(
                    campus_id=north.id,
                    restaurant_id=restaurants[0].id,
                    creator_id=north_student.id,
                    status=SlotStatus.OPEN,
                    duration_minutes=45,
                    starts_at=starts_at,
                    expires_at=starts_at + timedelta(minutes=45),
                )
            )
        db.commit()


if __name__ == "__main__":
    seed_data()
