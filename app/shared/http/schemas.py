"""Transport-only schemas reused by HTTP adapters."""

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    detail: str = Field(description="Human-readable API error message.")
