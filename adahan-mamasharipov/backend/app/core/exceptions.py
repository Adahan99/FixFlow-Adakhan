from fastapi import HTTPException, status


class EntityNotFoundError(HTTPException):
    def __init__(self, entity_name: str, entity_id: str | None = None):
        detail = f"{entity_name} not found"
        if entity_id:
            detail = f"{entity_name} with id '{entity_id}' not found"
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class ForbiddenTenantAccessError(HTTPException):
    def __init__(self, message: str = "Access to resources of this organization is forbidden"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=message)


class ConflictError(HTTPException):
    def __init__(self, message: str = "A conflict occurred with existing state"):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=message)


class BusinessLogicError(HTTPException):
    def __init__(self, message: str):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=message)

