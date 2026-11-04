"""
Celery Worker 内的事件循环管理。

背景：
    项目里 `pg_engine`（SQLAlchemy AsyncEngine + asyncpg 连接池）和
    `embeddings`（httpx AsyncClient）都是进程级单例，在模块导入时创建。
    而原先每个 Celery 任务都调用 `asyncio.run(...)`，会新建并在结束后
    关闭事件循环。

    于是第二个任务一开始就踩在已关闭的循环上：
        RuntimeError: Event loop is closed
        AttributeError: 'NoneType' object has no attribute 'send'

    表现为「批量上传时第一个文件成功，其余全部失败」。

解决：
    Worker 进程内维护一个长期存活的事件循环，所有任务在该循环里执行。
    全局连接池与 HTTP 客户端始终绑定同一个循环，连接可复用，
    也省掉每个任务重建连接的开销。

约束：
    只能在单线程执行模型下使用（solo / prefork 的每个子进程各自独立）。
    不要与 threads / gevent 池混用。
"""

import asyncio
import logging
from typing import Any, Coroutine, TypeVar


logger = logging.getLogger(__name__)

T = TypeVar("T")

_worker_loop: asyncio.AbstractEventLoop | None = None


def get_worker_loop() -> asyncio.AbstractEventLoop:
    """获取（必要时创建）当前进程的常驻事件循环。"""
    global _worker_loop

    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_loop)

        logger.info("已创建 Worker 常驻事件循环")

    return _worker_loop


def run_in_worker_loop(coro: Coroutine[Any, Any, T]) -> T:
    """
    在常驻事件循环中执行协程。

    注意：同一时刻只能有一个任务在使用该循环，
    调用方需保证串行（solo 池天然满足）。
    """
    loop = get_worker_loop()

    if loop.is_running():
        raise RuntimeError(
            "Worker 事件循环正在运行，检测到并发调用；"
            "请使用 solo 或 prefork 池，勿使用 threads/gevent。"
        )

    return loop.run_until_complete(coro)


def close_worker_loop() -> None:
    """进程退出时释放循环（测试与优雅关闭用）。"""
    global _worker_loop

    if _worker_loop is None:
        return

    if not _worker_loop.is_closed():
        try:
            _worker_loop.run_until_complete(_worker_loop.shutdown_asyncgens())
        except Exception:
            logger.exception("关闭 Worker 事件循环时发生异常")

        _worker_loop.close()

    _worker_loop = None
