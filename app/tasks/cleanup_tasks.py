
import logging

from app.tasks.celery_app import celery_app
from app.tasks.worker_loop import run_in_worker_loop
from app.ingestion.upload_cleanup import cleanup_completed_uploads

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.tasks.cleanup_tasks.cleanup_upload_files",
)
def cleanup_upload_files():
    """
    定时清理已经完成处理的上传文件。
    """

    try:
        deleted_count = run_in_worker_loop(
            cleanup_completed_uploads(batch_size=100)
        )

        logger.info(
            "上传文件清理任务完成 | deleted_count=%s",
            deleted_count,
        )

        return {
            "status": "success",
            "deleted_count": deleted_count,
        }

    except Exception:
        logger.exception("上传文件定时清理失败")
        raise
