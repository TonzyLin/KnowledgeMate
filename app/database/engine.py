"""
数据库异步引擎管理（§8.2）。

背景：
此前检索、文档查询等路径每次调用都会 create_async_engine 并在结束后 dispose，
实测单次建连开销约 2 秒，而复用连接池仅需数毫秒。
因此统一改为进程内共享引擎，由应用生命周期负责释放。

约定：
- 业务代码通过 get_engine() 获取共享引擎，不要自行创建。
- 共享引擎禁止被单次请求释放，release_engine() 已内置该保护。
"""

import logging

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config.settings import settings


logger = logging.getLogger(__name__)


_shared_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    """获取进程内共享的异步引擎（惰性创建）。"""

    global _shared_engine

    if _shared_engine is None:
        _shared_engine = create_async_engine(
            settings.database_async_url,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_recycle=settings.db_pool_recycle,
            pool_timeout=settings.db_pool_timeout,
        )

        logger.info(
            "database engine created: pool_size=%s max_overflow=%s "
            "pool_recycle=%s pool_timeout=%s",
            settings.db_pool_size,
            settings.db_max_overflow,
            settings.db_pool_recycle,
            settings.db_pool_timeout,
        )

    return _shared_engine


async def release_engine(engine: AsyncEngine | None) -> None:
    """
    释放引擎。

    共享引擎由应用关闭流程统一释放，这里直接返回，
    避免单次请求把公共连接池销毁。
    """

    if engine is None or engine is _shared_engine:
        return

    await engine.dispose()


async def dispose_engine() -> None:
    """应用关闭时释放共享引擎。"""

    global _shared_engine

    if _shared_engine is None:
        return

    await _shared_engine.dispose()

    logger.info("database engine disposed")

    _shared_engine = None
