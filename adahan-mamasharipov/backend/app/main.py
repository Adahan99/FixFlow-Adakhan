import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_v1_router
from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] [request_id=%(request_id)s] %(message)s",
)
logger = logging.getLogger("fixflow")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up FixFlow backend engine...", extra={"request_id": "system"})
    yield
    logger.info("Shutting down FixFlow backend engine...", extra={"request_id": "system"})


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="FixFlow - Multi-tenant Field Service Management Platform API",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    lifespan=lifespan,
)

# CORS configuration (SEC-03)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Include API v1 router
app.include_router(api_v1_router)


@app.get("/")
async def root():
    return {
        "service": "FixFlow API",
        "version": "1.0.0",
        "documentation": "/api/v1/docs",
        "health": "/api/v1/health/ready",
    }

