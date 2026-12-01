"""Translate explicit application failures to the existing HTTP detail envelope."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.shared.domain.errors import (
    ApplicationError, ConflictError, InvalidOperationError, NotFoundError, StorageError,
)


async def application_error_response(_request: Request, error: Exception) -> JSONResponse:
    statuses = ((NotFoundError, 404), (ConflictError, 409),
                (InvalidOperationError, 422), (StorageError, 500))
    for error_type, status in statuses:
        if isinstance(error, error_type):
            return JSONResponse(status_code=status, content={"detail": str(error)})
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def register_error_handlers(app: FastAPI) -> None:
    # Do not intercept FastAPI's request validation or legacy HTTPException errors.
    app.add_exception_handler(ApplicationError, application_error_response)
