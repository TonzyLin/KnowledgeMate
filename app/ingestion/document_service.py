
from app.ingestion.document_lock import document_lock
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config.settings import settings
from app.database.engine import get_engine, release_engine



async def delete_document(
    document_id: str,
    user_id: str,
) -> int:
    """
    删除指定用户的指定文档及其全部 Chunk。
    返回删除的 Chunk 数量。

    使用文档锁，避免与更新、回滚操作发生并发冲突。
    """

    # 删除操作与更新、回滚共用同一把锁
    async with document_lock(
        document_id=document_id,
        user_id=user_id,
    ):

        engine = get_engine()

        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    text("""
                        DELETE
                        FROM knowledge_documents
                        WHERE langchain_metadata ->> 'document_id' = :document_id
                          AND langchain_metadata ->> 'user_id' = :user_id
                    """),
                    {
                        "document_id": document_id,
                        "user_id": user_id,
                    },
                )

                return result.rowcount

        finally:
            await release_engine(engine)



async def find_document_by_hash(
        file_hash: str,
        user_id: str,
) -> dict | None:
    """
    根据文件指纹和用户 ID 查找已存在的文档。
    找到返回文档信息，找不到返回 None。
    """
    engine = get_engine()

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("""
                     SELECT langchain_metadata ->> 'document_id' AS document_id, langchain_metadata ->> 'source' AS file_name, langchain_metadata ->> 'file_hash' AS file_hash, COUNT(*) OVER () AS chunk_count
                     FROM knowledge_documents
                     WHERE langchain_metadata ->> 'file_hash' = :file_hash
                       AND langchain_metadata ->> 'user_id' = :user_id
                         LIMIT 1
                     """),
                {
                    "file_hash": file_hash,
                    "user_id": user_id,
                },
            )

            row = result.mappings().first()

            if row is None:
                return None

            return dict(row)

    finally:
        await release_engine(engine)


async def list_documents(
        user_id: str,
) -> list[dict]:
    """
    查询指定用户的文档列表。
    每份文档只返回一条记录，并统计对应的 Chunk 数量。
    """
    engine = get_engine()

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("""
                     WITH versioned_documents
                              AS (SELECT langchain_metadata ->> 'document_id' AS document_id, langchain_metadata ->> 'source' AS file_name, langchain_metadata ->> 'file_hash' AS file_hash, COALESCE (
                         CASE
                         WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                         THEN (langchain_metadata ->> 'version'):: INTEGER
                         ELSE NULL
                         END, 1
                         ) AS version, COUNT (*) OVER (
                         PARTITION BY
                         langchain_metadata ->> 'document_id', COALESCE (
                         CASE
                         WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                         THEN (langchain_metadata ->> 'version'):: INTEGER
                         ELSE NULL
                         END, 1
                         )
                         ) AS chunk_count, ROW_NUMBER() OVER (
                         PARTITION BY langchain_metadata ->> 'document_id'
                         ORDER BY
                         COALESCE (
                         CASE
                         WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                         THEN (langchain_metadata ->> 'version'):: INTEGER
                         ELSE NULL
                         END, 1
                         ) DESC, (langchain_metadata ->> 'chunk_index'):: INTEGER ASC
                         ) AS row_num
                     FROM knowledge_documents
                     WHERE langchain_metadata ->> 'user_id' = :user_id
                         )
                     SELECT document_id,
                            file_name,
                            file_hash,
                            version,
                            chunk_count
                     FROM versioned_documents
                     WHERE row_num = 1
                     ORDER BY file_name
                     """),
                {
                    "user_id": user_id,
                },
            )

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    finally:
        await release_engine(engine)


