from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, operations, restaurants, slots, ws

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(restaurants.router, prefix="/restaurants", tags=["restaurants"])
api_router.include_router(slots.router, prefix="/slots", tags=["slots"])
api_router.include_router(operations.router, prefix="/operations", tags=["operations"])
api_router.include_router(ws.router, tags=["websocket"])
