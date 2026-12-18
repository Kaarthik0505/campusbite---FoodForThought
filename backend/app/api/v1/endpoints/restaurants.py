from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.db.session import get_db
from app.models.campus import Campus
from app.models.enums import Role
from app.models.restaurant import MenuItem, Restaurant
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.restaurant import MenuItemRead, RestaurantRead

router = APIRouter()

AUTH_ERROR_RESPONSES = {
    401: {
        "model": ErrorResponse,
        "description": "Missing, invalid, or expired bearer token",
    },
    403: {
        "model": ErrorResponse,
        "description": "Student role or active campus is required",
    },
}


def _active_student_campus(current_user: User, db: Session) -> Campus:
    if current_user.campus_id is None:
        raise HTTPException(
            status_code=403,
            detail="Student account is not associated with a campus",
        )

    campus = db.get(Campus, current_user.campus_id)
    if campus is None or not campus.is_active:
        raise HTTPException(status_code=403, detail="Student campus is unavailable")
    return campus


def _restaurant_read(
    restaurant: Restaurant,
    campus: Campus,
    available_menu_item_count: int,
) -> RestaurantRead:
    return RestaurantRead(
        id=restaurant.id,
        campus_id=restaurant.campus_id,
        name=restaurant.name,
        cuisine_type=restaurant.cuisine_type,
        base_delivery_fee=restaurant.base_delivery_fee,
        is_active=restaurant.is_active,
        campus_name=campus.name,
        pickup_point_name=campus.pickup_point_name,
        description=f"{restaurant.cuisine_type} cuisine available across participating campuses.",
        available_menu_item_count=available_menu_item_count,
    )


def _get_active_restaurant(db: Session, restaurant_id: int) -> Restaurant | None:
    return db.scalar(
        select(Restaurant).where(
            Restaurant.id == restaurant_id,
            Restaurant.is_active.is_(True),
        )
    )


@router.get("", response_model=list[RestaurantRead], responses=AUTH_ERROR_RESPONSES)
def list_restaurants(
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> list[RestaurantRead]:
    campus = _active_student_campus(current_user, db)
    available_count = (
        select(func.count(MenuItem.id))
        .where(
            MenuItem.restaurant_id == Restaurant.id,
            MenuItem.is_available.is_(True),
        )
        .correlate(Restaurant)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Restaurant, available_count)
        .where(
            Restaurant.is_active.is_(True),
        )
        .order_by(Restaurant.name, Restaurant.id)
    ).all()
    return [
        _restaurant_read(restaurant, campus, menu_count)
        for restaurant, menu_count in rows
    ]


@router.get(
    "/{restaurant_id}",
    response_model=RestaurantRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Restaurant not found"},
    },
)
def get_restaurant(
    restaurant_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> RestaurantRead:
    campus = _active_student_campus(current_user, db)
    result = _get_active_restaurant(db, restaurant_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    restaurant = result
    available_count = db.scalar(
        select(func.count(MenuItem.id)).where(
            MenuItem.restaurant_id == restaurant.id,
            MenuItem.is_available.is_(True),
        )
    )
    return _restaurant_read(restaurant, campus, available_count or 0)


@router.get(
    "/{restaurant_id}/menu",
    response_model=list[MenuItemRead],
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Restaurant not found"},
    },
)
def get_restaurant_menu(
    restaurant_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> list[MenuItemRead]:
    campus = _active_student_campus(current_user, db)
    result = _get_active_restaurant(db, restaurant_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    restaurant = result
    return list(
        db.scalars(
            select(MenuItem)
            .where(MenuItem.restaurant_id == restaurant.id)
            .order_by(MenuItem.is_available.desc(), MenuItem.name, MenuItem.id)
        ).all()
    )
