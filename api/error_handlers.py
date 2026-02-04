"""Global error handlers for consistent API error responses.

Provides:
- Structured JSON error format for all error types
- Graceful degradation (no stack traces in production)
- Handlers for common HTTP errors, validation, rate limits
"""

import logging
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("jobflowtrack.api.errors")


def _error_response(
    status_code: int,
    error: str,
    detail: str,
    path: str = "",
) -> JSONResponse:
    """Build a consistent error response."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": error,
            "detail": detail,
            "status_code": status_code,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "path": path,
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    """Register all global exception handlers on the FastAPI app."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Handle HTTP exceptions (404, 403, 405, etc.)."""
        error_names = {
            400: "Bad Request",
            401: "Unauthorized",
            403: "Forbidden",
            404: "Not Found",
            405: "Method Not Allowed",
            409: "Conflict",
            422: "Unprocessable Entity",
            429: "Too Many Requests",
            500: "Internal Server Error",
            502: "Bad Gateway",
            503: "Service Unavailable",
        }

        error_name = error_names.get(exc.status_code, "Error")
        detail = str(exc.detail) if exc.detail else error_name

        if exc.status_code >= 500:
            logger.error(f"HTTP {exc.status_code} on {request.url.path}: {detail}")
        elif exc.status_code == 429:
            logger.warning(f"Rate limit hit on {request.url.path}")
        else:
            logger.info(f"HTTP {exc.status_code} on {request.url.path}: {detail}")

        return _error_response(
            status_code=exc.status_code,
            error=error_name,
            detail=detail,
            path=str(request.url.path),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Handle Pydantic validation errors with readable messages."""
        errors = []
        for err in exc.errors():
            loc = " → ".join(str(l) for l in err.get("loc", []))
            errors.append(f"{loc}: {err.get('msg', 'invalid')}")

        detail = "; ".join(errors)
        logger.info(f"Validation error on {request.url.path}: {detail}")

        return _error_response(
            status_code=422,
            error="Validation Error",
            detail=detail,
            path=str(request.url.path),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Catch-all for unhandled exceptions — log full traceback, return safe message."""
        logger.exception(f"Unhandled exception on {request.url.path}: {exc}")

        return _error_response(
            status_code=500,
            error="Internal Server Error",
            detail="An unexpected error occurred. Please try again later.",
            path=str(request.url.path),
        )