async def search_documents(
    user_id: str,
    keyword: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """
    分页 + 关键字搜索指定用户的文档列表。

    与 list_documents 返回结构一致，额外返回匹配总数。
    搜索与分页在 SQL 层完成，避免全量拉取后内存过滤/切片。
    """
    engine = get_engine()

    keyword = (keyword or "").strip()

    outer_filter = ""
    params: dict = {"user_id": user_id}

    if keyword:
        escaped_keyword = (
            keyword.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        outer_filter = " AND file_name ILIKE :keyword ESCAPE '\\'"
        params["keyword"] = f"%{escaped_keyword}%"

    latest_cte = """
        WITH versioned_documents AS (
            SELECT
                langchain_metadata ->> 'document_id' AS document_id,
                langchain_metadata ->> 'source' AS file_name,
                langchain_metadata ->> 'file_hash' AS file_hash,
                COALESCE(
                    CASE
                        WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                        THEN (langchain_metadata ->> 'version')::INTEGER
                        ELSE NULL
                    END,
                    1
                ) AS version,
                COUNT(*) OVER (
                    PARTITION BY
                        langchain_metadata ->> 'document_id',
                        COALESCE(
                            CASE
                                WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                                THEN (langchain_metadata ->> 'version')::INTEGER
                                ELSE NULL
                            END,
                            1
                        )
                ) AS chunk_count,
                ROW_NUMBER() OVER (
                    PARTITION BY langchain_metadata ->> 'document_id'
                    ORDER BY
                        COALESCE(
                            CASE
                                WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                                THEN (langchain_metadata ->> 'version')::INTEGER
                                ELSE NULL
                            END,
                            1
                        ) DESC,
                        (langchain_metadata ->> 'chunk_index')::INTEGER ASC
                ) AS row_num
            FROM knowledge_documents
            WHERE langchain_metadata ->> 'user_id' = :user_id
        )
    """

    try:
        async with engine.connect() as conn:
            total = (
                await conn.execute(
                    text(
                        f"{latest_cte} "
                        "SELECT COUNT(*) FROM versioned_documents "
                        f"WHERE row_num = 1{outer_filter}"
                    ),
                    params,
                )
            ).scalar_one()

            result = await conn.execute(
                text(
                    f"{latest_cte} "
                    "SELECT document_id, file_name, file_hash, version, chunk_count "
                    "FROM versioned_documents "
                    f"WHERE row_num = 1{outer_filter} "
                    "ORDER BY file_name "
                    "LIMIT :limit OFFSET :offset"
                ),
                {**params, "limit": limit, "offset": offset},
            )

            rows = [dict(row) for row in result.mappings().all()]

            return rows, int(total)

    finally:
        await release_engine(engine)


async def get_document_by_id(
        document_id: str,
        user_id: str,
) -> dict | None:
    """
    根据文档 ID 和用户 ID 查询文档信息。
    返回文档 ID、文件名称、文件指纹和当前版本。
    """
    engine = get_engine()

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("""
                     SELECT langchain_metadata ->> 'document_id' AS document_id, langchain_metadata ->> 'source' AS file_name, langchain_metadata ->> 'file_hash' AS file_hash, COALESCE (
                         CASE
                         WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                         THEN (langchain_metadata ->> 'version'):: INTEGER
                         ELSE NULL
                         END, 1
                         ) AS version
                     FROM knowledge_documents
                     WHERE langchain_metadata ->> 'document_id' = :document_id
                       AND langchain_metadata ->> 'user_id' = :user_id
                     ORDER BY
                         COALESCE (
                         CASE
                         WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                         THEN (langchain_metadata ->> 'version'):: INTEGER
                         ELSE NULL
                         END,
                         1
                         ) DESC
                         LIMIT 1
                     """),
                {
                    "document_id": document_id,
                    "user_id": user_id,
                },
            )

            row = result.mappings().first()

            if row is None:
                return None

            return dict(row)

    finally:
        await release_engine(engine)



async def _delete_document_version_unlocked(
    document_id: str,
    user_id: str,
    version: int,
) -> int:
    """
    内部删除函数。
    调用方必须已经持有对应文档锁。
    返回删除的 Chunk 数量。
    """

    engine = get_engine()

    try:
        async with engine.begin() as conn:
            result = await conn.execute(
                text("""
                    DELETE
                    FROM knowledge_documents
                    WHERE langchain_metadata ->> 'document_id' = :document_id
                      AND langchain_metadata ->> 'user_id' = :user_id
                      AND COALESCE(
                          CASE
                              WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                              THEN (langchain_metadata ->> 'version')::INTEGER
                              ELSE NULL
                          END,
                          1
                      ) = :version
                """),
                {
                    "document_id": document_id,
                    "user_id": user_id,
                    "version": version,
                },
            )

            return result.rowcount

    finally:
        await release_engine(engine)


async def delete_document_version(
    document_id: str,
    user_id: str,
    version: int,
) -> int:
    """
    对外删除指定文档的指定历史版本。
    自动获取文档锁，返回删除的 Chunk 数量。
    """

    async with document_lock(
        document_id=document_id,
        user_id=user_id,
    ):
        return await _delete_document_version_unlocked(
            document_id=document_id,
            user_id=user_id,
            version=version,
        )



async def count_document_version_chunks(
    document_id: str,
    user_id: str,
    version: int,
) -> int:
    """
    统计指定文档指定版本的 Chunk 数量。
    兼容没有 version 元数据的旧数据，默认版本为 1。
    """
    engine = get_engine()

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM knowledge_documents
                    WHERE langchain_metadata ->> 'document_id' = :document_id
                      AND langchain_metadata ->> 'user_id' = :user_id
                      AND COALESCE(
                          CASE
                              WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                              THEN (langchain_metadata ->> 'version')::INTEGER
                              ELSE NULL
                          END,
                          1
                      ) = :version
                """),
                {
                    "document_id": document_id,
                    "user_id": user_id,
                    "version": version,
                },
            )

            return result.scalar_one()

    finally:
        await release_engine(engine)


async def list_document_versions(
    document_id: str,
    user_id: str,
) -> list[dict]:
    """
    查询指定文档的全部历史版本。
    按版本号从新到旧排列，并统计每个版本的 Chunk 数量。
    """
    engine = get_engine()

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("""
                    SELECT
                        langchain_metadata ->> 'document_id' AS document_id,
                        langchain_metadata ->> 'source' AS file_name,
                        langchain_metadata ->> 'file_hash' AS file_hash,

                        COALESCE(
                            CASE
                                WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                                THEN (langchain_metadata ->> 'version')::INTEGER
                                ELSE NULL
                            END,
                            1
                        ) AS version,

                        COUNT(*) AS chunk_count

                    FROM knowledge_documents

                    WHERE langchain_metadata ->> 'document_id' = :document_id
                      AND langchain_metadata ->> 'user_id' = :user_id

                    GROUP BY
                        langchain_metadata ->> 'document_id',
                        langchain_metadata ->> 'source',
                        langchain_metadata ->> 'file_hash',
                        COALESCE(
                            CASE
                                WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                                THEN (langchain_metadata ->> 'version')::INTEGER
                                ELSE NULL
                            END,
                            1
                        )

                    ORDER BY version DESC
                """),
                {
                    "document_id": document_id,
                    "user_id": user_id,
                },
            )

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    finally:
        await release_engine(engine)


async def get_document_version_chunks(
    document_id: str,
    user_id: str,
    version: int,
) -> list[dict]:
    """
    查询指定文档指定版本的全部 Chunk。
    按 chunk_index 从小到大排列。
    同时返回 chunk_id（= langchain_id）以便前端定位。
    """
    engine = get_engine()

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text("""
                    SELECT
                        langchain_id::text AS chunk_id,
                        content,
                        langchain_metadata
                    FROM knowledge_documents
                    WHERE langchain_metadata ->> 'document_id' = :document_id
                      AND langchain_metadata ->> 'user_id' = :user_id
                      AND COALESCE(
                          CASE
                              WHEN (langchain_metadata ->> 'version') ~ '^[0-9]+$'
                              THEN (langchain_metadata ->> 'version')::INTEGER
                              ELSE NULL
                          END,
                          1
                      ) = :version
                    ORDER BY
                        CASE
                            WHEN (langchain_metadata ->> 'chunk_index') ~ '^[0-9]+$'
                            THEN (langchain_metadata ->> 'chunk_index')::INTEGER
                            ELSE 0
                        END ASC
                """),
                {
                    "document_id": document_id,
                    "user_id": user_id,
                    "version": version,
                },
            )

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    finally:
        await release_engine(engine)


