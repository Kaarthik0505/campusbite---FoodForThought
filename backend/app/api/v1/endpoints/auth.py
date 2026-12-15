from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models.user import User, normalize_email
from app.schemas.auth import LoginRequest, TokenResponse, UserRead
from app.schemas.auth import WebSocketTicketResponse
from app.websocket.tickets import TICKET_TTL_SECONDS, ticket_store

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(
        select(User).where(User.email == normalize_email(request.email))
    )
    if user is None or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(str(user.id)))


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.post("/ws-ticket", response_model=WebSocketTicketResponse)
def create_websocket_ticket(
    current_user: User = Depends(get_current_user),
) -> WebSocketTicketResponse:
    return WebSocketTicketResponse(
        ticket=ticket_store.issue(current_user.id),
        expires_in=TICKET_TTL_SECONDS,
    )
