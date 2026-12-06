from fastapi import APIRouter

from app.api.routes.actions import router as actions_router
from app.api.routes.admin import router as admin_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.documents import router as documents_router
from app.api.routes.employees import router as employees_router
from app.api.routes.health import router as health_router
from app.api.routes.leave_requests import router as leave_requests_router
from app.api.routes.me import router as me_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(employees_router, tags=["employees"])
api_router.include_router(me_router, tags=["me"])
api_router.include_router(documents_router, tags=["documents"])
api_router.include_router(admin_router, tags=["admin"])
api_router.include_router(leave_requests_router, tags=["leave-requests"])
api_router.include_router(chat_router, tags=["chat"])
api_router.include_router(actions_router, tags=["actions"])
