
import logging
import mimetypes
import uuid
from pathlib import Path

import redis

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import settings
from app.security.dependencies import get_current_user

from app.ingestion.document_service import (
    list_documents,
    list_document_versions,
    get_document_by_id,
    get_document_version_chunks,
    delete_document,
    delete_document_version,
)
from app.ingestion.document_file_service import (
    delete_document_files,
    get_document_file,
    has_document_file,
    list_document_files,
    register_document_file,
    resolve_storage_path,
)
from app.ingestion.update_service import update_document
from app.ingestion.rollback_service import rollback_document

from app.database.session import get_db
from app.models.document_task import DocumentTask
from app.models.task_outbox import TaskOutbox
from app.repositories.document_task_repository import (
    DocumentTaskRepository,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)


# Redis 任务归属记录
redis_client = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
)

# 任务归属记录保留 24 小时
TASK_OWNER_TTL = 86400


# 文档处理状态文案
STATUS_MESSAGES = {
    "pending": "排队等待处理",
    "processing": "正在处理",
    "retrying": "准备重试",
    "success": "处理成功",
    "failure": "处理失败",
}


def get_file_type(file_name: str | None) -> str:
    """从文件名推导文件类型（扩展名，小写）。"""
    suffix = Path(file_name or "").suffix.lower().lstrip(".")
    return suffix or "unknown"


def get_original_filename(filename: str) -> str:
    """
    获取安全的原始文件名。
    同时兼容 Windows 和 Linux 路径分隔符。
    """
    filename = filename.replace("\\", "/")
    return filename.rsplit("/", 1)[-1]


# 允许上传的扩展名（与文档加载器实际支持的类型保持一致）
ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "md", "markdown"}


def validate_upload(file: UploadFile) -> tuple[str, int]:
    """
    校验上传文件的基础属性（§8.3）。

    返回 (安全文件名, 最大允许字节数)。

    校验项：
    1. 文件名非空且去掉路径后非空。
    2. 扩展名在允许列表内，避免把可执行文件当作文档入库。
    3. 大小上限取自配置，实际写入时按块累计校验。
    """

    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="文件名不能为空",
        )

    original_filename = get_original_filename(file.filename)

    if not original_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="无效的文件名",
        )

    extension = Path(original_filename).suffix.lower().lstrip(".")

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "不支持的文件类型："
                f"{extension or '未知'}。"
                f"仅支持 {', '.join(sorted(ALLOWED_EXTENSIONS))}。"
            ),
        )

    # Content-Length 预检：超限立即拒绝，避免读完整个大文件才发现
    declared_size = getattr(file, "size", None)

    max_bytes = max(1, settings.max_upload_size_mb) * 1024 * 1024

    if declared_size and declared_size > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"文件超过大小上限：{settings.max_upload_size_mb} MB"
                f"（当前 {declared_size / 1024 / 1024:.1f} MB）"
            ),
        )

    return original_filename, max_bytes


async def save_upload_file(
    file: UploadFile,
    max_bytes: int | None = None,
) -> str:
    """
    将上传文件保存到 storage/uploads 目录。
    使用随机文件名，避免文件名冲突。
    返回绝对路径。
    文件由后台任务负责清理。

    写入过程中累计大小，超过上限立即中止并删除半成品。
    """

    if max_bytes is None:
        max_bytes = max(1, settings.max_upload_size_mb) * 1024 * 1024

    project_root = Path(__file__).resolve().parents[2]

    upload_dir = project_root / "storage" / "uploads"

    upload_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    original_filename = get_original_filename(
        file.filename or ""
    )

    suffix = Path(original_filename).suffix

    file_path = upload_dir / f"{uuid.uuid4().hex}{suffix}"

    written = 0

    try:
        with file_path.open("wb") as temp_file:
            while content := await file.read(1024 * 1024):
                written += len(content)

                if written > max_bytes:
                    raise HTTPException(
                        # 413 Content Too Large（常量名在不同 Starlette 版本不同）
                        status_code=413,
                        detail=(
                            "文件超过大小上限："
                            f"{settings.max_upload_size_mb} MB"
                        ),
                    )

                temp_file.write(content)

        return str(file_path.resolve())

    except Exception:
        file_path.unlink(missing_ok=True)
        raise

    finally:
        await file.close()


async def save_task_owner(
    task_id: str,
    user_id: str,
) -> None:
    """
    保存 Redis 任务归属记录。
    Redis 仅作为辅助查询记录。
    PostgreSQL 是任务归属的权威数据源。
    """
    owner_key = f"knowledgemate:task_owner:{task_id}"

    try:
        redis_client.setex(
            owner_key,
            TASK_OWNER_TTL,
            user_id,
        )

    except Exception:
        logger.exception(
            "Redis 任务归属记录保存失败 | task_id=%s",
            task_id,
        )


