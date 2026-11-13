from typing import Any

from fastapi import HTTPException


class FixFlowAPIException(HTTPException):
    """Domain error rendered by the unified error handler (API-01)."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ):
        self.code = code
        self.message = message
        self.details = details if details is not None else {}
        super().__init__(status_code=status_code, detail=message, headers=headers)


class UnauthenticatedError(FixFlowAPIException):
    def __init__(self, message: str = "Authentication required", code: str = "UNAUTHENTICATED"):
        super().__init__(401, code, message, headers={"WWW-Authenticate": "Bearer"})


class ForbiddenError(FixFlowAPIException):
    def __init__(self, message: str = "Forbidden", code: str = "FORBIDDEN"):
        super().__init__(403, code, message)


class NotFoundError(FixFlowAPIException):
    """Also used for resources of other organizations so their existence is not revealed."""

    def __init__(self, entity: str = "Resource"):
        super().__init__(404, "NOT_FOUND", f"{entity} not found")


class ConflictError(FixFlowAPIException):
    def __init__(self, message: str, code: str = "CONFLICT", details: Any = None):
        super().__init__(409, code, message, details)


class BusinessRuleError(FixFlowAPIException):
    def __init__(self, message: str, code: str = "BUSINESS_RULE_VIOLATION", details: Any = None):
        super().__init__(400, code, message, details)


class RateLimitedError(FixFlowAPIException):
    def __init__(self, retry_after_seconds: int):
        super().__init__(
            429,
            "RATE_LIMITED",
            "Too many failed attempts. Try again later.",
            {"retry_after_seconds": retry_after_seconds},
            headers={"Retry-After": str(retry_after_seconds)},
        )
