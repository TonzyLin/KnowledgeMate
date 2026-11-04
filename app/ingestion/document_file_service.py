"""
原始文件与文档版本的映射服务。

设计目的：
- 向量表只保存 Chunk，无法知道原始文件在哪里。
- 该模块维护 (document_id, version) → 磁盘文件的映射，
  从而让「打开原文」成为真实可用的功能。

安全约定：
- 只允许读写项目 storage 目录下的文件；
- 所有查询都必须带 user_id，避免越权。
"""

import logging
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_file import DocumentFile


logger = logging.getLogger(__name__)


# 项目根目录 / storage
PROJECT_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = (PROJECT_ROOT / "storage").resolve()


def resolve_storage_path(raw_path: str) -> Path | None:
    """
    把数据库中的路径解析为受信任的绝对路径。

    返回 None 表示路径不在 storage 目录内（视为非法，拒绝访问）。
    """

    if not raw_path:
        return None

    try:
        path = Path(raw_path).resolve()
    except (OSError, ValueError):
        return None

    try:
        path.relative_to(STORAGE_ROOT)
    except ValueError:
        logger.warning("拒绝访问 storage 目录之外的文件：%s", raw_path)
        return None

    return path


async def register_document_file(
    db: AsyncSession,
    *,
    document_id: str,
    user_id: str,
    version: int,
    file_name: str,
    storage_path: str,
    file_size: int | None = None,
) -> DocumentFile | None:
    """
    记录某个文档版本对应的原始文件。

    - 同版本已存在：覆盖为该次上传的文件（后上传的版本才是当前来源）。
    - 版本号非法（<=0）：直接跳过，避免写入无效映射。
    """

    if not document_id or not user_id:
        return None

    if not isinstance(version, int) or version <= 0:
        logger.warning(
            "跳过原始文件登记：版本号非法 document_id=%s version=%r",
            document_id,
            version,
        )
        return None

    resolved = resolve_storage_path(storage_path)

    if resolved is None:
        return None

    result = await db.execute(
        select(DocumentFile).where(
            DocumentFile.document_id == document_id,
            DocumentFile.version == version,
            DocumentFile.user_id == user_id,
        )
    )

    record = result.scalar_one_or_none()

    if record is None:
        record = DocumentFile(
            id=str(uuid.uuid4()),
            document_id=document_id,
            user_id=user_id,
            version=version,
            file_name=file_name,
            file_size=file_size,
            storage_path=str(resolved),
        )

        db.add(record)

    else:
        record.file_name = file_name
        record.file_size = file_size
        record.storage_path = str(resolved)

    await db.commit()
    await db.refresh(record)

    logger.info(
        "原始文件已登记 | document_id=%s | version=%s | file=%s",
        document_id,
        version,
        record.file_name,
    )

    return record


async def get_document_file(
    db: AsyncSession,
    *,
    document_id: str,
    user_id: str,
    version: int | None = None,
) -> DocumentFile | None:
    """
    查询文档原始文件记录。

    未指定 version 时返回最新版本。
    """

    statement = select(DocumentFile).where(
        DocumentFile.document_id == document_id,
        DocumentFile.user_id == user_id,
    )

    if version is None:
        statement = statement.order_by(
            DocumentFile.version.desc(),
        ).limit(1)
    else:
        statement = statement.where(
            DocumentFile.version == version,
        )

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def list_document_files(
    db: AsyncSession,
    *,
    document_id: str,
    user_id: str,
) -> list[DocumentFile]:
    """列出某文档保留的全部版本文件。"""

    result = await db.execute(
        select(DocumentFile)
        .where(
            DocumentFile.document_id == document_id,
            DocumentFile.user_id == user_id,
        )
        .order_by(DocumentFile.version.desc())
    )

    return list(result.scalars().all())


async def delete_document_files(
    db: AsyncSession,
    *,
    document_id: str,
    user_id: str,
    version: int | None = None,
    delete_physical: bool = True,
) -> int:
    """
    删除文档（或指定版本）的原始文件记录。

    返回删除的记录数。磁盘文件不存在时不影响数据库删除。
    """

    statement = select(DocumentFile).where(
        DocumentFile.document_id == document_id,
        DocumentFile.user_id == user_id,
    )

    if version is not None:
        statement = statement.where(
            DocumentFile.version == version,
        )

    result = await db.execute(statement)

    records = list(result.scalars().all())

    if not records:
        return 0

    if delete_physical:
        for record in records:
            path = resolve_storage_path(record.storage_path)

            if path is None:
                continue

            try:
                if path.is_file():
                    path.unlink()
            except OSError:
                logger.exception(
                    "原始文件删除失败 | document_id=%s | file=%s",
                    record.document_id,
                    path,
                )

    await db.execute(
        delete(DocumentFile).where(
            DocumentFile.id.in_([record.id for record in records])
        )
    )

    await db.commit()

    return len(records)


async def list_expired_document_files(
    db: AsyncSession,
    *,
    cutoff: datetime,
    batch_size: int = 200,
) -> list[DocumentFile]:
    """列出创建时间早于 cutoff 的原始文件记录。"""

    result = await db.execute(
        select(DocumentFile)
        .where(DocumentFile.created_at < cutoff)
        .order_by(DocumentFile.created_at.asc())
        .limit(batch_size)
    )

    return list(result.scalars().all())


async def has_document_file(
    db: AsyncSession,
    *,
    document_ids: list[str],
    user_id: str,
) -> set[str]:
    """
    批量判断哪些文档仍有可用的原始文件。

    用于列表页一次性判断，避免 N+1 查询。
    """

    if not document_ids:
        return set()

    result = await db.execute(
        select(DocumentFile.document_id)
        .where(
            DocumentFile.document_id.in_(document_ids),
            DocumentFile.user_id == user_id,
        )
        .distinct()
    )

    return {row[0] for row in result.all()}


async def prune_missing_files(db: AsyncSession) -> int:
    """
    清理磁盘上已不存在的文件记录（例如被手工删除）。

    返回被清理的记录数。
    """

    result = await db.execute(select(DocumentFile))

    records = list(result.scalars().all())

    missing_ids = []

    for record in records:
        path = resolve_storage_path(record.storage_path)

        if path is None or not path.is_file():
            missing_ids.append(record.id)

    if not missing_ids:
        return 0

    await db.execute(
        delete(DocumentFile).where(DocumentFile.id.in_(missing_ids))
    )

    await db.commit()

    return len(missing_ids)
