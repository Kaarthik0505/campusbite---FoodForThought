from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    health,
    operations,
    orders,
    restaurant,
    restaurants,
    rewards,
    slots,
    ws,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(restaurants.router, prefix="/restaurants", tags=["restaurants"])
api_router.include_router(slots.router, prefix="/slots", tags=["slots"])
api_router.include_router(rewards.router, prefix="/rewards", tags=["student rewards"])
api_router.include_router(orders.router, prefix="/orders", tags=["orders"])
api_router.include_router(operations.router, prefix="/operations", tags=["operations"])
api_router.include_router(restaurant.router, prefix="/restaurant", tags=["restaurant"])
api_router.include_router(ws.router, tags=["websocket"])
