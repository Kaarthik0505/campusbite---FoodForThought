from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.main import app
from app.models.campus import Campus
from app.models.enums import Role
from app.models.restaurant import MenuItem, Restaurant
from app.models.user import User


def create_student(
    db: Session,
    *,
    email: str,
    campus_id: int | None,
    role: Role = Role.STUDENT,
) -> User:
    user = User(
        email=email,
        full_name=email.split("@", maxsplit=1)[0],
        hashed_password="unused",
        role=role,
        campus_id=campus_id,
    )
    db.add(user)
    db.commit()
    return user


def create_campus(db: Session, code: str, *, is_active: bool = True) -> Campus:
    campus = Campus(
        name=f"{code.title()} Campus",
        code=code,
        pickup_point_name=f"{code.title()} Main Gate",
        is_active=is_active,
    )
    db.add(campus)
    db.commit()
    return campus


def create_restaurant(
    db: Session,
    campus: Campus,
    name: str,
    *,
    is_active: bool = True,
) -> Restaurant:
    restaurant = Restaurant(
        campus_id=campus.id,
        name=name,
        cuisine_type="Indian",
        base_delivery_fee=Decimal("45.00"),
        is_active=is_active,
    )
    db.add(restaurant)
    db.commit()
    return restaurant


def request_as(client, path: str, user: User):
    token = create_access_token(str(user.id))
    return client.get(path, headers={"Authorization": f"Bearer {token}"})


def test_restaurant_discovery_is_platform_wide_for_active_restaurants(
    client,
    db: Session,
) -> None:
    campus = create_campus(db, "NORTH")
    other_campus = create_campus(db, "SOUTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    create_restaurant(db, campus, "Closed Kitchen", is_active=False)
    create_restaurant(db, other_campus, "Southside Bowl")
    db.add_all(
        [
            MenuItem(
                restaurant_id=restaurant.id,
                name="Available bowl",
                description="Freshly prepared bowl.",
                price=Decimal("120.00"),
                is_available=True,
            ),
            MenuItem(
                restaurant_id=restaurant.id,
                name="Sold out bowl",
                description="Temporarily unavailable.",
                price=Decimal("135.00"),
                is_available=False,
            ),
        ]
    )
    db.commit()
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, "/api/v1/restaurants", student)

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == [
        "Campus Kitchen",
        "Southside Bowl",
    ]
    assert response.json()[0]["available_menu_item_count"] == 1
    assert response.json()[1]["available_menu_item_count"] == 0


