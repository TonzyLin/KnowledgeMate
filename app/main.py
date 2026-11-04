
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import api_router
from app.config.settings import settings
from app.core.exception_handlers import register_exception_handlers
from app.core.logging_config import setup_logging
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import RateLimitMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.database.engine import dispose_engine, get_engine


setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动日志、关闭时释放连接池。"""

    logger.info(
        "KnowledgeMate API 启动 | env=%s",
        getattr(settings, "app_env", "development"),
    )

    yield

    await dispose_engine()

    logger.info("KnowledgeMate API 已停止")


app = FastAPI(
    title="KnowledgeMate API",
    description="AI Knowledge Management and RAG System",
    version="1.0.0",
    lifespan=lifespan,
)

# 中间件注册顺序：先 add 的在最内层。
# 由外到内 = RequestContext → SecurityHeaders → CORS → RateLimit → 路由。
# 这样限流返回的 429 也会带上 CORS 头、安全头与 X-Request-ID。
app.add_middleware(RateLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-Request-ID",
    ],
    expose_headers=[
        "X-Request-ID",
        "Content-Disposition",
        "Retry-After",
    ],
)

app.add_middleware(SecurityHeadersMiddleware)

# 最外层：保证所有响应（含 CORS 预检与 429）都有 Trace ID
app.add_middleware(RequestContextMiddleware)

# 统一异常响应格式
register_exception_handlers(app)

# 注册 API 路由
app.include_router(
    api_router,
    prefix="/api/v1",
)


@app.get("/health", tags=["Health"])
async def health_check():
    """存活探针：只反映进程是否可响应。"""

    return {
        "status": "ok",
        "service": "KnowledgeMate API",
    }


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    """就绪探针：检查数据库与 Redis 是否可用。"""

    checks = {
        "database": False,
        "redis": False,
    }

    try:
        engine = get_engine()

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

        checks["database"] = True
    except Exception:
        logger.warning("就绪检查：数据库不可用", exc_info=True)

    try:
        from redis.asyncio import Redis

        client = Redis.from_url(settings.redis_url)

        try:
            await client.ping()
            checks["redis"] = True
        finally:
            await client.aclose()
    except Exception:
        logger.warning("就绪检查：Redis 不可用", exc_info=True)

    ready = checks["database"] and checks["redis"]

    return JSONResponse(
        status_code=(
            status.HTTP_200_OK
            if ready
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
        content={
            "status": "ok" if ready else "degraded",
            "checks": checks,
        },
    )
