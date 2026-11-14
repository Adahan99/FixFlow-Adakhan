from fastapi import APIRouter

from app.api.v1 import (
    assignments,
    auth,
    catalog,
    en_route,
    estimates,
    files,
    health,
    inventory,
    maintenance,
    notes,
    notifications,
    organizations,
    reports,
    requests,
    stream,
    technicians,
    timeline,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(requests.router)
api_v1_router.include_router(en_route.router)
api_v1_router.include_router(files.router)
api_v1_router.include_router(technicians.router)
api_v1_router.include_router(assignments.router)
api_v1_router.include_router(estimates.router)
api_v1_router.include_router(inventory.router)
api_v1_router.include_router(maintenance.router)
api_v1_router.include_router(notes.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(timeline.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(stream.router)
