from decimal import Decimal

from app.schemas.common import ORMModel


class RestaurantRead(ORMModel):
    id: int
    campus_id: int
    name: str
    cuisine_type: str
    base_delivery_fee: Decimal
    is_active: bool
    campus_name: str
    pickup_point_name: str
    description: str
    available_menu_item_count: int


class MenuItemRead(ORMModel):
    id: int
    restaurant_id: int
    name: str
    description: str | None
    price: Decimal
    is_available: bool
