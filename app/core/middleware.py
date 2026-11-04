"""
HTTP 中间件（§8.1）。

职责：
1. 为每个请求生成/透传 Trace ID（X-Request-ID）。
2. 把 Trace ID 写入 contextvar，使所有日志可关联。
3. 记录请求耗时与状态码，便于定位慢接口。

实现为纯 ASGI 中间件而非 BaseHTTPMiddleware，
避免对 SSE 流式响应产生额外缓冲。
"""

import logging
import time
import uuid

from starlette.datastructures import MutableHeaders

from app.core.request_context import (
    reset_request_id,
    set_request_id,
)


logger = logging.getLogger(__name__)

# 不记录访问日志的路径（探针请求过于频繁）
_QUIET_PATHS = {"/health", "/health/live", "/health/ready", "/api/v1/health"}

# 请求头名称
REQUEST_ID_HEADER = "X-Request-ID"


class RequestContextMiddleware:
    """注入 Trace ID 并记录访问日志。"""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._resolve_request_id(scope)

        # 供 Request.state 读取
        scope.setdefault("state", {})["request_id"] = request_id

        token = set_request_id(request_id)

        started = time.perf_counter()
        status_code = {"value": 500}

        async def send_wrapper(message):
            if message.get("type") == "http.response.start":
                status_code["value"] = message.get("status", 500)

                headers = MutableHeaders(scope=message)
                # 使用赋值而非 append，避免异常处理器已写入时重复
                headers[REQUEST_ID_HEADER] = request_id

            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = round(
                (time.perf_counter() - started) * 1000, 2
            )

            path = scope.get("path", "")

            if path not in _QUIET_PATHS:
                logger.info(
                    "request %s %s -> %s (%s ms)",
                    scope.get("method", "-"),
                    path,
                    status_code["value"],
                    duration_ms,
                )

            reset_request_id(token)

    @staticmethod
    def _resolve_request_id(scope) -> str:
        for name, value in scope.get("headers") or []:
            if name.lower() == b"x-request-id":
                candidate = value.decode("latin-1").strip()

                # 限制长度，避免日志被超长头部污染
                if candidate and len(candidate) <= 128:
                    return candidate

        return uuid.uuid4().hex
