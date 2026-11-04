"""
全局测试配置。

共享数据库引擎是进程级单例，而每个测试用 asyncio.run() 创建独立事件循环。
asyncpg 连接会绑定到创建它的事件循环，跨循环复用会报 "Event loop is closed"。
因此每个测试结束后重置单例，让下一个测试重新创建引擎。

生产环境只有一个事件循环，不受此影响。
"""

import asyncio

import pytest

from app.database import engine as engine_module


@pytest.fixture(autouse=True)
def reset_shared_engine():
    yield

    engine = engine_module._shared_engine
    engine_module._shared_engine = None

    if engine is None:
        return

    # 连接绑定在已关闭的事件循环上，dispose 失败属于预期情况
    try:
        asyncio.run(engine.dispose())
    except Exception:
        pass
