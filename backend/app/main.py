import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services.slot_event_outbox import run_slot_scheduler

configure_logging()

settings = get_settings()


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    scheduler_task: asyncio.Task[None] | None = None
    if not getattr(application.state, "disable_slot_scheduler", False):
        scheduler_task = asyncio.create_task(
            run_slot_scheduler(
                SessionLocal,
                interval_seconds=settings.slot_scheduler_interval_seconds,
            ),
            name="campusbite-slot-event-scheduler",
        )
        application.state.slot_scheduler_task = scheduler_task
    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass
        application.state.slot_scheduler_task = None


fastapi_app = FastAPI(title="CampusBite API", version="0.1.0", lifespan=lifespan)
fastapi_app.include_router(api_router, prefix="/api/v1")


@fastapi_app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app = CORSMiddleware(
    app=fastapi_app,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type", "Idempotency-Key"],
)
app.state = fastapi_app.state
app.dependency_overrides = fastapi_app.dependency_overrides
app.openapi = fastapi_app.openapi
