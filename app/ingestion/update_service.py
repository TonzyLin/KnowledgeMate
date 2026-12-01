from app.ingestion.document_lock import document_lock
from pathlib import Path

from app.ingestion.document_service import (
    get_document_by_id,
    _delete_document_version_unlocked,
)
from app.ingestion.file_utils import calculate_file_hash
from app.ingestion.document_loader import load_document
from app.ingestion.text_splitter import split_documents
from app.database.vector_store import get_vector_store



async def update_document(
    file_path: str,
    document_id: str,
    user_id: str,
    file_name: str | None = None,
) -> dict:
    """
    更新已有文档：
    保留 document_id，递增版本号。
    使用 PostgreSQL 事务级锁，避免并发版本冲突。

    file_name 为用户上传时的原始文件名，缺省时退回磁盘文件名。
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")

    # 同一文档的更新和回滚操作必须串行执行
    async with document_lock(document_id, user_id):

        # 1. 查询当前文档
        existing_document = await get_document_by_id(
            document_id=document_id,
            user_id=user_id,
        )

        if not existing_document:
            return {
                "status": "not_found",
                "message": "找不到该用户的指定文档。",
            }

        # 2. 计算新文件的 SHA256 指纹
        new_file_hash = calculate_file_hash(str(path))

        # 3. 判断文件内容是否发生变化
        if new_file_hash == existing_document["file_hash"]:
            return {
                "status": "unchanged",
                "document_id": document_id,
                "version": existing_document["version"],
                "message": "文件内容没有变化，无需更新。",
            }

        # 4. 计算新版本号
        new_version = existing_document["version"] + 1

        # 5. 加载新文件
        documents = load_document(str(path))

        if not documents:
            raise ValueError("新文档内容为空，无法更新")

        # 6. 对新文件进行分块
        chunks = split_documents(documents)

        if not chunks:
            raise ValueError("新文档分块结果为空，无法更新")

        # 7. 为每个 Chunk 添加版本元数据
        display_name = (file_name or "").strip() or path.name

        for index, chunk in enumerate(chunks):
            chunk.metadata.update({
                "source": display_name,
                "user_id": user_id,
                "document_id": document_id,
                "file_hash": new_file_hash,
                "version": new_version,
                "chunk_index": index,
                "operation": "update",
            })

        # 8. 获取向量数据库
        vector_store = await get_vector_store()

        # 9. 写入新版本
        try:
            ids = await vector_store.aadd_documents(chunks)

            if not ids or len(ids) != len(chunks):
                raise RuntimeError(
                    "新版本写入失败，返回的 Chunk 数量不正确"
                )

        except Exception:
            await _delete_document_version_unlocked(
                document_id=document_id,
                user_id=user_id,
                version=new_version,
            )
            raise

        # 10. 返回更新成功结果
        return {
            "status": "success",
            "document_id": document_id,
            "file_name": display_name,
            "file_hash": new_file_hash,
            "previous_version": existing_document["version"],
            "new_version": new_version,
            "version": new_version,
            "chunk_count": len(chunks),
            "ids": ids,
            "message": "文档更新成功，历史版本已保留。",
        }
