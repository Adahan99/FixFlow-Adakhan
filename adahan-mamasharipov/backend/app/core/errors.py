"""Unified API error format (API-01).

Every error response has the shape:

    {"error": {"code": "...", "message": "...", "details": ...}, "request_id": "..."}
"""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import FixFlowAPIException
from app.core.logging import request_id_ctx

logger = logging.getLogger("fixflow.errors")

_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
}

# PostgreSQL SQLSTATE -> (http status, code, message)
_PG_ERRORS = {
    "23P01": (
        409,
        "SCHEDULE_CONFLICT",
        "The requested time slot conflicts with an existing assignment",
    ),
    "23505": (409, "DUPLICATE_RESOURCE", "A resource with the same unique value already exists"),
    "23503": (
        422,
        "INVALID_REFERENCE",
        "A referenced resource does not exist or is not accessible",
    ),
    "23514": (409, "CONSTRAINT_VIOLATION", "The operation violates a data integrity rule"),
    "23502": (422, "MISSING_VALUE", "A required value is missing"),
}
_CONSTRAINT_OVERRIDES = {
    "chk_inventory_non_negative_qty": (
        409,
        "INSUFFICIENT_STOCK",
        "Insufficient stock for this operation",
    ),
}


def get_request_id(request: Request | None = None) -> str:
    if request is not None:
        rid = getattr(request.state, "request_id", None)
        if rid:
            return rid
    return request_id_ctx.get()


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = get_request_id(request)
    response_headers = dict(headers or {})
    response_headers["X-Request-ID"] = request_id
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": jsonable_encoder(details) if details is not None else {},
            },
            "request_id": request_id,
        },
        headers=response_headers,
    )


def _sqlstate(exc: DBAPIError) -> tuple[str | None, str | None]:
    """Extract (SQLSTATE, constraint name) from the driver exception chain."""
    orig: BaseException | None = exc.orig
    seen: set[int] = set()
    while orig is not None and id(orig) not in seen:
        seen.add(id(orig))
        state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        if state:
            return state, getattr(orig, "constraint_name", None)
        orig = orig.__cause__
    return None, None


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(FixFlowAPIException)
    async def _fixflow(request: Request, exc: FixFlowAPIException):
        return error_response(
            request, exc.status_code, exc.code, exc.message, exc.details, headers=exc.headers
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = _STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
        return error_response(request, exc.status_code, code, str(exc.detail), headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"], "type": e["type"]}
            for e in exc.errors()
        ]
        return error_response(request, 422, "VALIDATION_ERROR", "Input validation failed", details)

    @app.exception_handler(DBAPIError)
    async def _db(request: Request, exc: DBAPIError):
        state, constraint = _sqlstate(exc)
        if constraint in _CONSTRAINT_OVERRIDES:
            status, code, message = _CONSTRAINT_OVERRIDES[constraint]
            return error_response(request, status, code, message)
        if state in _PG_ERRORS and (isinstance(exc, IntegrityError) or state == "23P01"):
            status, code, message = _PG_ERRORS[state]
            return error_response(request, status, code, message)
        logger.error("database error", exc_info=exc, extra={"sqlstate": state})
        return error_response(request, 500, "DATABASE_ERROR", "A database error occurred")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        logger.error("unhandled exception", exc_info=exc)
        return error_response(request, 500, "INTERNAL_ERROR", "An unexpected error occurred")
