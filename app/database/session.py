
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.engine import get_engine


# 复用进程内共享引擎，避免每个请求重复建连
async_engine = get_engine()


# 创建异步 Session 工厂
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    """
    FastAPI 数据库依赖。
    每个请求获取独立的数据库会话，
    请求结束后自动关闭会话。
    """
    async with AsyncSessionLocal() as session:
        yield session
