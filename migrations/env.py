from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from pgvector.sqlalchemy import Vector

from app.config.settings import settings
from app.database.base import Base

# 导入全部 ORM 模型，确保注册到 Base.metadata
from app.models import (
    User,
    Conversation,
    ChatMessage,
    DocumentTask,
    TaskOutbox,
    EvaluationDataset,
    EvaluationQuestion,
    EvaluationRelevanceLabel,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option(
    "sqlalchemy.url",
    settings.database_sync_url.replace("%", "%%"),
)

target_metadata = Base.metadata


def include_object(
    object,
    name,
    type_,
    reflected,
    compare_to,
):
    """
    忽略数据库中存在、但 ORM 尚未管理的表。
    防止 Alembic 自动迁移误删除现有业务表。
    """
    if type_ == "table" and reflected and compare_to is None:
        return False

    return True


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connect_args = {}

    # psycopg 在 localhost 解析异常时会无限等待，显式设置连接超时，
    # 避免 alembic 命令长时间挂起。
    if settings.database_sync_url.startswith("postgresql"):
        connect_args["connect_timeout"] = 10

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()