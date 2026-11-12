import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.database import engine
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger("fixflow")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("starting up")
    yield
    await engine.dispose()
    logger.info("shut down")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="FixFlow - multi-tenant field service management API",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    lifespan=lifespan,
)

register_exception_handlers(app)

# CORS only for explicitly configured origins (SEC-03).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Organization-ID", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
# Added last so it is the outermost middleware and sees every response, including preflights.
app.add_middleware(RequestContextMiddleware)

app.include_router(api_v1_router)


@app.get("/", include_in_schema=False)
async def root():
    return {
        "service": "FixFlow API",
        "documentation": "/api/v1/docs",
        "health": "/api/v1/health/ready",
    }
