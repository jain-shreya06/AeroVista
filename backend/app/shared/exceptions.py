from __future__ import annotations

import logging
import re
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.common import ErrorDetail, ErrorResponse, FieldErrorDetail
from app.shared.errors import (
    DatasetMetadataUnavailableError,
    IndiaFareDatasetUnavailableError,
)

logger = logging.getLogger(__name__)

_VALIDATION_MESSAGES = {
    "bool_type": "Input must be a boolean.",
    "bool_parsing": "Input must be a boolean.",
    "date_from_datetime_parsing": "Input must be a valid date.",
    "date_parsing": "Input must be a valid date.",
    "date_type": "Input must be a valid date.",
    "extra_forbidden": "Unexpected fields are not allowed.",
    "finite_number": "Input must be a finite number.",
    "float_parsing": "Input must be a number.",
    "float_type": "Input must be a number.",
    "greater_than": "Input is below the allowed minimum.",
    "greater_than_equal": "Input is below the allowed minimum.",
    "int_from_float": "Input must be an integer.",
    "int_parsing": "Input must be an integer.",
    "int_type": "Input must be an integer.",
    "json_invalid": "Request body contains invalid JSON.",
    "less_than": "Input is above the allowed maximum.",
    "less_than_equal": "Input is above the allowed maximum.",
    "list_type": "Input must be a list.",
    "literal_error": "Input must be one of the allowed values.",
    "mapping_type": "Input must be a valid mapping.",
    "missing": "Field is required.",
    "model_type": "Input must be an object.",
    "none_required": "Input must be null.",
    "string_pattern_mismatch": "Input does not match the required format.",
    "string_too_long": "Input exceeds the allowed length.",
    "string_too_short": "Input is shorter than the allowed length.",
    "string_type": "Input must be a string.",
    "tuple_type": "Input must be a valid tuple.",
    "value_error": "The supplied values do not satisfy a validation rule.",
}

_HTTP_ERROR_RESPONSES = {
    400: ("BAD_REQUEST", "The request is invalid."),
    401: ("UNAUTHORIZED", "Authentication is required to access this resource."),
    403: ("FORBIDDEN", "You are not permitted to access this resource."),
    404: ("NOT_FOUND", "The requested resource was not found."),
    405: ("METHOD_NOT_ALLOWED", "The HTTP method is not allowed for this resource."),
    409: ("CONFLICT", "The request conflicts with the current resource state."),
    415: ("UNSUPPORTED_MEDIA_TYPE", "The request media type is not supported."),
    422: ("UNPROCESSABLE_ENTITY", "The request could not be processed."),
    429: ("TOO_MANY_REQUESTS", "Too many requests were received."),
    503: ("SERVICE_UNAVAILABLE", "The service is temporarily unavailable."),
}

_SAFE_EXCEPTION_HEADERS = {"allow", "retry-after", "www-authenticate"}


def _validation_field_error(error: Mapping[str, object]) -> FieldErrorDetail:
    raw_location = error.get("loc")
    location = (
        [
            part
            for part in raw_location
            if isinstance(part, (str, int)) and not isinstance(part, bool)
        ]
        if isinstance(raw_location, (list, tuple))
        else []
    )
    raw_type = error.get("type")
    error_type = raw_type if isinstance(raw_type, str) else "invalid_value"
    code = re.sub(r"[^A-Za-z0-9_.-]", "_", error_type).upper()[:80]
    return FieldErrorDetail(
        location=location,
        code=f"INVALID_{code or 'VALUE'}",
        message=_VALIDATION_MESSAGES.get(error_type, "Input is invalid."),
    )


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[FieldErrorDetail] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    response_model = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details),
    )
    content = response_model.model_dump(mode="json", exclude_none=True)
    content["data"] = None
    return JSONResponse(
        status_code=status_code,
        content=content,
        headers=headers,
    )


async def handle_request_validation_error(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = [_validation_field_error(error) for error in exc.errors()]
    return _error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        details=details,
    )


async def handle_http_exception(
    _request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    if exc.status_code in _HTTP_ERROR_RESPONSES:
        code, message = _HTTP_ERROR_RESPONSES[exc.status_code]
    elif exc.status_code >= 500:
        code = "INTERNAL_SERVER_ERROR"
        message = "An unexpected internal server error occurred."
    else:
        code = "HTTP_ERROR"
        message = "The request could not be completed."

    headers = {
        key: value
        for key, value in (exc.headers or {}).items()
        if key.lower() in _SAFE_EXCEPTION_HEADERS
    }
    return _error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
        headers=headers or None,
    )


async def handle_unexpected_exception(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.error(
        "Unhandled exception while processing request.",
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return _error_response(
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal server error occurred.",
    )


async def handle_dataset_metadata_unavailable(
    _request: Request,
    _exc: DatasetMetadataUnavailableError,
) -> JSONResponse:
    return _error_response(
        status_code=503,
        code="DATASET_METADATA_UNAVAILABLE",
        message="Dataset metadata is temporarily unavailable.",
    )


async def handle_india_fare_dataset_unavailable(
    _request: Request,
    _exc: IndiaFareDatasetUnavailableError,
) -> JSONResponse:
    return _error_response(
        status_code=503,
        code="DATASET_UNAVAILABLE",
        message="The flight discovery dataset is temporarily unavailable.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register shared API error handlers on the application."""

    app.add_exception_handler(RequestValidationError, handle_request_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(
        DatasetMetadataUnavailableError,
        handle_dataset_metadata_unavailable,
    )
    app.add_exception_handler(
        IndiaFareDatasetUnavailableError,
        handle_india_fare_dataset_unavailable,
    )
    app.add_exception_handler(Exception, handle_unexpected_exception)
