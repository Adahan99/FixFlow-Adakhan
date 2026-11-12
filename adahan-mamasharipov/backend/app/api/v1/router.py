from fastapi import APIRouter

from app.api.v1.assignments import router as assignments_router
from app.api.v1.assets import router as assets_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.categories import router as categories_router
from app.api.v1.estimates import router as estimates_router
from app.api.v1.events import router as events_router
from app.api.v1.files import router as files_router
from app.api.v1.health import router as health_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.maintenance import router as maintenance_router
from app.api.v1.notes import router as notes_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.properties import router as properties_router
from app.api.v1.reports import router as reports_router
from app.api.v1.requests import router as requests_router

api_v1_router = APIRouter(prefix="/api/v1")

api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(properties_router)
api_v1_router.include_router(assets_router)
api_v1_router.include_router(categories_router)
api_v1_router.include_router(requests_router)
api_v1_router.include_router(assignments_router)
api_v1_router.include_router(estimates_router)
api_v1_router.include_router(inventory_router)
api_v1_router.include_router(maintenance_router)
api_v1_router.include_router(notes_router)
api_v1_router.include_router(files_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(events_router)

