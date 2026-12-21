"""Traduction des erreurs métier en réponses HTTP JSON homogènes.

Toutes les erreurs ont la même forme : ``{"code", "detail", "service"}``.
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from detector_api.domain.errors import (
    CheckPendingError,
    DetectorAPIError,
    FileTooLargeError,
    InvalidFileError,
    ModelNotReadyError,
    PaidCheckRefusedError,
    ServiceUnavailableError,
    UnsupportedFileTypeError,
    UpstreamCallError,
    UpstreamTimeoutError,
    UpstreamToolError,
)

MODEL_DOWNLOAD_RETRY_AFTER_SECONDS = 30
CHECK_PENDING_RETRY_AFTER_SECONDS = 15

# Du plus précis au plus général : la première classe correspondante l'emporte.
_STATUS_BY_ERROR: tuple[tuple[type[DetectorAPIError], int], ...] = (
    (CheckPendingError, 202),
    (PaidCheckRefusedError, 402),
    (UnsupportedFileTypeError, 415),
    (FileTooLargeError, 413),
    (InvalidFileError, 422),
    (ModelNotReadyError, 503),
    (ServiceUnavailableError, 503),
    (UpstreamToolError, 422),
    (UpstreamTimeoutError, 504),
    (UpstreamCallError, 502),
)


def status_for(error: DetectorAPIError) -> int:
    for error_type, status in _STATUS_BY_ERROR:
        if isinstance(error, error_type):
            return status
    return 500


async def _handle_detector_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DetectorAPIError)
    headers = {}
    if isinstance(exc, ModelNotReadyError) and not exc.failed:
        headers["Retry-After"] = str(MODEL_DOWNLOAD_RETRY_AFTER_SECONDS)
    elif isinstance(exc, CheckPendingError):
        headers["Retry-After"] = str(CHECK_PENDING_RETRY_AFTER_SECONDS)
        if exc.check_id:
            headers["Location"] = f"/api/v1/plagiarism/checks/{exc.check_id}"
    return JSONResponse(status_code=status_for(exc), content=exc.to_dict(), headers=headers)


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return JSONResponse(
        status_code=422,
        content={
            "code": "validation_error",
            "detail": jsonable_encoder(exc.errors()),
            "service": None,
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DetectorAPIError, _handle_detector_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
