from fastapi import APIRouter

from app.api.v1 import auth, catalog, files, health, organizations, requests

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(requests.router)
api_v1_router.include_router(files.router)
