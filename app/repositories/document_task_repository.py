from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_task import DocumentTask


class DocumentTaskRepository:

    @staticmethod
    async def create(
        db: AsyncSession,
        task_id: str,
        user_id: str,
        file_name: str,
    ) -> DocumentTask:
        task = DocumentTask(
            task_id=task_id,
            user_id=user_id,
            file_name=file_name,
            status="pending",
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return task

    @staticmethod
    async def get_by_id(
        db: AsyncSession,
        task_id: str,
        user_id: str,
    ) -> DocumentTask | None:
        result = await db.execute(
            select(DocumentTask).where(
                DocumentTask.task_id == task_id,
                DocumentTask.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def update_status(
        db: AsyncSession,
        task_id: str,
        status: str,
        document_id: str | None = None,
        chunk_count: int | None = None,
        error_message: str | None = None,
    ) -> DocumentTask | None:
        result = await db.execute(
            select(DocumentTask).where(
                DocumentTask.task_id == task_id
            )
        )
        task = result.scalar_one_or_none()

        if task is None:
            return None

        now = datetime.now(timezone.utc)

        task.status = status
        task.updated_at = now

        if status == "processing" and task.started_at is None:
            task.started_at = now

        if status in ("success", "failure"):
            task.finished_at = now

        if document_id is not None:
            task.document_id = document_id

        if chunk_count is not None:
            task.chunk_count = chunk_count

        task.error_message = error_message

        await db.commit()
        await db.refresh(task)
        return task

    @staticmethod
    async def list_latest_by_document_ids(
        db: AsyncSession,
        user_id: str,
        document_ids: list[str],
    ) -> dict[str, DocumentTask]:
        """
        批量获取每个文档最新的一条任务记录。
        返回 {document_id: DocumentTask}。
        """
        if not document_ids:
            return {}

        result = await db.execute(
            select(DocumentTask)
            .where(
                DocumentTask.user_id == user_id,
                DocumentTask.document_id.in_(document_ids),
            )
            .order_by(DocumentTask.created_at.desc())
        )

        latest: dict[str, DocumentTask] = {}

        for task in result.scalars().all():
            if task.document_id and task.document_id not in latest:
                latest[task.document_id] = task

        return latest

    @staticmethod
    async def get_latest_by_document_id(
        db: AsyncSession,
        user_id: str,
        document_id: str,
    ) -> DocumentTask | None:
        """获取指定文档最新的一条任务记录。"""
        result = await db.execute(
            select(DocumentTask)
            .where(
                DocumentTask.user_id == user_id,
                DocumentTask.document_id == document_id,
            )
            .order_by(DocumentTask.created_at.desc())
            .limit(1)
        )

        return result.scalar_one_or_none()