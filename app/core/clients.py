"""
进程 / 事件循环级共享异步客户端管理。

设计考量：
- 生产环境（uvicorn / Celery worker_loop）长期运行在单个事件循环上，
  复用连接池可消除每次请求重复创建 Redis / HTTP 连接与 TLS 握手的开销。
- pytest 中不同用例常各自调用 asyncio.run() 创建并销毁事件循环；
  使用 WeakKeyDictionary 按运行中的事件循环隔离客户端实例，
  避免跨已关闭事件循环复用连接导致的 "Event loop is closed" 错误。
"""

from __future__ import annotations

import asyncio
import logging
from weakref import WeakKeyDictionary

import httpx
from openai import AsyncOpenAI
from redis.asyncio import Redis

from app.config.settings import settings


logger = logging.getLogger(__name__)

_redis_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, Redis] = (
    WeakKeyDictionary()
)
_http_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = (
    WeakKeyDictionary()
)
_openai_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncOpenAI] = (
    WeakKeyDictionary()
)


def get_async_redis() -> Redis:
    """获取当前事件循环共享的异步 Redis 客户端。"""

    loop = asyncio.get_running_loop()
    client = _redis_clients.get(loop)

    if client is None:
        client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        _redis_clients[loop] = client

    return client


def get_async_http_client() -> httpx.AsyncClient:
    """获取当前事件循环共享的异步 HTTP 客户端（用于 Reranker 等外部 HTTP 调用）。"""

    loop = asyncio.get_running_loop()
    client = _http_clients.get(loop)

    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=60.0,
            limits=httpx.Limits(
                max_connections=50,
                max_keepalive_connections=20,
            ),
        )
        _http_clients[loop] = client

    return client


def get_async_openai() -> AsyncOpenAI:
    """获取当前事件循环共享的 AsyncOpenAI 客户端（DashScope 兼容接口）。

    复用连接可消除每次问答/查询改写/Agent 执行重复创建客户端
    与 TLS 握手的开销；不同请求可单独覆盖 timeout 参数。
    """

    loop = asyncio.get_running_loop()
    client = _openai_clients.get(loop)

    if client is None:
        client = AsyncOpenAI(
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
            timeout=settings.model_timeout,
            max_retries=settings.model_max_retries,
        )
        _openai_clients[loop] = client

    return client


async def close_loop_clients() -> None:
    """关闭当前事件循环关联的共享客户端（在应用关闭时调用）。"""

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    redis_client = _redis_clients.pop(loop, None)
    if redis_client is not None:
        try:
            await redis_client.aclose()
        except Exception:
            logger.debug("关闭共享 Redis 客户端失败", exc_info=True)

    http_client = _http_clients.pop(loop, None)
    if http_client is not None and not http_client.is_closed:
        try:
            await http_client.aclose()
        except Exception:
            logger.debug("关闭共享 HTTP 客户端失败", exc_info=True)

    openai_client = _openai_clients.pop(loop, None)
    if openai_client is not None:
        try:
            await openai_client.close()
        except Exception:
            logger.debug("关闭共享 OpenAI 客户端失败", exc_info=True)
