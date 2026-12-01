
import logging

import psycopg

from app.config.settings import settings

logger = logging.getLogger(__name__)


def check_database():
    """检查 PostgreSQL 是否能够正常连接。"""

    logger.info("1. 正在连接 PostgreSQL...")

    with psycopg.connect(
        settings.database_sync_url,
        connect_timeout=5,
    ) as conn:
        logger.info("2. PostgreSQL 连接成功，正在执行 SQL...")

        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT
                    current_database(),
                    current_user,
                    version();
            """)

            result = cursor.fetchone()

    logger.info("3. 数据库检查完成")
    return result


def check_pgvector():
    """检查 pgvector 扩展是否已经启用。"""

    logger.info("4. 正在检查 pgvector...")

    with psycopg.connect(
        settings.database_sync_url,
        connect_timeout=5,
    ) as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT extname, extversion
                FROM pg_extension
                WHERE extname = 'vector';
            """)

            result = cursor.fetchone()

    logger.info("5. pgvector 检查完成")
    return result
