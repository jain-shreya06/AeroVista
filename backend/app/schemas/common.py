from __future__ import annotations

from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StrictInt

DataT = TypeVar("DataT")
PageNumber = Annotated[StrictInt, Field(ge=1)]
PageSize = Annotated[StrictInt, Field(ge=1, le=200)]
NonNegativeCount = Annotated[StrictInt, Field(ge=0)]


class SchemaModel(BaseModel):
    """Base for API schemas that reject fields outside the declared contract."""

    model_config = ConfigDict(extra="forbid")


class PaginationRequest(SchemaModel):
    """Shared pagination inputs for collection requests."""

    page: PageNumber = Field(default=1, description="One-based result page.")
    page_size: PageSize = Field(
        default=50,
        description="Number of records per page (maximum 200).",
    )


class PaginationMeta(SchemaModel):
    """Pagination information returned with a paginated collection."""

    page: PageNumber = Field(description="One-based page returned.")
    page_size: PageSize = Field(description="Records per page.")
    total_records: NonNegativeCount = Field(description="Total matching records.")
    total_pages: NonNegativeCount = Field(description="Total pages for the result set.")


class ResponseMeta(SchemaModel):
    """Optional metadata shared by successful and error responses."""

    pagination: PaginationMeta | None = Field(
        default=None,
        description="Present when the response contains paginated results.",
    )


class FieldErrorDetail(SchemaModel):
    """Structured validation detail for a particular request field."""

    location: list[str | int] = Field(description="Location of the invalid value.")
    code: str = Field(min_length=1, description="Stable field-level error code.")
    message: str = Field(min_length=1, description="Human-readable explanation.")


class ErrorDetail(SchemaModel):
    """Stable error information with optional field-level details."""

    code: str = Field(min_length=1, description="Stable machine-readable error code.")
    message: str = Field(min_length=1, description="Human-readable error message.")
    details: list[FieldErrorDetail] | None = Field(
        default=None,
        description="Optional structured details for invalid request fields.",
    )


class SuccessResponse(SchemaModel, Generic[DataT]):
    """Successful response envelope compatible with `{success, data, meta}`."""

    success: Literal[True] = True
    data: DataT
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class ErrorResponse(SchemaModel):
    """Standardized error response envelope."""

    success: Literal[False] = False
    data: Literal[None] = None
    error: ErrorDetail
    meta: ResponseMeta = Field(default_factory=ResponseMeta)