"""
统一异常处理（§8.1）。

所有错误响应保持同一结构：

    {
      "success": false,
      "error": {"code": "...", "message": "...", "details": [...]},
      "request_id": "...",
      "detail": "..."            # 兼容既有前端与 HTTP 约定
    }

`detail` 与 `error.message` 内容一致，避免旧客户端读不到错误信息。
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppException
from app.core.request_context import get_request_id as get_context_request_id


logger = logging.getLogger(__name__)


def get_request_id(request: Request) -> str:
    """优先取中间件写入的 Trace ID，其次取上下文，最后兜底。"""

    request_id = getattr(request.state, "request_id", None)

    if request_id:
        return request_id

    context_id = get_context_request_id()

    if context_id and context_id != "-":
        return context_id

    return "unknown"


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: list | None = None,
    headers: dict | None = None,
) -> JSONResponse:
    error: dict = {
        "code": code,
        "message": message,
    }

    if details:
        error["details"] = details

    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "error": error,
            "request_id": request_id,
            # 兼容读取 detail 的既有前端
            "detail": message,
        },
        headers={
            **(headers or {}),
            "X-Request-ID": request_id,
        },
    )


async def app_exception_handler(
    request: Request,
    exc: AppException,
):
    request_id = get_request_id(request)

    logger.warning(
        "业务异常 | code=%s | message=%s | path=%s",
        exc.code,
        exc.message,
        request.url.path,
    )

    return _error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        request_id=request_id,
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
):
    request_id = get_request_id(request)

    return _error_response(
        status_code=exc.status_code,
        code=f"HTTP_{exc.status_code}",
        message=str(exc.detail),
        request_id=request_id,
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    request_id = get_request_id(request)

    errors = [
        {
            "field": ".".join(
                str(part) for part in error.get("loc", [])
            ),
            "message": error.get("msg", "参数验证失败"),
            "type": error.get("type"),
        }
        for error in exc.errors()
    ]

    return _error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="请求参数验证失败",
        request_id=request_id,
        details=errors,
    )


async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
):
    request_id = get_request_id(request)

    logger.exception(
        "未处理异常 | path=%s | method=%s",
        request.url.path,
        request.method,
    )

    return _error_response(
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="服务器内部错误，请稍后重试",
        request_id=request_id,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理器。"""

    app.add_exception_handler(
        AppException,
        app_exception_handler,
    )

    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )

    app.add_exception_handler(
        Exception,
        unhandled_exception_handler,
    )
