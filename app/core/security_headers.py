"""
安全响应头中间件。

实现为纯 ASGI 中间件（与 RequestContextMiddleware 一致），
避免 BaseHTTPMiddleware 对 SSE 流式响应产生缓冲。

说明：CSP / HSTS 等面向 HTML 页面的策略更适合由前端 Nginx 下发；
API 层只补充对所有响应都安全、无副作用的基线头。
"""

from starlette.datastructures import MutableHeaders

from app.config.settings import settings


_BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}

_PRODUCTION_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


class SecurityHeadersMiddleware:
    """为所有 HTTP 响应补充安全头（写入而非覆盖已有值）。"""

    def __init__(self, app) -> None:
        self.app = app

        headers = dict(_BASE_HEADERS)

        if settings.is_production:
            headers.update(_PRODUCTION_HEADERS)

        self.headers = headers

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message.get("type") == "http.response.start":
                headers = MutableHeaders(scope=message)

                for name, value in self.headers.items():
                    headers.setdefault(name.lower(), value)

            await send(message)

        await self.app(scope, receive, send_wrapper)
