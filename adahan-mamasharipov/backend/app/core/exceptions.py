from typing import Any

from fastapi import HTTPException, status


class FixFlowAPIException(HTTPException):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(status_code=status_code, detail=message)


class EntityNotFoundError(FixFlowAPIException):
    def __init__(self, entity_name: str, entity_id: str | None = None):
        msg = f"{entity_name} not found"
        if entity_id:
            msg = f"{entity_name} '{entity_id}' not found"
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="ENTITY_NOT_FOUND",
            message=msg,
        )


class ForbiddenTenantAccessError(FixFlowAPIException):
    def __init__(self, message: str = "Access forbidden for this organization"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN_TENANT_ACCESS",
            message=message,
        )


class ConflictError(FixFlowAPIException):
    def __init__(
        self, message: str, code: str = "STATE_CONFLICT", details: dict[str, Any] | None = None
    ):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code=code,
            message=message,
            details=details,
        )


class BusinessLogicError(FixFlowAPIException):
    def __init__(
        self, message: str, code: str = "INVALID_OPERATION", details: dict[str, Any] | None = None
    ):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code=code,
            message=message,
            details=details,
        )


class InvalidTransitionError(ConflictError):
    def __init__(self, from_state: str, to_state: str):
        super().__init__(
            message=f"Invalid lifecycle transition from {from_state} to {to_state}",
            code="INVALID_TRANSITION",
            details={"from_state": from_state, "to_state": to_state},
        )
