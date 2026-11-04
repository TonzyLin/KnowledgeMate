
import uuid
from pathlib import Path

from app.ingestion.document_service import find_document_by_hash
from app.ingestion.file_utils import calculate_file_hash
from app.ingestion.document_loader import load_document
from app.ingestion.text_splitter import split_documents
from app.database.vector_store import get_vector_store


async def ingest_document(
    file_path: str,
    user_id: str,
    document_id: str | None = None,
    file_name: str | None = None,
) -> dict:
    """
    文档向量入库服务。

    参数：
        file_path: 磁盘上的临时文件路径（随机命名）
        user_id: 归属用户
        document_id: 已有文档 ID（重试时复用）
        file_name: 用户上传时的原始文件名；缺省时退回磁盘文件名。
            必须保存原始名，否则列表与引用来源只能显示随机文件名。

    功能：
    1. 检查文件是否存在。
    2. 计算文件 SHA256 哈希。
    3. 检查用户是否上传过相同文件。
    4. 加载文档并进行文本分块。
    5. 为每个分块生成稳定的 UUID。
    6. 写入 PGVectorStore。
    7. 支持相同 document_id 的任务重试。

    相同 document_id 和 chunk_index 会生成相同的向量 ID，
    便于任务重试时更新已有分块。
    """

    path = Path(file_path)

    # 1. 检查文件
    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")

    if not path.is_file():
        raise ValueError(f"路径不是有效文件：{file_path}")

    if not user_id or not user_id.strip():
        raise ValueError("user_id 不能为空")

    # 2. 确定 document_id
    if document_id is None:
        document_id = str(uuid.uuid4())

    try:
        document_uuid = uuid.UUID(document_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("document_id 必须是有效的 UUID") from exc

    # 3. 计算文件哈希
    file_hash = calculate_file_hash(str(path))

    # 4. 检查重复文档
    existing_document = await find_document_by_hash(
        file_hash=file_hash,
        user_id=user_id,
    )

    if (
        existing_document
        and existing_document.get("document_id") != document_id
    ):
        return {
            "document_id": existing_document["document_id"],
            "file_name": existing_document["file_name"],
            "file_hash": existing_document["file_hash"],
            # 已有文档的权威分块数，供任务记录展示
            "chunk_count": existing_document.get("chunk_count") or 0,
            "ids": [],
            "status": "duplicate",
            "message": "该用户已经上传过相同内容的文档，已跳过重复入库。",
        }

    # 5. 加载文档
    documents = load_document(str(path))

    if not documents:
        raise ValueError("文档内容为空，无法入库")

    # 6. 文本分块
    chunks = split_documents(documents)

    if not chunks:
        raise ValueError("文档分块结果为空，无法入库")

    # 7. 设置分块元数据
    # 优先使用用户上传时的原始文件名，避免暴露磁盘随机名
    display_name = (file_name or "").strip() or path.name

    for index, chunk in enumerate(chunks):
        chunk.metadata.update({
            "source": display_name,
            "user_id": user_id,
            "document_id": document_id,
            "file_hash": file_hash,
            "version": 1,
            "chunk_index": index,
        })

    # 8. 生成稳定的向量 ID
    # 同一个 document_id + chunk_index 始终生成相同 UUID
    vector_ids = [
        uuid.uuid5(document_uuid, f"chunk:{index}")
        for index in range(len(chunks))
    ]

    # 9. 获取向量数据库
    vector_store = await get_vector_store()

    # 10. 写入向量数据库
    ids = await vector_store.aadd_documents(
        documents=chunks,
        ids=vector_ids,
    )

    # 11. 返回入库结果
    return {
        "document_id": document_id,
        "file_name": display_name,
        "file_hash": file_hash,
        "chunk_count": len(chunks),
        "ids": [str(item) for item in ids],
        "status": "success",
        "message": "文档向量入库成功",
    }
