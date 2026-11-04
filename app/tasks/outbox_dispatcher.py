
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select

from app.database.session import AsyncSessionLocal
from app.models.document_task import DocumentTask
from app.models.task_outbox import TaskOutbox
from app.tasks.document_tasks import process_document


logger = logging.getLogger(__name__)

BATCH_SIZE = 20
POLL_INTERVAL = 3

PUBLISHED_TIMEOUT_SECONDS = 600
RETRYING_TIMEOUT_SECONDS = 600


def utc_now():
    return datetime.now(timezone.utc)


def normalize_datetime(value):
    if value is None:
        return None

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


async def dispatch_pending_messages() -> int:
    now = utc_now()

    published_timeout = now - timedelta(
        seconds=PUBLISHED_TIMEOUT_SECONDS
    )

    retrying_timeout = now - timedelta(
        seconds=RETRYING_TIMEOUT_SECONDS
    )

    async with AsyncSessionLocal() as db:
        async with db.begin():

            # 需要扫描的消息：
            # 1. pending
            # 2. published 超时
            # 3. 对应任务已经 success 或 failure
            should_scan = or_(
                TaskOutbox.status == "pending",

                and_(
                    TaskOutbox.status == "published",
                    or_(
                        TaskOutbox.published_at.is_(None),
                        TaskOutbox.published_at <= published_timeout,
                    ),
                ),

                and_(
                    TaskOutbox.status == "published",
                    DocumentTask.status.in_(
                        ["success", "failure"]
                    ),
                ),
            )

            result = await db.execute(
                select(TaskOutbox, DocumentTask)
                .join(
                    DocumentTask,
                    TaskOutbox.task_id == DocumentTask.task_id,
                )
                .where(should_scan)
                .order_by(TaskOutbox.created_at.asc())
                .limit(BATCH_SIZE)
                .with_for_update(
                    of=TaskOutbox,
                    skip_locked=True,
                )
            )

            messages = result.all()
            published_count = 0

            for message, task in messages:

                # 任务已经成功
                if task.status == "success":
                    message.status = "completed"
                    message.updated_at = now
                    message.last_error = None

                    logger.info(
                        "Outbox 已同步成功状态 | task_id=%s",
                        task.task_id,
                    )
                    continue

                # 任务已经最终失败
                if task.status == "failure":
                    message.status = "failed"
                    message.updated_at = now

                    logger.warning(
                        "Outbox 已同步失败状态 | task_id=%s",
                        task.task_id,
                    )
                    continue

                # 当前 Worker 仍持有有效租约，不重复投递
                if task.status == "processing":
                    lease_expiry = normalize_datetime(
                        task.lease_expires_at
                    )

                    if lease_expiry and lease_expiry > now:
                        continue

                # Celery 正在等待下一次重试时，不抢先投递
                if task.status == "retrying":
                    task_updated_at = normalize_datetime(
                        task.updated_at
                    )

                    if (
                        task_updated_at
                        and task_updated_at > retrying_timeout
                    ):
                        continue

                if task.status not in (
                    "pending",
                    "retrying",
                    "processing",
                ):
                    continue

                message.attempts += 1

                try:
                    process_document.apply_async(
                        kwargs={
                            "file_path": message.file_path,
                            "user_id": message.user_id,
                        },
                        task_id=message.task_id,
                    )

                    message.status = "published"
                    message.published_at = now
                    message.updated_at = now
                    message.last_error = None

                    published_count += 1

                    logger.info(
                        "Outbox 消息投递成功 | "
                        "task_id=%s | attempts=%s",
                        message.task_id,
                        message.attempts,
                    )

                except Exception as exc:
                    message.status = "pending"
                    message.last_error = str(exc)[:4000]
                    message.updated_at = now

                    logger.exception(
                        "Outbox 消息投递失败 | task_id=%s",
                        message.task_id,
                    )

            return published_count


async def main():
    logger.info("KnowledgeMate Outbox Dispatcher 启动")

    while True:
        try:
            count = await dispatch_pending_messages()

            if count:
                logger.info(
                    "本轮成功投递 %s 条任务消息",
                    count,
                )

        except asyncio.CancelledError:
            logger.info("Outbox Dispatcher 正在停止")
            raise

        except Exception:
            logger.exception(
                "Outbox Dispatcher 执行异常"
            )

        await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s %(levelname)s "
            "%(name)s %(message)s"
        ),
    )

    asyncio.run(main())
