import logging
import logging.config
import os
import sys

from app.core.request_context import request_id_var


class RequestIdFilter(logging.Filter):
    """
    为每条日志注入当前请求 ID（§8.1）。

    不在请求上下文中的日志（启动、定时任务）显示为 "-"。
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def setup_logging() -> None:
    """
    初始化项目日志配置。

    统一格式：时间 | 等级 | trace_id | logger | 消息
    便于按一次请求串起全部日志。
    """

    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,

        "filters": {
            "request_id": {
                "()": RequestIdFilter,
            },
        },

        "formatters": {
            "standard": {
                "format": (
                    "%(asctime)s | %(levelname)s | "
                    "%(request_id)s | %(name)s | %(message)s"
                ),
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },

        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": sys.stdout,
                "level": log_level,
                "formatter": "standard",
                "filters": ["request_id"],
            },
        },

        "root": {
            "level": log_level,
            "handlers": ["console"],
        },

        # 降低第三方库噪音，保留其错误信息
        "loggers": {
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
            "openai": {"level": "WARNING"},
            "sqlalchemy.engine": {"level": "WARNING"},
            "uvicorn.access": {"level": "WARNING"},
        },
    })
