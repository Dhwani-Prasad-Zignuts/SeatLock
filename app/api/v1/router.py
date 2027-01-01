# central place to register all module routers.
from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.events import router as events_router
from app.modules.roles.assignment_router import (
    admin_router as global_roles_router,
    member_router as member_roles_router,
)
from app.modules.roles.router import (
    catalog_router,
    router as roles_router,
)

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(catalog_router)
api_router.include_router(roles_router)
api_router.include_router(member_roles_router)
api_router.include_router(global_roles_router)
api_router.include_router(events_router)
