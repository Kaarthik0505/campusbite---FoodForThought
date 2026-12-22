from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.db.session import get_db
from app.models.enums import Role
from app.models.student_reward import StudentRewardLedger
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.reward import StudentRewardsRead

router = APIRouter()

AUTH_ERROR_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token"},
    403: {"model": ErrorResponse, "description": "Student role is required"},
}


@router.get(
    "/me",
    response_model=StudentRewardsRead,
    responses=AUTH_ERROR_RESPONSES,
)
def get_my_rewards(
    current_user: User = Depends(require_role(Role.STUDENT)),
    db: Session = Depends(get_db),
) -> StudentRewardsRead:
    balance = db.scalar(
        select(func.coalesce(func.sum(StudentRewardLedger.coins), 0)).where(
            StudentRewardLedger.user_id == current_user.id
        )
    )
    entries = db.scalars(
        select(StudentRewardLedger)
        .where(StudentRewardLedger.user_id == current_user.id)
        .order_by(StudentRewardLedger.created_at.desc(), StudentRewardLedger.id.desc())
    ).all()
    return StudentRewardsRead(balance_coins=balance or 0, entries=entries)
