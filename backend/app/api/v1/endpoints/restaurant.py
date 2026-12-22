from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.exceptions import DomainError
from app.db.session import get_db
from app.models.batch import DeliveryBatch
from app.models.enums import BatchStatus, Role
from app.models.delivery import DeliveryTracking
from app.models.user import User
from app.schemas.restaurant import (
    BatchDetailRead,
    BatchOrderItemRead,
    BatchOrderRead,
    BatchQueueItem,
    BatchQueuePage,
    BatchSlotContextRead,
    PreparationItemRead,
    PreparationUpdateRequest,
    RejectItemsRequest,
    RestaurantOverviewRead,
    RestaurantSummaryRead,
)
from app.schemas.websocket import EventType
from app.services.restaurant_batch_service import (
    accept_batch,
    get_batch_detail,
    list_batches,
    load_batch_orders,
    mark_preparing,
    mark_ready,
    reject_items,
    restaurant_overview,
)
from app.services.payment_service import item_refund_statuses
from app.services.fleet_service import allocate_ready_batch
from app.websocket.events import (
    batch_event_payload,
    publish_batch_event,
    publish_operations_event,
    publish_order_rejected_event,
)

router = APIRouter()

restaurant_user = require_role(Role.RESTAURANT)


def _queue_item(
    batch: DeliveryBatch, counts: dict[int, tuple[int, int]]
) -> BatchQueueItem:
    order_count, item_count = counts.get(batch.id, (0, 0))
    return BatchQueueItem(
        id=batch.id,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        slot_id=batch.slot_id,
        campus_id=batch.campus_id,
        restaurant_id=batch.restaurant_id,
        status=batch.status,
        total_delivery_charge=batch.total_delivery_charge,
        finalized_at=batch.finalized_at,
        order_count=order_count,
        item_count=item_count,
    )


def _detail_response(db: Session, batch: DeliveryBatch) -> BatchDetailRead:
    orders = load_batch_orders(db, batch)
    tracking = db.scalar(
        select(DeliveryTracking).where(DeliveryTracking.batch_id == batch.id)
    )
    vehicle = tracking.vehicle if tracking is not None else None
    refund_statuses = item_refund_statuses(db, [order.id for order in orders])
    preparation: dict[int, PreparationItemRead] = {}
    order_reads: list[BatchOrderRead] = []
    for order in orders:
        item_reads = [
            BatchOrderItemRead(
                id=item.id,
                menu_item_id=item.menu_item_id,
                name=item.menu_item_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
                special_instructions=item.special_instructions,
                rejected_at=item.rejected_at,
                rejection_reason=item.rejection_reason,
                refund_status=refund_statuses.get(item.id),
            )
            for item in order.items
        ]
        for item in order.items:
            if item.rejected_at is not None:
                continue
            current = preparation.get(item.menu_item_id)
            if current is None:
                preparation[item.menu_item_id] = PreparationItemRead(
                    menu_item_id=item.menu_item_id,
                    name=item.menu_item_name,
                    quantity=item.quantity,
                )
            else:
                current.quantity += item.quantity
        order_reads.append(
            BatchOrderRead(
                id=order.id,
                status=order.status,
                payment_status=order.payment_status,
                items_subtotal=order.items_subtotal,
                direct_item_tax_total=order.direct_item_tax_total,
                shared_item_charge_amount=order.shared_item_charge_amount,
                delivery_fee=order.delivery_fee,
                platform_fee=order.platform_fee,
                total_amount=order.total_amount,
                created_at=order.created_at,
                items=item_reads,
            )
        )
    slot = batch.slot
    return BatchDetailRead(
        id=batch.id,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        slot_id=batch.slot_id,
        campus_id=batch.campus_id,
        restaurant_id=batch.restaurant_id,
        status=batch.status,
        total_delivery_charge=batch.total_delivery_charge,
        finalized_at=batch.finalized_at,
        slot=BatchSlotContextRead(
            id=slot.id,
            status=slot.status,
            starts_at=slot.starts_at,
            expires_at=slot.expires_at,
            duration_minutes=slot.duration_minutes,
        ),
        orders=order_reads,
        preparation_items=sorted(
            preparation.values(), key=lambda item: item.name.lower()
        ),
        vehicle_type=vehicle.vehicle_type.value if vehicle else None,
        vehicle_name=vehicle.name if vehicle else None,
        allocation_status=(
            tracking.allocation_status.value if tracking else None
        ),
        tracking_status=tracking.status.value if tracking else None,
        route_progress=tracking.route_progress if tracking else None,
        route_milestone=(
            tracking.route_milestone.value if tracking else None
        ),
    )


