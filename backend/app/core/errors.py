import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.trace import TRACE_HEADER
from app.schemas.result import Result

logger = logging.getLogger(__name__)


class BizError(Exception):
    """可对外展示的业务异常。"""

    def __init__(self, code: str, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = http_status


class DomainError(BizError):
    """可安全映射为 API 响应的业务异常。"""

    status_code = 400
    code = "DOMAIN_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(self.code, message, self.status_code)


class ForbiddenError(DomainError):
    status_code = 403
    code = "FORBIDDEN"


class UnauthorizedError(DomainError):
    status_code = 401
    code = "UNAUTHORIZED"


class InvalidCredentialsError(UnauthorizedError):
    code = "INVALID_CREDENTIALS"

    def __init__(self) -> None:
        super().__init__("账号或密码错误")


class InvalidRefreshTokenError(UnauthorizedError):
    code = "INVALID_REFRESH_TOKEN"

    def __init__(self) -> None:
        super().__init__("刷新令牌无效或已失效")


class AccountLockedError(DomainError):
    status_code = 423
    code = "ACCOUNT_LOCKED"

    def __init__(self) -> None:
        super().__init__("账号已临时锁定，请稍后重试")


class PayloadTooLargeError(DomainError):
    status_code = 413
    code = "PAYLOAD_TOO_LARGE"


class ConflictError(DomainError):
    status_code = 409
    code = "CONFLICT"


def _trace_id(request: Request) -> str:
    return getattr(request.state, "trace_id", uuid4().hex)


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    payload = Result[None](
        code=code,
        message=message,
        data=None,
        trace_id=_trace_id(request),
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers={TRACE_HEADER: payload.trace_id},
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(BizError)
    async def handle_business_error(request: Request, error: BizError) -> JSONResponse:
        if isinstance(error, DomainError) and request.url.path.startswith("/api/v1/"):
            return JSONResponse(
                status_code=error.status_code,
                content={"error": {"code": error.code, "message": error.message}},
                headers={TRACE_HEADER: _trace_id(request)},
            )
        return _error_response(
            request,
            status_code=error.status_code,
            code=error.code,
            message=error.message,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, _error: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            request,
            status_code=422,
            code="VALIDATION_422",
            message="请求参数校验失败",
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        return _error_response(
            request,
            status_code=error.status_code,
            code=f"HTTP_{error.status_code}",
            message="请求处理失败",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        trace_id = _trace_id(request)
        logger.exception("未处理异常 trace_id=%s", trace_id, exc_info=error)
        payload = Result[None](
            code="INTERNAL_500",
            message="系统内部错误",
            data=None,
            trace_id=trace_id,
        )
        return JSONResponse(
            status_code=500,
            content=payload.model_dump(mode="json"),
            headers={TRACE_HEADER: trace_id},
        )
