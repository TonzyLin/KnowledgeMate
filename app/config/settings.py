from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# 明显不安全的密钥片段：生产环境命中即拒绝启动
_WEAK_SECRET_MARKERS = (
    "change",
    "changeme",
    "dev",
    "test",
    "example",
    "secret",
    "password",
    "123456",
)

_VALID_ENVS = {"development", "staging", "production", "test"}


class Settings(BaseSettings):

    # 运行环境：development / staging / production
    app_env: str = "development"

    # 允许跨域的前端地址，多个用英文逗号分隔
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    # PostgreSQL
    database_async_url: str
    database_sync_url: str

    # 连接池（§8.2）
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle: int = 1800
    db_pool_timeout: int = 30

    # JWT / 会话
    jwt_secret_key: str = Field(min_length=32)
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    refresh_cookie_name: str = "km_refresh"
    # None = 跟随运行环境（production 自动开启 Secure）
    refresh_cookie_secure: bool | None = None

    # 安全加固
    rate_limit_enabled: bool = True
    rate_limit_login_per_minute: int = 10
    rate_limit_register_per_minute: int = 5
    rate_limit_upload_per_minute: int = 30
    # 仅在部署于可信反向代理之后才开启，否则 X-Forwarded-For 可被伪造
    trust_proxy_headers: bool = False

    # DashScope
    dashscope_api_key: str
    dashscope_base_url: str = (
        "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )

    # LLM
    chat_model: str = "qwen3.8-max"
    embedding_model: str = "qwen3.7-text-embedding-flash"

    # 外部模型调用（§8.2）
    model_timeout: float = 60.0
    model_max_retries: int = 2

    # 上传限制（§8.3）
    max_upload_size_mb: int = 100

    # 原始文件保留策略
    # True：处理完成后保留原始文件，支持「打开原文」与按版本追溯
    # False：处理完成后立即清理（旧行为，节省磁盘但无法打开原文）
    keep_original_file: bool = True
    # 原始文件保留天数，<=0 表示永久保留（仅在 keep_original_file=True 时生效）
    original_file_retention_days: int = 0
    # 失败任务的上传文件保留天数，用于支持安全重试
    failed_upload_retention_days: int = 7

    # Embedding
    vector_dimension: int = 1024

    # RAG
    chunk_size: int = 800
    chunk_overlap: int = 120
    retriever_top_k: int = 4

    # 检索策略
    # 每路检索的候选数量 = top_k * multiplier（上限 200）
    retrieval_candidate_multiplier: int = 4
    # 向量相似度下限：低于该值的纯向量命中会被丢弃
    retrieval_min_similarity: float = 0.35
    # 相邻 Chunk 内容去重阈值（归一化后前缀相同的比例）
    retrieval_dedup_prefix_chars: int = 120

    # 查询改写（仅在多轮且存在指代时触发，避免多余模型调用）
    query_rewrite_enabled: bool = True
    query_rewrite_model: str | None = None
    query_rewrite_timeout: float = 20.0

    # 上下文构建
    # 单次送入模型的检索内容最大字符数（超出按重排顺序截断）
    max_context_chars: int = 12000
    # 检索结果为空时是否直接拒答（不调用大模型）
    refuse_when_no_evidence: bool = True

    # Reranker
    rerank_model: str = "qwen3.7-text-rerank"
    rerank_base_url: str | None = None
    rerank_top_n: int = 5
    # 重排失败时是否降级为混合检索顺序（否则整次问答失败）
    rerank_fallback_enabled: bool = True

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """把逗号分隔的配置解析为列表。"""

        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def cookie_secure(self) -> bool:
        """刷新令牌 Cookie 是否需要 Secure（生产强制开启）。"""

        if self.refresh_cookie_secure is not None:
            return self.refresh_cookie_secure

        return self.is_production

    @model_validator(mode="after")
    def validate_runtime_config(self) -> "Settings":
        """
        启动时集中校验配置，生产环境采用快速失败策略。

        校验只依赖配置本身，不做 IO，避免 import 期阻塞。
        """

        env = self.app_env.strip().lower()

        if env not in _VALID_ENVS:
            raise ValueError(
                f"APP_ENV 必须是 {sorted(_VALID_ENVS)} 之一，当前为 {env!r}"
            )

        if self.access_token_expire_minutes < 1:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES 必须大于 0")

        if self.refresh_token_expire_days < 1:
            raise ValueError("REFRESH_TOKEN_EXPIRE_DAYS 必须大于 0")

        origins = self.cors_origin_list

        if not origins:
            raise ValueError("CORS_ORIGINS 至少配置一个来源")

        if self.is_production:
            if "*" in origins:
                raise ValueError(
                    "生产环境禁止 CORS 通配来源，请配置真实前端域名"
                )

            if any(
                "localhost" in origin or "127.0.0.1" in origin
                for origin in origins
            ):
                raise ValueError(
                    "生产环境 CORS 不能指向 localhost / 127.0.0.1"
                )

            secret = self.jwt_secret_key.lower()

            if any(marker in secret for marker in _WEAK_SECRET_MARKERS):
                raise ValueError(
                    "生产环境 JWT_SECRET_KEY 疑似弱密钥/示例值，请更换为随机值"
                )

            if "change_this_password" in self.database_async_url:
                raise ValueError(
                    "生产环境仍在使用示例数据库密码，请更换 DATABASE_*_URL"
                )

            if not self.dashscope_api_key.strip():
                raise ValueError("生产环境必须配置 DASHSCOPE_API_KEY")

        return self


settings = Settings()