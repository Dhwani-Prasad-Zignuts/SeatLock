from fastapi import APIRouter, Depends

from app.models.user import User
from app.dependencies import (
    require_global_permission,
    require_permission,
)
from app.shared.validators import DbId

router = APIRouter(tags=["Events"])


@router.post("/organizations/{organization_id}/events")
async def create_event(
    organization_id: DbId,
    current_user: User = Depends(
        require_permission("events.create")
    ),
):
    return {
        "message": "Permission verified. Event creation allowed.",
        "organization_id": organization_id,
        "created_by": current_user.id,
    }

@router.get("/admin/users")
async def get_all_users(
    current_user: User = Depends(
        require_global_permission("users.view")
    ),
):
    return {"message": "Global permission verified"}
