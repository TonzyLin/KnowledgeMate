
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.security.dependencies import get_current_user
from app.models.document_task import DocumentTask
from app.models.task_outbox import TaskOutbox
from app.repositories.document_task_repository import (
    DocumentTaskRepository,
)


router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
)


STATUS_MESSAGES = {
    "pending": "任务等待执行",
    "processing": "正在处理文档",
    "retrying": "处理失败，准备重试",
    "success": "文档处理完成",
    "failure": "任务处理失败",
}


def normalize_datetime(value):
    """
    统一处理带时区和不带时区的 datetime。
    """
    if value is None:
        return None

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


# ============================================================
# 0. 获取当前用户的任务列表
# ============================================================

@router.get("")
async def list_tasks(
    task_status: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """获取当前用户的文档处理任务列表（按创建时间倒序）。"""
    conditions = [DocumentTask.user_id == user_id]

    if task_status:
        conditions.append(DocumentTask.status == task_status)

    total_result = await db.execute(
        select(func.count(DocumentTask.task_id)).where(*conditions)
    )
    total = total_result.scalar_one()

    result = await db.execute(
        select(DocumentTask)
        .where(*conditions)
        .order_by(DocumentTask.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    tasks = [
        {
            "task_id": task.task_id,
            "file_name": task.file_name,
            "status": task.status,
            "status_message": STATUS_MESSAGES.get(
                task.status,
                "未知任务状态",
            ),
            "document_id": task.document_id,
            "chunk_count": task.chunk_count,
            "file_size": task.file_size,
            "error_message": task.error_message,
            "created_at": task.created_at,
            "started_at": task.started_at,
            "finished_at": task.finished_at,
        }
        for task in result.scalars().all()
    ]

    return {"tasks": tasks, "total": total}


# ============================================================
# 1. 获取单个任务状态
# ============================================================

@router.get("/{task_id}")
async def get_task_status(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    获取当前用户指定文档任务的处理状态。
    """

    task = await DocumentTaskRepository.get_by_id(
        db=db,
        task_id=task_id,
        user_id=user_id,
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="任务不存在或无权访问",
        )

    now = datetime.now(timezone.utc)

    lease_expiry = normalize_datetime(
        task.lease_expires_at
    )

    lease_valid = (
        task.status == "processing"
        and lease_expiry is not None
        and lease_expiry > now
    )

    return {
        "task_id": task.task_id,
        "file_name": task.file_name,
        "status": task.status,
        "status_message": STATUS_MESSAGES.get(
            task.status,
            "未知任务状态",
        ),
        "document_id": task.document_id,
        "chunk_count": task.chunk_count,
        "error_message": task.error_message,
        "created_at": task.created_at,
        "started_at": task.started_at,
        "finished_at": task.finished_at,
        "updated_at": task.updated_at,
        "lease_expires_at": task.lease_expires_at,
        "lease_valid": lease_valid,
    }


# ============================================================
# 1.1 重试失败任务
# ============================================================

@router.post("/{task_id}/retry")
async def retry_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    重试最近一次失败的处理任务。

    - 仅允许 failure 状态；
    - 复用原 DocumentTask 与 TaskOutbox，不创建重复任务；
    - 原始文件已被清理时明确拒绝，要求重新上传。
    """
    result = await db.execute(
        select(DocumentTask)
        .where(
            DocumentTask.task_id == task_id,
            DocumentTask.user_id == user_id,
        )
        .with_for_update()
    )
    task = result.scalar_one_or_none()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="任务不存在或无权访问",
        )

    if task.status == "success":
        raise HTTPException(
            status_code=409,
            detail="任务已处理成功，无需重试",
        )

    if task.status in ("pending", "processing", "retrying"):
        raise HTTPException(
            status_code=409,
            detail="任务正在处理中，请勿重复提交",
        )

    if task.status != "failure":
        raise HTTPException(
            status_code=409,
            detail=f"当前任务状态不支持重试：{task.status}",
        )

    outbox_result = await db.execute(
        select(TaskOutbox)
        .where(TaskOutbox.task_id == task_id)
        .with_for_update()
    )
    outbox = outbox_result.scalar_one_or_none()

    if outbox is None:
        raise HTTPException(
            status_code=409,
            detail="任务投递记录缺失，无法重试",
        )

    if not Path(outbox.file_path).is_file():
        raise HTTPException(
            status_code=409,
            detail="原始文件已被清理，无法重试，请重新上传文档",
        )

    now = datetime.now(timezone.utc)

    task.status = "pending"
    task.error_message = None
    task.started_at = None
    task.finished_at = None
    task.lease_token = None
    task.lease_expires_at = None
    task.updated_at = now

    outbox.status = "pending"
    outbox.published_at = None
    outbox.last_error = None
    outbox.updated_at = now

    await db.commit()

    return {
        "status": "pending",
        "task_id": task_id,
        "document_id": task.document_id,
        "message": "已重新提交处理任务",
    }


# ============================================================
# 2. 获取当前用户任务统计
# ============================================================

@router.get("/stats/summary")
async def get_task_statistics(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    获取当前用户的文档任务统计。

    统计：
    - 总任务数
    - 等待中的任务
    - 正在处理的任务
    - 正在重试的任务
    - 成功任务
    - 失败任务
    - 成功率
    - 失败率
    """

    result = await db.execute(
        select(
            func.count(
                DocumentTask.task_id
            ).label("total"),

            func.count(
                case(
                    (DocumentTask.status == "pending", 1)
                )
            ).label("pending"),

            func.count(
                case(
                    (DocumentTask.status == "processing", 1)
                )
            ).label("processing"),

            func.count(
                case(
                    (DocumentTask.status == "retrying", 1)
                )
            ).label("retrying"),

            func.count(
                case(
                    (DocumentTask.status == "success", 1)
                )
            ).label("success"),

            func.count(
                case(
                    (DocumentTask.status == "failure", 1)
                )
            ).label("failure"),
        ).where(
            DocumentTask.user_id == user_id
        )
    )

    row = result.one()

    total = row.total or 0
    pending = row.pending or 0
    processing = row.processing or 0
    retrying = row.retrying or 0
    success = row.success or 0
    failure = row.failure or 0

    finished = success + failure

    success_rate = (
        round(success / finished * 100, 2)
        if finished > 0
        else 0
    )

    failure_rate = (
        round(failure / finished * 100, 2)
        if finished > 0
        else 0
    )

    return {
        "total": total,
        "pending": pending,
        "processing": processing,
        "retrying": retrying,
        "success": success,
        "failure": failure,
        "finished": finished,
        "success_rate": success_rate,
        "failure_rate": failure_rate,
    }
