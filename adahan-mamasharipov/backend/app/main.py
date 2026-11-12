import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.exceptions import FixFlowAPIException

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
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Standardized error handlers conforming to fastapi-backend-conventions skill
@app.exception_handler(FixFlowAPIException)
async def fixflow_api_exception_handler(request: Request, exc: FixFlowAPIException):
    req_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "request_id": req_id,
            }
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    req_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "HTTP_ERROR",
                "message": str(exc.detail),
                "details": {},
                "request_id": req_id,
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    req_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Input validation failed",
                "details": exc.errors(),
                "request_id": req_id,
            }
        },
    )


@app.exception_handler(DBAPIError)
async def dbapi_exception_handler(request: Request, exc: DBAPIError):
    req_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    err_str = str(exc)
    # Catch SQLSTATE 23P01 (Exclusion violation for scheduling overlap - postgres-concurrency skill)
    if "23P01" in err_str or "assignment_no_overlap" in err_str:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "error": {
                    "code": "SCHEDULE_CONFLICT",
                    "message": "Technician already has an active overlapping assignment in this visit window",
                    "details": {},
                    "request_id": req_id,
                }
            },
        )
    # Catch quantity >= 0 check violation
    if "chk_inventory_non_negative_qty" in err_str:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "error": {
                    "code": "INSUFFICIENT_STOCK",
                    "message": "Insufficient inventory stock to complete material deduction",
                    "details": {},
                    "request_id": req_id,
                }
            },
        )
    logger.error(f"Unhandled Database Exception: {err_str}", extra={"request_id": req_id})
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "DATABASE_ERROR",
                "message": "A database operation error occurred",
                "details": {},
                "request_id": req_id,
            }
        },
    )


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
