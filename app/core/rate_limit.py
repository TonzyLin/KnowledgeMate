"""
轻量限流中间件（基于 Redis 固定窗口）。

设计取舍：
- 只对认证与上传这类会被暴力利用的端点限流，检索/问答/SSE 不受影响。
- 纯 ASGI 实现，只对命中的请求做一次 Redis 往返，其余请求零开销透传。
- Redis 不可用时 fail-open（记 warning），避免缓存故障放大成全站不可用。
- 客户端标识默认取 TCP 对端地址；只有在可信反向代理之后才读取
  X-Forwarded-For（由 TRUST_PROXY_HEADERS 控制），防止头伪造绕过限流。
"""

import json
import logging
import re

from app.config.settings import settings
from app.core.clients import get_async_redis
from app.core.request_context import get_request_id

logger = logging.getLogger(__name__)

_WINDOW_SECONDS = 60

# path -> (规则名, 每分钟上限, 配置字段)
_RULES = {
    "/api/v1/auth/login": ("login", "rate_limit_login_per_minute"),
    "/api/v1/auth/register": ("register", "rate_limit_register_per_minute"),
    "/api/v1/documents/upload": ("upload", "rate_limit_upload_per_minute"),
}

_DOCUMENT_UPDATE_RE = re.compile(r"^/api/v1/documents/[^/]+/update$")

# 原子计数并设置窗口过期时间，避免 INCR 后进程中断导致无 TTL 永久 key
_RATE_LIMIT_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = tonumber(ARGV[1])
end
return {current, ttl}
"""


class RateLimitMiddleware:
    """按 IP 对敏感端点做每分钟限流。"""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope.get("type") != "http"
            or not settings.rate_limit_enabled
            or scope.get("method") != "POST"
        ):
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "").rstrip("/")
        rule = _RULES.get(path)

        if not rule and _DOCUMENT_UPDATE_RE.match(path):
            rule = ("upload", "rate_limit_upload_per_minute")

        if not rule:
            await self.app(scope, receive, send)
            return

        name, config_field = rule
        limit = getattr(settings, config_field, 0)

        if limit <= 0:
            await self.app(scope, receive, send)
            return

        client_ip = self._client_ip(scope)
        key = f"km:ratelimit:{name}:{client_ip}"

        allowed, retry_after = await self._consume(key, limit)

        if not allowed:
            logger.warning(
                "rate limit exceeded | rule=%s ip=%s retry_after=%s",
                name,
                client_ip,
                retry_after,
            )
            await self._reject(send, retry_after, limit)
            return

        await self.app(scope, receive, send)

    @staticmethod
    def _client_ip(scope) -> str:
        headers = dict(scope.get("headers") or [])

        if settings.trust_proxy_headers:
            forwarded = headers.get(b"x-forwarded-for")

            if forwarded:
                candidate = (
                    forwarded.decode("latin-1").split(",")[0].strip()
                )

                if candidate:
                    return candidate[:64]

        client = scope.get("client")

        return client[0] if client else "unknown"

    @staticmethod
    async def _consume(key: str, limit: int) -> tuple[bool, int]:
        """返回 (是否放行, 需要等待的秒数)。"""

        try:
            client = get_async_redis()
            count, ttl = await client.eval(
                _RATE_LIMIT_LUA,
                1,
                key,
                _WINDOW_SECONDS,
            )

            if int(count) > limit:
                return False, max(1, int(ttl))

            return True, 0

        except Exception:
            logger.warning("限流检查失败，放行请求", exc_info=True)
            return True, 0

    @staticmethod
    async def _reject(send, retry_after: int, limit: int) -> None:
        message = f"请求过于频繁，请 {retry_after} 秒后重试"

        body = json.dumps(
            {
                "success": False,
                "error": {
                    "code": "RATE_LIMITED",
                    "message": message,
                },
                "request_id": get_request_id(),
                "detail": message,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"retry-after", str(retry_after).encode("ascii")),
            (b"x-ratelimit-limit", str(limit).encode("ascii")),
        ]

        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": headers,
            }
        )
        await send({"type": "http.response.body", "body": body})
