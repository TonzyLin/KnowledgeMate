
from app.ingestion.document_lock import document_lock
from app.ingestion.document_service import (
    get_document_by_id,
    get_document_version_chunks,
    _delete_document_version_unlocked,
)
from app.database.vector_store import get_vector_store
from langchain_core.documents import Document



async def rollback_document(
    document_id: str,
    user_id: str,
    target_version: int,
) -> dict:
    """
    将文档回滚到指定历史版本。

    回滚不会覆盖历史数据，而是创建一个新版本。
    使用文档锁，避免与更新或其他回滚操作发生并发冲突。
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

        # 4. 获取目标历史版本的所有 Chunk
        historical_chunks = await get_document_version_chunks(
            document_id=document_id,
            user_id=user_id,
            version=target_version,
        )

        if not historical_chunks:
            return {
                "status": "version_not_found",
                "document_id": document_id,
                "target_version": target_version,
                "message": "指定历史版本不存在或没有可恢复的数据。",
            }

        # 5. 生成新的版本号
        new_version = current_version + 1

        # 6. 将历史数据转换为 LangChain Document
        documents = []

        for chunk in historical_chunks:
            metadata = dict(chunk["langchain_metadata"])

            metadata.update({
                "document_id": document_id,
                "user_id": user_id,
                "version": new_version,
                "rollback_from_version": target_version,
                "operation": "rollback",
            })

            documents.append(
                Document(
                    page_content=chunk["content"],
                    metadata=metadata,
                )
            )

        # 7. 获取向量数据库
        vector_store = await get_vector_store()

        # 8. 写入新的回滚版本
        try:
            ids = await vector_store.aadd_documents(documents)

            if not ids or len(ids) != len(documents):
                raise RuntimeError(
                    "回滚失败，返回的 Chunk 数量不正确"
                )

        except Exception:
            # 清理本次回滚可能留下的数据
            await _delete_document_version_unlocked(
                document_id=document_id,
                user_id=user_id,
                version=new_version,
            )
            raise

        # 9. 返回回滚结果
        return {
            "status": "success",
            "document_id": document_id,
            "previous_version": current_version,
            "new_version": new_version,
            "restored_from_version": target_version,
            "chunk_count": len(documents),
            "ids": ids,
            "message": "文档回滚成功，历史版本已保留。",
        }

