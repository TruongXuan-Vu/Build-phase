"""Định dạng lỗi chung theo docs/api-contract.md.

Mọi lỗi trả về dạng: {"error": {"code": ..., "message": ..., "fields": [...]}}.
Code chạy nghiệp vụ chỉ cần `raise ApiError(...)` (hoặc lớp con), handler lo phần còn lại.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ApiError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str = "", *, fields: list[str] | None = None):
        super().__init__(message)
        self.message = message or self.code
        self.fields = fields or []

    def to_body(self) -> dict:
        err: dict = {"code": self.code, "message": self.message}
        if self.fields:
            err["fields"] = self.fields
        return {"error": err}


class ValidationFailed(ApiError):
    status_code = 400
    code = "validation_failed"


class Unauthenticated(ApiError):
    status_code = 401
    code = "unauthenticated"


class Forbidden(ApiError):
    status_code = 403
    code = "forbidden"


class NotFound(ApiError):
    status_code = 404
    code = "not_found"


class VersionConflict(ApiError):
    status_code = 409
    code = "version_conflict"


class InvalidTransition(ApiError):
    status_code = 409
    code = "invalid_transition"


class CitationUnverified(ApiError):
    status_code = 422
    code = "citation_unverified"


class LlmUnavailable(ApiError):
    status_code = 503
    code = "llm_unavailable"


_HTTP_CODES = {
    400: "validation_failed",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "version_conflict",
}


def _response(status: int, body: dict) -> JSONResponse:
    return JSONResponse(status_code=status, content=body)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return _response(exc.status_code, exc.to_body())

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = sorted({str(e["loc"][-1]) for e in exc.errors() if e.get("loc")})
        msg = "Thiếu hoặc sai trường: " + ", ".join(fields) if fields else "Dữ liệu không hợp lệ"
        return _response(400, ValidationFailed(msg, fields=fields).to_body())

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        if exc.status_code >= 500:
            # Route cũ có thể ném HTTPException(500, detail=str(exc)); không trả chi tiết nội bộ ra client.
            logger.error("HTTP %s: %s", exc.status_code, exc.detail)
            return _response(exc.status_code, {"error": {"code": "internal_error", "message": "Lỗi hệ thống"}})
        code = _HTTP_CODES.get(exc.status_code, "error")
        return _response(exc.status_code, {"error": {"code": code, "message": str(exc.detail)}})

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        # Không rò chi tiết nội bộ ra client; chi tiết nằm trong log.
        logger.exception("Unhandled error: %s", exc)
        return _response(500, {"error": {"code": "internal_error", "message": "Lỗi hệ thống"}})