@router.post(
    "/upload",
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    上传文档并创建后台处理任务。

    使用 Transactional Outbox：
    DocumentTask 和 TaskOutbox 在同一个
    PostgreSQL 事务中提交。

    Celery 消息由 Outbox Dispatcher 负责投递。
    """
    original_filename, max_bytes = validate_upload(file)

    file_path = await save_upload_file(file, max_bytes=max_bytes)

    file_size = Path(file_path).stat().st_size

    task_id = str(uuid.uuid4())
    outbox_id = str(uuid.uuid4())

    try:
        # 创建任务记录
        # created_at 由 DocumentTask 模型的默认值自动生成
        task = DocumentTask(
            task_id=task_id,
            user_id=user_id,
            file_name=original_filename,
            status="pending",
            document_id=None,
            chunk_count=0,
            file_size=file_size,
            error_message=None,
        )

        # 创建 Outbox 消息
        outbox_message = TaskOutbox(
            id=outbox_id,
            task_id=task_id,
            user_id=user_id,
            file_path=file_path,
            status="pending",
            attempts=0,
        )

        # 两条记录在同一个事务中提交
        db.add(task)
        db.add(outbox_message)

        await db.commit()

        logger.info(
            "文档任务创建成功 | task_id=%s | user_id=%s | file_name=%s",
            task_id,
            user_id,
            original_filename,
        )

    except Exception as exc:
        await db.rollback()

        logger.exception(
            "文档任务创建失败 | task_id=%s",
            task_id,
        )

        # 只有数据库事务失败时才清理上传文件
        Path(file_path).unlink(missing_ok=True)

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="文档任务创建失败，请稍后重试",
        ) from exc

    # Redis 只负责辅助保存任务归属。
    # 即使 Redis 暂时不可用，也不影响 Outbox 正常投递。
    await save_task_owner(
        task_id=task_id,
        user_id=user_id,
    )

    return {
        "task_id": task_id,
        "file_name": original_filename,
        "status": "pending",
        "message": "文档已提交后台处理",
    }


@router.get("")
async def get_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """获取当前用户的文档列表（含最新处理状态）。"""
    all_documents = await list_documents(
        user_id=user_id,
    )

    keyword = (search or "").strip().lower()

    if keyword:
        all_documents = [
            item
            for item in all_documents
            if keyword in (item.get("file_name") or "").lower()
        ]

    total = len(all_documents)
    page_documents = all_documents[offset: offset + limit]

    latest_tasks = await DocumentTaskRepository.list_latest_by_document_ids(
        db=db,
        user_id=user_id,
        document_ids=[
            item["document_id"]
            for item in page_documents
            if item.get("document_id")
        ],
    )

    available_files = await has_document_file(
        db=db,
        user_id=user_id,
        document_ids=[
            item["document_id"]
            for item in page_documents
            if item.get("document_id")
        ],
    )

    documents = []

    for item in page_documents:
        task = latest_tasks.get(item.get("document_id"))

        documents.append({
            **item,
            "file_type": get_file_type(item.get("file_name")),
            "file_size": task.file_size if task else None,
            "status": task.status if task else None,
            "status_message": (
                STATUS_MESSAGES.get(task.status) if task else None
            ),
            "error_message": task.error_message if task else None,
            "task_id": task.task_id if task else None,
            "uploaded_at": task.created_at if task else None,
            "has_original_file": (
                item.get("document_id") in available_files
            ),
        })

    return {
        "documents": documents,
        "total": total,
    }


@router.get("/stats/summary")
async def get_documents_statistics(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    知识库统计（来自真实数据）：
    文档数、Chunk 数、处理状态分布、文件类型分布、最近上传。
    """
    all_documents = await list_documents(user_id=user_id)

    latest_tasks = await DocumentTaskRepository.list_latest_by_document_ids(
        db=db,
        user_id=user_id,
        document_ids=[
            item["document_id"]
            for item in all_documents
            if item.get("document_id")
        ],
    )

    status_counts = {
        "pending": 0,
        "processing": 0,
        "retrying": 0,
        "success": 0,
        "failure": 0,
        "unknown": 0,
    }

    file_type_counts: dict[str, int] = {}
    chunk_count = 0
    recent_uploads = []

    for item in all_documents:
        chunk_count += item.get("chunk_count") or 0

        file_type = get_file_type(item.get("file_name"))
        file_type_counts[file_type] = (
            file_type_counts.get(file_type, 0) + 1
        )

        task = latest_tasks.get(item.get("document_id"))
        task_status = task.status if task else "unknown"

        if task_status in status_counts:
            status_counts[task_status] += 1
        else:
            status_counts["unknown"] += 1

        recent_uploads.append({
            "document_id": item.get("document_id"),
            "file_name": item.get("file_name"),
            "file_type": file_type,
            "file_size": task.file_size if task else None,
            "version": item.get("version"),
            "status": task.status if task else None,
            "uploaded_at": task.created_at if task else None,
        })

    recent_uploads.sort(
        key=lambda item: str(item.get("uploaded_at") or ""),
        reverse=True,
    )

    return {
        "document_count": len(all_documents),
        "chunk_count": chunk_count,
        "status_counts": status_counts,
        "file_type_counts": file_type_counts,
        "recent_uploads": recent_uploads[:5],
        # 供前端在选择文件时做大小 / 类型预检
        "upload_limits": {
            "max_upload_size_mb": settings.max_upload_size_mb,
            "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
        },
    }


@router.get("/{document_id}")
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """获取文档详情（含原始文件可用情况）。"""
    document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    files = await list_document_files(
        db=db,
        document_id=document_id,
        user_id=user_id,
    )

    current_version = document.get("version")

    current_file = next(
        (item for item in files if item.version == current_version),
        None,
    )

    return {
        **document,
        "original_file": (
            {
                "version": current_file.version,
                "file_name": current_file.file_name,
                "file_size": current_file.file_size,
            }
            if current_file
            else None
        ),
        "available_original_versions": sorted(
            {item.version for item in files},
            reverse=True,
        ),
    }


@router.get("/{document_id}/file")
async def get_document_original_file(
    document_id: str,
    version: int | None = Query(default=None, ge=1),
    download: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    读取文档原始文件（用于「打开原文」）。

    - 未指定 version 时返回最新保留的版本文件。
    - download=false 以内联方式返回，true 以附件方式下载。
    - 文件未保留或已被清理时返回 404，并给出可操作的原因。
    """

    document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    record = await get_document_file(
        db=db,
        document_id=document_id,
        user_id=user_id,
        version=version,
    )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "该版本未保留原始文件。"
                "历史文档在上传时未启用文件保留，重新上传即可支持打开原文。"
            ),
        )

    path = resolve_storage_path(record.storage_path)

    if path is None or not path.is_file():
        # 记录存在但文件被外部删除：顺手清理脏记录
        await delete_document_files(
            db=db,
            document_id=document_id,
            user_id=user_id,
            version=record.version,
            delete_physical=False,
        )

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="原始文件已被清理，无法打开。",
        )

    media_type = (
        mimetypes.guess_type(record.file_name)[0]
        or "application/octet-stream"
    )

    return FileResponse(
        path=str(path),
        media_type=media_type,
        filename=record.file_name,
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("/{document_id}/chunks")
async def get_document_chunks(
    document_id: str,
    version: int | None = None,
    user_id: str = Depends(get_current_user),
):
    """
    获取指定文档指定版本的 Chunk 列表。

    每个 Chunk 带 chunk_id 与原文定位信息
    （page_number / paragraph_index / char_start / char_end）。
    旧数据可能缺少定位字段，此时对应字段为 null。
    未指定 version 时返回当前最新版本。
    """
    document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    target_version = (
        version if version is not None else document.get("version")
    )

    if target_version is None or target_version <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="版本号必须大于 0",
        )

    raw_chunks = await get_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=target_version,
    )

    chunks = []

    for item in raw_chunks:
        metadata = item.get("langchain_metadata") or {}

        # exact：来自原始切分；reconstructed：由 Chunk 重建文本估算
        if metadata.get("char_start") is None:
            position_accuracy = None
        else:
            position_accuracy = (
                metadata.get("position_accuracy") or "exact"
            )

        chunks.append({
            "chunk_id": item.get("chunk_id"),
            "chunk_index": metadata.get("chunk_index"),
            "content": item.get("content"),
            "document_id": metadata.get("document_id"),
            "version": metadata.get("version"),
            "file_name": metadata.get("source"),
            "page_number": metadata.get("page_number"),
            "paragraph_index": metadata.get("paragraph_index"),
            "char_start": metadata.get("char_start"),
            "char_end": metadata.get("char_end"),
            "section_path": metadata.get("section_path"),
            "content_type": metadata.get("content_type"),
            "position_accuracy": position_accuracy,
        })

    return {
        "document_id": document_id,
        "version": target_version,
        "total": len(chunks),
        "chunks": chunks,
    }


@router.post("/{document_id}/metadata/backfill")
async def backfill_document_positions(
    document_id: str,
    version: int | None = Query(default=None, ge=1),
    all_versions: bool = Query(default=False),
    dry_run: bool = Query(default=False),
    user_id: str = Depends(get_current_user),
):
    """
    回填历史文档的定位元数据。

    早期入库的文档缺少 char_start / char_end / paragraph_index，
    该接口会用 Chunk 文本重建连续文本并推导这些字段。
    只补齐缺失值，不覆盖已有精确值，可重复调用。
    """

    from app.ingestion.metadata_backfill import (
        backfill_document_all_versions,
        backfill_document_metadata,
    )

    if all_versions:
        result = await backfill_document_all_versions(
            document_id=document_id,
            user_id=user_id,
            dry_run=dry_run,
        )
    else:
        result = await backfill_document_metadata(
            document_id=document_id,
            user_id=user_id,
            version=version,
            dry_run=dry_run,
        )

    if result.get("status") == "not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    return result


@router.get("/{document_id}/versions")
async def get_document_versions(
    document_id: str,
    user_id: str = Depends(get_current_user),
):
    """获取文档的历史版本列表。"""
    document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    versions = await list_document_versions(
        document_id=document_id,
        user_id=user_id,
    )

    return {
        "document_id": document_id,
        "current_version": document.get("version"),
        "versions": versions,
    }


@router.delete("/{document_id}")
async def remove_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """删除文档及其向量数据、原始文件。"""
    deleted_count = await delete_document(
        document_id=document_id,
        user_id=user_id,
    )

    if deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    removed_files = await delete_document_files(
        db=db,
        document_id=document_id,
        user_id=user_id,
    )

    return {
        "message": "文档删除成功",
        "document_id": document_id,
        "deleted_chunks": deleted_count,
        "deleted_files": removed_files,
    }


@router.post("/{document_id}/update")
async def update_existing_document(
    document_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    上传新版本更新已有文档。

    更新成功后保留该版本的原始文件，使新版本同样支持「打开原文」。
    仅当文件未被登记（重复内容 / 失败）时才删除临时文件。
    """

    original_filename, max_bytes = validate_upload(file)

    file_path = await save_upload_file(file, max_bytes=max_bytes)

    registered = False

    try:
        result = await update_document(
            file_path=file_path,
            document_id=document_id,
            user_id=user_id,
            file_name=original_filename,
        )

        result_status = result.get("status")

        if result_status == "not_found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文档不存在",
            )

        if result_status == "unchanged":
            return result

        if result_status == "cleanup_failed":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="文档更新后清理旧版本失败，请检查文档状态",
            )

        version = result.get("version")

        if settings.keep_original_file and isinstance(version, int):
            try:
                document = await get_document_by_id(
                    document_id=document_id,
                    user_id=user_id,
                )

                if document:
                    await register_document_file(
                        db=db,
                        document_id=document_id,
                        user_id=user_id,
                        version=version,
                        file_name=original_filename,
                        storage_path=file_path,
                        file_size=Path(file_path).stat().st_size,
                    )

                    registered = True
            except Exception:
                # 登记失败不应让已完成的新版本变成失败响应
                logger.exception(
                    "新版本原始文件登记失败 | document_id=%s | version=%s",
                    document_id,
                    version,
                )

                try:
                    await db.rollback()
                except Exception:
                    logger.exception("回滚原始文件登记事务失败")

        return result

    except HTTPException:
        raise

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    finally:
        if not registered:
            Path(file_path).unlink(missing_ok=True)


@router.post("/{document_id}/rollback")
async def rollback_existing_document(
    document_id: str,
    target_version: int,
    user_id: str = Depends(get_current_user),
):
    """回滚文档版本。"""
    if target_version <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="版本号必须大于 0",
        )

    result = await rollback_document(
        document_id=document_id,
        user_id=user_id,
        target_version=target_version,
    )

    result_status = result.get("status")

    if result_status == "not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档不存在",
        )

    if result_status == "version_not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="目标版本不存在",
        )

    return result


@router.delete("/{document_id}/versions/{version}")
async def remove_document_version(
    document_id: str,
    version: int,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """删除指定文档版本（含该版本保留的原始文件）。"""
    if version <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="版本号必须大于 0",
        )

    deleted_count = await delete_document_version(
        document_id=document_id,
        user_id=user_id,
        version=version,
    )

    if deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="文档版本不存在",
        )

    removed_files = await delete_document_files(
        db=db,
        document_id=document_id,
        user_id=user_id,
        version=version,
    )

    return {
        "message": "文档版本删除成功",
        "document_id": document_id,
        "version": version,
        "deleted_chunks": deleted_count,
        "deleted_files": removed_files,
    }
