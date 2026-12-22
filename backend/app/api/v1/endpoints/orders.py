from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Path, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_role
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.delivery import DeliveryTracking
from app.models.enums import OrderStatus, Role
from app.models.order import Order
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.order import OrderCreateRequest, OrderRead
from app.schemas.payment import (
    OrderPaymentSummaryRead,
    OrderCancellationRead,
    PaymentActionRead,
    PaymentAttemptRead,
    PaymentOperationRequest,
)
from app.schemas.pickup import PickupCredentialRead
from app.services.order_service import OrderItemSelection, create_order
from app.services.payment_service import (
    cancel_order,
    get_order_payment_summary,
    item_refund_statuses,
    initiate_payment,
    list_payment_attempts,
)
from app.services.pickup_service import get_student_pickup_credential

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
        items=[
            OrderItemSelection(
                menu_item_id=item.menu_item_id,
                quantity=item.quantity,
                special_instructions=item.special_instructions,
            )
            for item in request.items
        ],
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
        .options(
            selectinload(Order.items),
            selectinload(Order.campus),
            selectinload(Order.batch).selectinload(DeliveryBatch.assignment),
        )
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
) -> OrderRead:
    order = db.scalar(
        select(Order)
        .options(
            selectinload(Order.items),
            selectinload(Order.campus),
            selectinload(Order.batch).selectinload(DeliveryBatch.assignment),
        )
        .where(Order.id == order_id, Order.user_id == current_user.id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    order_read = OrderRead.model_validate(order)
    refund_status_by_item = item_refund_statuses(db, [order.id])
    tracking = None
    if order.batch_id is not None:
        tracking = db.scalar(
            select(DeliveryTracking).where(DeliveryTracking.batch_id == order.batch_id)
        )
    return order_read.model_copy(
        update={
            "items": [
                item.model_copy(
                    update={"refund_status": refund_status_by_item.get(item.id)}
                )
                for item in order_read.items
            ],
            "fleet_status": tracking.status.value if tracking else None,
            "route_milestone": tracking.route_milestone.value if tracking else None,
            "route_progress": tracking.route_progress if tracking else None,
            "route_is_schematic": tracking.route_is_schematic if tracking else None,
        }
    )


@router.get(
    "/{order_id}/pickup",
    response_model=PickupCredentialRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Order not found"},
        409: {"model": ErrorResponse, "description": "Pickup credential is unavailable"},
    },
)
def get_my_pickup_credential(
    response: Response,
    order_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> PickupCredentialRead:
    response.headers["Cache-Control"] = "no-store"
    record = get_student_pickup_credential(
        db,
        order_id=order_id,
        user_id=current_user.id,
    )
    return PickupCredentialRead(
        order_id=record.order_id,
        otp_code=record.otp_code,
        qr_token=record.qr_token,
    )


@router.post(
    "/{order_id}/payments",
    response_model=PaymentActionRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Order not found"},
        409: {"model": ErrorResponse, "description": "Order or slot is not eligible"},
    },
)
def initiate_order_payment(
    order_id: int = Path(gt=0),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    request: PaymentOperationRequest | None = Body(default=None),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> PaymentActionRead:
    del request
    action = initiate_payment(
        db,
        order_id=order_id,
        user_id=current_user.id,
        idempotency_key=idempotency_key,
    )
    if action.attempt is None:
        raise RuntimeError("Payment service returned no payment attempt")
    return PaymentActionRead(attempt=action.attempt, order=action.order)


@router.get(
    "/{order_id}/payments",
    response_model=list[PaymentAttemptRead],
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Order not found"},
    },
)
def get_order_payment_history(
    order_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> list[PaymentAttemptRead]:
    return list_payment_attempts(db, order_id=order_id, user_id=current_user.id)


@router.get(
    "/{order_id}/payments/summary",
    response_model=OrderPaymentSummaryRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Order not found"},
    },
)
def get_order_payment_summary_read(
    order_id: int = Path(gt=0),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> OrderPaymentSummaryRead:
    summary = get_order_payment_summary(
        db, order_id=order_id, user_id=current_user.id
    )
    return OrderPaymentSummaryRead(
        order_id=order_id,
        original_payment_amount=summary.original_payment_amount,
        successful_refund_total=summary.successful_refund_total,
        net_paid_amount=summary.net_paid_amount,
    )


@router.post(
    "/{order_id}/cancel",
    response_model=OrderCancellationRead,
    responses={
        **AUTH_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Order not found"},
        409: {"model": ErrorResponse, "description": "Order or slot is not eligible"},
    },
)
def cancel_student_order(
    order_id: int = Path(gt=0),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    request: PaymentOperationRequest | None = Body(default=None),
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> OrderCancellationRead:
    del request
    action = cancel_order(
        db,
        order_id=order_id,
        user_id=current_user.id,
        idempotency_key=idempotency_key,
    )
    return OrderCancellationRead(order=action.order, refund_attempt=action.attempt)
