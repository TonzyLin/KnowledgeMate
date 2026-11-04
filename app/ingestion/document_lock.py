
from contextlib import asynccontextmanager

from sqlalchemy import text

from app.database.engine import get_engine, release_engine


@asynccontextmanager
async def document_lock(
    document_id: str,
    user_id: str,
):
    """
    获取指定用户文档的 PostgreSQL 事务级排他锁。

    同一用户的同一文档，同一时间只能执行一个
    更新或回滚操作。

    事务结束后，PostgreSQL 自动释放锁；
    连接由共享连接池回收，不在单次调用中销毁引擎。
    """

    engine = get_engine()

    try:
        async with engine.begin() as conn:
            # 使用用户 ID 和文档 ID 生成独立锁标识
            lock_key = f"{user_id}:{document_id}"

            await conn.execute(
                text("""
                    SELECT pg_advisory_xact_lock(
                        hashtextextended(:lock_key, 0)
                    )
                """),
                {
                    "lock_key": lock_key,
                },
            )

            # 锁在整个上下文期间保持有效
            yield

    finally:
        await release_engine(engine)
