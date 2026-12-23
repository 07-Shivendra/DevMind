from fastapi import APIRouter

from app.api.v1.routers import (
    admin,
    api_keys,
    auth,
    chat,
    dashboard,
    documents,
    health,
    impact,
    incidents,
    repositories,
    telemetry,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(api_keys.router)
api_router.include_router(repositories.router)
api_router.include_router(documents.router)
api_router.include_router(incidents.router)
api_router.include_router(telemetry.router)
api_router.include_router(impact.router)
api_router.include_router(chat.router)
api_router.include_router(dashboard.router)
api_router.include_router(webhooks.router)
api_router.include_router(admin.router)