def _detail_after_action(db: Session, batch_id: int, user: User) -> BatchDetailRead:
    batch = get_batch_detail(db, user, batch_id)
    return _detail_response(db, batch)


@router.get("/overview", response_model=RestaurantOverviewRead)
def overview(
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> RestaurantOverviewRead:
    restaurant, status_counts, pending = restaurant_overview(db, user)
    return RestaurantOverviewRead(
        restaurant=RestaurantSummaryRead(
            id=restaurant.id,
            name=restaurant.name,
            cuisine_type=restaurant.cuisine_type,
            campus_id=restaurant.campus_id,
            base_delivery_fee=restaurant.base_delivery_fee,
            is_active=restaurant.is_active,
        ),
        status_counts=status_counts,
        pending_decisions=pending,
    )


@router.get("/batches", response_model=BatchQueuePage)
def list_batch_queue(
    status_filter: BatchStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> BatchQueuePage:
    batches, counts, total = list_batches(
        db, user, status=status_filter, page=page, page_size=page_size
    )
    return BatchQueuePage(
        items=[_queue_item(batch, counts) for batch in batches],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/batches/{batch_id}", response_model=BatchDetailRead)
def batch_detail(
    batch_id: int,
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = get_batch_detail(db, user, batch_id)
    return _detail_response(db, batch)


@router.post(
    "/batches/{batch_id}/accept",
    response_model=BatchDetailRead,
    status_code=status.HTTP_200_OK,
)
async def accept(
    batch_id: int,
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = accept_batch(db, user, batch_id)
    payload = batch_event_payload(batch)
    await publish_batch_event(batch, EventType.RESTAURANT_BATCH_ACCEPTED, payload)
    await publish_batch_event(batch, EventType.BATCH_UPDATED, payload)
    return _detail_after_action(db, batch.id, user)


@router.patch(
    "/batches/{batch_id}/preparation",
    response_model=BatchDetailRead,
    status_code=status.HTTP_200_OK,
)
async def update_preparation(
    batch_id: int,
    body: PreparationUpdateRequest,
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    if body.status != BatchStatus.PREPARING:
        raise DomainError(
            "Only the PREPARING status is supported by this endpoint", status_code=422
        )
    batch = mark_preparing(db, user, batch_id)
    payload = batch_event_payload(batch)
    await publish_batch_event(batch, EventType.RESTAURANT_PREPARATION_UPDATED, payload)
    await publish_batch_event(batch, EventType.BATCH_UPDATED, payload)
    return _detail_after_action(db, batch.id, user)


@router.post(
    "/batches/{batch_id}/ready",
    response_model=BatchDetailRead,
    status_code=status.HTTP_200_OK,
)
async def ready(
    batch_id: int,
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = mark_ready(db, user, batch_id)
    payload = batch_event_payload(batch)
    await publish_operations_event(batch, EventType.BATCH_READY, payload)
    await publish_batch_event(batch, EventType.BATCH_UPDATED, payload)
    tracking = allocate_ready_batch(db, batch.id)
    await publish_operations_event(
        batch,
        EventType.BATCH_UPDATED,
        {
            "batch_id": batch.id,
            "status": batch.status.value,
            "allocation_status": tracking.allocation_status.value,
            "tracking_status": tracking.status.value,
            "item_count": tracking.item_count,
            "order_count": tracking.order_count,
        },
    )
    return _detail_after_action(db, batch.id, user)


@router.post(
    "/batches/{batch_id}/orders/{order_id}/items/reject",
    response_model=BatchDetailRead,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"description": "Malformed submission"},
        403: {"description": "Restaurant access required"},
        404: {"description": "Batch or order not found"},
        409: {"description": "Rejection or refund conflict"},
        422: {"description": "Invalid rejection request or idempotency key"},
    },
)
async def reject_order_items(
    batch_id: int,
    order_id: int,
    body: RejectItemsRequest,
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    user: User = Depends(restaurant_user),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    action = reject_items(
        db,
        user,
        batch_id,
        order_id,
        item_ids=body.item_ids,
        reason=body.reason,
        idempotency_key=idempotency_key,
    )
    order = action.order
    payload: dict[str, object] = {
        "order_id": order.id,
        "batch_id": batch_id,
        "restaurant_id": order.restaurant_id,
        "campus_id": order.campus_id,
        "rejected_item_ids": list(body.item_ids),
        "order_status": order.status.value,
        "payment_status": order.payment_status.value,
        "refund_kind": action.refund_kind.value,
        "refund_status": action.attempt.status.value,
    }
    await publish_order_rejected_event(order, EventType.ORDER_ITEM_REJECTED, payload)
    return _detail_after_action(db, batch_id, user)
