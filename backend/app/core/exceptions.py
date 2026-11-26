from typing import Any


class LexIntelError(Exception):
    """Base application exception mapped to standard error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class UnauthenticatedError(LexIntelError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__("UNAUTHENTICATED", message, 401)


class ForbiddenError(LexIntelError):
    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__("FORBIDDEN", message, 403)


class NotFoundError(LexIntelError):
    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__("NOT_FOUND", message, 404)


class ConflictError(LexIntelError):
    def __init__(self, message: str = "Resource conflict") -> None:
        super().__init__("CONFLICT", message, 409)


class ValidationError(LexIntelError):
    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__("VALIDATION_ERROR", message, 422, details)
