from celery import Celery

from app.config.settings import settings

from celery.schedules import crontab

celery_app = Celery(
    "knowledgemate",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.document_tasks",
        # 清理任务由 beat 调度，必须显式注册，否则 Worker 收不到
        "app.tasks.cleanup_tasks",
    ],
)

celery_app.conf.update(
    # 任务序列化
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # 时区
    timezone="UTC",
    enable_utc=True,

    # 任务执行策略
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,

    # 任务结果保留时间：1 天
    result_expires=86400,

    # 避免任务无限重试
    task_reject_on_worker_lost=True,

    # Redis 可见性超时
    broker_transport_options={
        "visibility_timeout": 3600,
    },

    result_backend_transport_options={
        "visibility_timeout": 3600,
    },
)


celery_app.conf.beat_schedule = {
    **celery_app.conf.beat_schedule,

    "cleanup-upload-files-every-10-minutes": {
        "task": "app.tasks.cleanup_tasks.cleanup_upload_files",
        "schedule": crontab(minute="*/10"),
    },
}