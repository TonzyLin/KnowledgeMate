from sqlalchemy import text

from app.database.engine import get_engine, release_engine
from app.ingestion.document_lock import document_lock
from app.ingestion.document_service import get_document_by_id


async def rollback_document(
    document_id: str,
    user_id: str,
    target_version: int,
) -> dict:
    """
    将文档回滚到指定历史版本。

    回滚不会覆盖历史数据，而是创建一个新版本。
    旧版本 Chunk 的 content 与 embedding 已存在于向量表中，
    这里通过 INSERT ... SELECT 直接复制行，避免重新请求 Embedding API，
    实现零成本回滚。使用文档锁避免与更新/其他回滚并发冲突。
    """

    # 同一文档的更新和回滚必须串行执行
    async with document_lock(document_id, user_id):

        # 1. 查询当前文档
        current_document = await get_document_by_id(
            document_id=document_id,
            user_id=user_id,
        )

        if not current_document:
            return {
                "status": "not_found",
                "message": "找不到该用户的指定文档。",
            }

        current_version = current_document["version"]

        # 2. 校验目标版本
        if target_version <= 0:
            raise ValueError("目标版本号必须大于 0")

        if target_version > current_version:
            raise ValueError("目标版本不存在，不能回滚到未来版本")

        # 3. 如果目标版本就是当前版本，无需回滚
        if target_version == current_version:
            return {
                "status": "unchanged",
                "document_id": document_id,
                "version": current_version,
                "message": "目标版本已经是当前版本，无需回滚。",
            }

        # 4. 生成新的版本号
        new_version = current_version + 1

        # 5. 复制目标版本的行（保留 embedding），生成新版本的 Chunk
        engine = get_engine()

        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    text("""
                        INSERT INTO knowledge_documents
                            (langchain_id, content, embedding, langchain_metadata)
                        SELECT
                            gen_random_uuid()::uuid,
                            content,
                            embedding,
                            (langchain_metadata::jsonb ||
                                jsonb_build_object(
                                    'version', CAST(:new_version AS INTEGER),
                                    'rollback_from_version', CAST(:target_version AS INTEGER),
                                    'operation', 'rollback'
                                )
                            )::json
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
                          ) = :target_version
                        RETURNING langchain_id
                    """),
                    {
                        "document_id": document_id,
                        "user_id": user_id,
                        "target_version": target_version,
                        "new_version": new_version,
                    },
                )

                ids = [str(row[0]) for row in result.fetchall()]

        finally:
            await release_engine(engine)

        # 6. 目标版本无数据：回滚前目标版本可能已被删除
        if not ids:
            return {
                "status": "version_not_found",
                "document_id": document_id,
                "target_version": target_version,
                "message": "指定历史版本不存在或没有可恢复的数据。",
            }

        # 7. 返回回滚结果
        return {
            "status": "success",
            "document_id": document_id,
            "previous_version": current_version,
            "new_version": new_version,
            "restored_from_version": target_version,
            "chunk_count": len(ids),
            "ids": ids,
            "message": "文档回滚成功，历史版本已保留。",
        }
