from fastapi import APIRouter, Depends

from app.api.dependencies import require_role
from app.models.enums import Role
from app.models.user import User

router = APIRouter()


@router.get("/health")
def operations_health(
    _: User = Depends(require_role(Role.OPERATIONS)),
) -> dict[str, str]:
    return {"status": "ok"}
