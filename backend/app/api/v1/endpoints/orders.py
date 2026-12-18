from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_role
from app.db.session import get_db
from app.models.enums import OrderStatus, Role
from app.models.order import Order
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.order import OrderCreateRequest, OrderRead
from app.services.order_service import create_order

router = APIRouter()

AUTH_ERROR_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token"},
    403: {"model": ErrorResponse, "description": "Student role is required"},
}


@router.post(
    "",
    response_model=OrderRead,
    status_code=201,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Slot or menu item not found"},
        409: {"model": ErrorResponse, "description": "Slot, menu, or participation conflict"},
    },
)
def create_order_endpoint(
    request: OrderCreateRequest,
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> Order:
    return create_order(
        db,
        slot_id=request.slot_id,
        user_id=current_user.id,
        items=[(item.menu_item_id, item.quantity) for item in request.items],
    )


@router.get(
    "/me",
    response_model=list[OrderRead],
    responses=AUTH_ERROR_RESPONSES,
)
def list_my_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: OrderStatus | None = Query(default=None),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> list[Order]:
    query = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if status is not None:
        query = query.where(Order.status == status)
    return list(db.scalars(query).all())


@router.get(
    "/{order_id}",
    response_model=OrderRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Order not found"},
    },
)
def get_my_order(
    order_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> Order:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == current_user.id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order
