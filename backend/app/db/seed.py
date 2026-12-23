from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.campus import Campus
from app.models.delivery import DeliveryPartner, FleetClassConfig, FleetVehicle
from app.models.enums import Role, SlotStatus, VehicleType
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User

DEMO_PASSWORD = "CampusBite-Demo-Only-2026!"

RESTAURANT_MENUS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "Campus Kitchen": (
        ("Vegetable Rice Bowl", "Rice, vegetables, and house sauce.", "120.00"),
        ("Paneer Wrap", "Paneer, salad, and mint dressing.", "95.00"),
        ("Masala Dosa", "Crisp rice crepe with potato masala and sambar.", "110.00"),
        ("Idli Sambar", "Steamed idlis served with sambar and coconut chutney.", "75.00"),
        ("Chole Bhature", "Spiced chickpeas with two fluffy bhature.", "130.00"),
        ("Paneer Butter Masala", "Paneer in a creamy tomato gravy, served with rice.", "180.00"),
        ("Dal Tadka Rice", "Yellow lentils tempered with spices and served over rice.", "125.00"),
        ("Vegetable Biryani", "Fragrant basmati rice with seasonal vegetables and raita.", "155.00"),
        ("Chicken Biryani", "Basmati rice layered with spiced chicken and herbs.", "195.00"),
        ("Chicken Tikka Wrap", "Tandoori chicken, onions, and mint yogurt in a wrap.", "145.00"),
        ("Egg Fried Rice", "Wok-tossed rice with egg, vegetables, and spring onion.", "135.00"),
        ("Aloo Paratha", "Potato-stuffed flatbread served with curd and pickle.", "90.00"),
        ("Samosa Pair", "Two crisp pastry parcels filled with spiced potatoes.", "55.00"),
        ("Vada Pav", "Spiced potato fritter in a bun with garlic chutney.", "65.00"),
        ("Pav Bhaji", "Mashed vegetable curry with toasted pav.", "115.00"),
        ("Lemon Rice", "South Indian rice tempered with lemon, peanuts, and curry leaves.", "95.00"),
        ("Curd Rice", "Cooling rice with yogurt, mustard seeds, and herbs.", "85.00"),
        ("Masala Chai", "Indian black tea simmered with milk and warming spices.", "35.00"),
        ("Mango Lassi", "Chilled yogurt drink blended with mango.", "70.00"),
        ("Gulab Jamun", "Two soft milk-solid dumplings in rose-scented syrup.", "60.00"),
        ("Vegetarian Thali", "Rice, dal, seasonal vegetables, roti, and a small dessert.", "210.00"),
        ("Paneer Kathi Roll", "Grilled paneer and peppers wrapped in flaky paratha.", "140.00"),
        ("Chicken Curry Rice", "Homestyle chicken curry served with steamed rice.", "185.00"),
        ("Tomato Shorba", "Light spiced tomato soup finished with fresh coriander.", "80.00"),
    ),
    "Southside Bowl": (
        ("Tofu Noodle Bowl", "Noodles with tofu and vegetables.", "135.00"),
        ("Chicken Rice Bowl", "Chicken, rice, and seasonal vegetables.", "155.00"),
        ("Vegetable Spring Rolls", "Crisp rolls filled with cabbage, carrot, and herbs.", "95.00"),
        ("Chicken Dumplings", "Steamed chicken dumplings with ginger-soy dip.", "145.00"),
        ("Vegetable Dumplings", "Steamed vegetable dumplings with sesame dipping sauce.", "125.00"),
        ("Tofu Stir-Fry", "Tofu and vegetables wok-tossed in a light soy glaze.", "160.00"),
        ("Chilli Garlic Noodles", "Wok-fried noodles with garlic, vegetables, and chilli.", "145.00"),
        ("Sesame Chicken Bowl", "Sesame chicken with rice and crisp greens.", "175.00"),
        ("Teriyaki Tofu Bowl", "Glazed tofu with rice, broccoli, and sesame.", "165.00"),
        ("Korean Vegetable Bibimbap", "Rice bowl with vegetables, egg, and gochujang on the side.", "170.00"),
        ("Korean Chicken Bibimbap", "Rice bowl with chicken, vegetables, egg, and gochujang.", "195.00"),
        ("Thai Green Curry Rice", "Vegetable green curry served with jasmine rice.", "175.00"),
        ("Thai Chicken Curry Rice", "Chicken green curry with jasmine rice.", "205.00"),
        ("Crispy Chilli Potatoes", "Golden potato bites tossed with sweet chilli sauce.", "115.00"),
        ("Veg Hakka Noodles", "Noodles tossed with cabbage, peppers, and spring onion.", "130.00"),
        ("Chicken Hakka Noodles", "Wok-tossed noodles with chicken and vegetables.", "165.00"),
        ("Sweet Corn Soup", "Warm sweet corn soup with scallions.", "75.00"),
        ("Hot and Sour Soup", "Peppery soup with mushrooms, vegetables, and tofu.", "85.00"),
        ("Edamame Snack Bowl", "Steamed edamame with sea salt and sesame.", "90.00"),
        ("Mango Sticky Rice", "Sweet coconut rice served with ripe mango.", "110.00"),
        ("Sesame Cucumber Salad", "Cucumber ribbons with rice vinegar and toasted sesame.", "80.00"),
        ("Veg Bao Buns", "Two soft steamed buns filled with glazed vegetables.", "120.00"),
        ("Chicken Bao Buns", "Two soft steamed buns filled with soy-glazed chicken.", "145.00"),
        ("Ginger Lemon Cooler", "Chilled lemon drink with fresh ginger.", "65.00"),
    ),
}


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
                latitude=Decimal("12.971600"),
                longitude=Decimal("77.594600"),
                operation_hub_latitude=Decimal("12.965000"),
                operation_hub_longitude=Decimal("77.588000"),
                is_active=True,
            )
            db.add(north)
            db.flush()
        elif north.latitude is None:
            north.latitude = Decimal("12.971600")
            north.longitude = Decimal("77.594600")
            north.operation_hub_latitude = Decimal("12.965000")
            north.operation_hub_longitude = Decimal("77.588000")

        south = db.scalar(select(Campus).where(Campus.code == "SOUTH"))
        if south is None:
            south = Campus(
                name="South Campus",
                code="SOUTH",
                pickup_point_name="South Campus Library Entrance",
                latitude=Decimal("12.935200"),
                longitude=Decimal("77.624500"),
                operation_hub_latitude=Decimal("12.928500"),
                operation_hub_longitude=Decimal("77.618000"),
                is_active=True,
            )
            db.add(south)
            db.flush()
        elif south.latitude is None:
            south.latitude = Decimal("12.935200")
            south.longitude = Decimal("77.624500")
            south.operation_hub_latitude = Decimal("12.928500")
            south.operation_hub_longitude = Decimal("77.618000")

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
                    latitude=north.latitude if campus.id == north.id else south.latitude,
                    longitude=north.longitude if campus.id == north.id else south.longitude,
                    is_active=True,
                )
                db.add(restaurant)
                db.flush()
            elif restaurant.latitude is None:
                restaurant.latitude = campus.latitude
                restaurant.longitude = campus.longitude
            restaurants.append(restaurant)

        password_hash = hash_password(DEMO_PASSWORD)
        demo_users = (
            ("student.north@campusbite.local", "North Student", Role.STUDENT, north, None),
            ("student2.north@campusbite.local", "North Student 2", Role.STUDENT, north, None),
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
            elif email == "student2.north@campusbite.local":
                user.full_name = full_name
                user.hashed_password = password_hash
                user.role = role
                user.campus_id = campus.id if campus is not None else None
                user.restaurant_id = restaurant.id if restaurant is not None else None
        db.flush()

        class_defaults = (
            (VehicleType.TWO_WHEELER, 4, 1, 8),
            (VehicleType.MINI_TRUCK, 2, 9, 25),
            (VehicleType.CARGO_VAN, 2, 26, 60),
        )
        for vehicle_type, maximum_count, minimum_capacity, maximum_capacity in class_defaults:
            config = db.scalar(
                select(FleetClassConfig).where(
                    FleetClassConfig.vehicle_type == vehicle_type
                )
            )
            if config is None:
                db.add(
                    FleetClassConfig(
                        vehicle_type=vehicle_type,
                        maximum_fleet_count=maximum_count,
                        minimum_vehicle_capacity=minimum_capacity,
                        maximum_vehicle_capacity=maximum_capacity,
                    )
                )

        vehicle_defaults = (
            ("TWO-WHEELER-1", "Two-wheeler 1", VehicleType.TWO_WHEELER, 1, 8),
            ("MINI-TRUCK-1", "Mini truck 1", VehicleType.MINI_TRUCK, 9, 25),
            ("CARGO-VAN-1", "Cargo van 1", VehicleType.CARGO_VAN, 26, 60),
        )
        for campus in (north, south):
            vehicles: dict[VehicleType, FleetVehicle] = {}
            for code_suffix, name_suffix, vehicle_type, minimum, maximum in vehicle_defaults:
                code = f"{campus.code}-{code_suffix}"
                vehicle = db.scalar(
                    select(FleetVehicle).where(FleetVehicle.code == code)
                )
                if vehicle is None:
                    vehicle = FleetVehicle(
                        code=code,
                        name=f"{campus.name} {name_suffix}",
                        vehicle_type=vehicle_type,
                        campus_id=campus.id,
                        min_item_capacity=minimum,
                        max_item_capacity=maximum,
                        is_active=True,
                        is_operational=True,
                        is_available=True,
                        latitude=campus.operation_hub_latitude or campus.latitude,
                        longitude=campus.operation_hub_longitude or campus.longitude,
                    )
                    db.add(vehicle)
                    db.flush()
                vehicles[vehicle_type] = vehicle

            partner_defaults = (
                ("two-wheeler-partner@campusbite.local", "Two-wheeler Partner", "+910000000001", VehicleType.TWO_WHEELER),
                ("mini-truck-partner@campusbite.local", "Mini-truck Partner", "+910000000002", VehicleType.MINI_TRUCK),
                ("cargo-partner@campusbite.local", "Cargo Partner", "+910000000003", VehicleType.CARGO_VAN),
            )
            for email, name, phone, vehicle_type in partner_defaults:
                partner = db.scalar(
                    select(DeliveryPartner).where(DeliveryPartner.phone == phone)
                )
                if partner is None:
                    partner = DeliveryPartner(
                        name=name,
                        phone=phone,
                        campus_id=campus.id,
                        vehicle_id=vehicles[vehicle_type].id,
                        is_active=True,
                        is_approved=True,
                        is_available=True,
                    )
                    db.add(partner)

        for restaurant in restaurants:
            item_data = RESTAURANT_MENUS[restaurant.name]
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
                            load_units=1,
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
                Slot.expires_at > datetime.now(UTC),
            )
        )
        if sample_slot is None:
            starts_at = datetime.now(UTC) + timedelta(minutes=15)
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
