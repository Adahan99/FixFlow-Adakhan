import asyncio
import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine

router = APIRouter(prefix="/health", tags=["Health"])
logger = logging.getLogger("fixflow.health")


@router.get("/live")
async def liveness_probe():
    """Liveness: the process is up and serving requests. Never touches dependencies."""
    return {"status": "alive"}


@router.get("/ready")
async def readiness_probe():
    """Readiness: performs a real `SELECT 1` against PostgreSQL (API-08, SEC-06)."""

    async def _ping() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_ping(), timeout=settings.READINESS_TIMEOUT_SECONDS)
    except Exception as exc:
        logger.warning("readiness check failed", extra={"error_type": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database is not available"
        ) from exc
    return {"status": "ready", "database": "connected"}
