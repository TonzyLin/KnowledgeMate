
import psycopg

from app.config.settings import settings


def check_database():
    """检查 PostgreSQL 是否能够正常连接。"""

    print("1. 正在连接 PostgreSQL...", flush=True)

    with psycopg.connect(
        settings.database_sync_url,
        connect_timeout=5,
    ) as conn:
        print("2. PostgreSQL 连接成功，正在执行 SQL...", flush=True)

        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT
                    current_database(),
                    current_user,
                    version();
            """)

            result = cursor.fetchone()

    print("3. 数据库检查完成", flush=True)
    return result


def check_pgvector():
    """检查 pgvector 扩展是否已经启用。"""

    print("4. 正在检查 pgvector...", flush=True)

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

    print("5. pgvector 检查完成", flush=True)
    return result