def test_student_can_read_restaurant_details_and_menu_availability(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    db.add_all(
        [
            MenuItem(
                restaurant_id=restaurant.id,
                name="Available bowl",
                description="Rice and vegetables.",
                price=Decimal("120.00"),
                is_available=True,
            ),
            MenuItem(
                restaurant_id=restaurant.id,
                name="Unavailable bowl",
                description="Not currently available.",
                price=Decimal("135.00"),
                is_available=False,
            ),
        ]
    )
    db.commit()
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    details = request_as(client, f"/api/v1/restaurants/{restaurant.id}", student)
    menu = request_as(client, f"/api/v1/restaurants/{restaurant.id}/menu", student)

    assert details.status_code == 200
    assert details.json()["description"] == "Indian cuisine available across participating campuses."
    assert menu.status_code == 200
    assert {item["name"]: item["is_available"] for item in menu.json()} == {
        "Available bowl": True,
        "Unavailable bowl": False,
    }


def test_inactive_restaurant_is_hidden(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    other_campus = create_campus(db, "SOUTH")
    other_restaurant = create_restaurant(db, other_campus, "Southside Bowl")
    inactive_restaurant = create_restaurant(db, campus, "Closed Kitchen", is_active=False)
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    other_response = request_as(client, f"/api/v1/restaurants/{other_restaurant.id}", student)
    inactive_response = request_as(
        client,
        f"/api/v1/restaurants/{inactive_restaurant.id}/menu",
        student,
    )

    assert other_response.status_code == 200
    assert inactive_response.status_code == 404


def test_nonexistent_restaurant_detail_returns_404(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, "/api/v1/restaurants/999", student)

    assert response.status_code == 404


def test_nonexistent_restaurant_menu_returns_404(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, "/api/v1/restaurants/999/menu", student)

    assert response.status_code == 404


def test_student_can_read_other_campus_restaurant_menu(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    other_campus = create_campus(db, "SOUTH")
    restaurant = create_restaurant(db, other_campus, "Southside Bowl")
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, f"/api/v1/restaurants/{restaurant.id}/menu", student)

    assert response.status_code == 200
    assert response.json() == []


def test_empty_restaurant_menu_returns_empty_list(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, f"/api/v1/restaurants/{restaurant.id}/menu", student)

    assert response.status_code == 200
    assert response.json() == []


def test_restaurant_discovery_remains_platform_wide_when_student_campus_has_no_restaurant(
    client,
    db: Session,
) -> None:
    campus = create_campus(db, "NORTH")
    other_campus = create_campus(db, "SOUTH")
    create_restaurant(db, other_campus, "Southside Bowl")
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, "/api/v1/restaurants", student)

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Southside Bowl"]


def test_menu_price_is_serialized_as_decimal_string(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    db.add(
        MenuItem(
            restaurant_id=restaurant.id,
            name="Decimal test dish",
            description="Price serialization test.",
            price=Decimal("123.40"),
            is_available=True,
        )
    )
    db.commit()
    student = create_student(db, email="north.student@example.test", campus_id=campus.id)

    response = request_as(client, f"/api/v1/restaurants/{restaurant.id}/menu", student)

    assert response.status_code == 200
    assert response.json()[0]["price"] == "123.40"


def test_north_and_south_students_see_and_access_both_restaurants(client, db: Session) -> None:
    north = create_campus(db, "NORTH")
    south = create_campus(db, "SOUTH")
    campus_kitchen = create_restaurant(db, north, "Campus Kitchen")
    southside_bowl = create_restaurant(db, south, "Southside Bowl")
    north_student = create_student(
        db,
        email="north.student@example.test",
        campus_id=north.id,
    )
    south_student = create_student(
        db,
        email="south.student@example.test",
        campus_id=south.id,
    )

    for student in (north_student, south_student):
        discovery = request_as(client, "/api/v1/restaurants", student)
        assert discovery.status_code == 200
        assert {item["name"] for item in discovery.json()} == {
            "Campus Kitchen",
            "Southside Bowl",
        }

        for restaurant in (campus_kitchen, southside_bowl):
            detail = request_as(
                client,
                f"/api/v1/restaurants/{restaurant.id}",
                student,
            )
            menu = request_as(
                client,
                f"/api/v1/restaurants/{restaurant.id}/menu",
                student,
            )
            assert detail.status_code == 200
            assert menu.status_code == 200


def test_restaurant_openapi_documents_auth_and_not_found_errors() -> None:
    paths = app.openapi()["paths"]
    expected_error_codes = {
        "/api/v1/restaurants": ("401", "403"),
        "/api/v1/restaurants/{restaurant_id}": ("401", "403", "404"),
        "/api/v1/restaurants/{restaurant_id}/menu": ("401", "403", "404"),
    }

    for path, error_codes in expected_error_codes.items():
        responses = paths[path]["get"]["responses"]
        for error_code in error_codes:
            response_schema = responses[error_code]["content"]["application/json"]["schema"]
            assert response_schema == {
                "$ref": "#/components/schemas/ErrorResponse",
            }


def test_restaurant_discovery_requires_student_role_and_active_campus(client, db: Session) -> None:
    campus = create_campus(db, "NORTH")
    restaurant = create_restaurant(db, campus, "Campus Kitchen")
    restaurant_user = create_student(
        db,
        email="restaurant@example.test",
        campus_id=campus.id,
        role=Role.RESTAURANT,
    )
    campusless_student = create_student(
        db,
        email="campusless@example.test",
        campus_id=None,
    )
    inactive_campus = create_campus(db, "CLOSED", is_active=False)
    inactive_student = create_student(
        db,
        email="inactive@example.test",
        campus_id=inactive_campus.id,
    )

    unauthenticated = client.get("/api/v1/restaurants")
    wrong_role_list = request_as(client, "/api/v1/restaurants", restaurant_user)
    wrong_role_detail = request_as(
        client,
        f"/api/v1/restaurants/{restaurant.id}",
        restaurant_user,
    )
    wrong_role_menu = request_as(
        client,
        f"/api/v1/restaurants/{restaurant.id}/menu",
        restaurant_user,
    )
    campusless = request_as(client, "/api/v1/restaurants", campusless_student)
    inactive = request_as(client, "/api/v1/restaurants", inactive_student)

    assert unauthenticated.status_code == 401
    assert wrong_role_list.status_code == 403
    assert wrong_role_detail.status_code == 403
    assert wrong_role_menu.status_code == 403
    assert campusless.status_code == 403
    assert inactive.status_code == 403
