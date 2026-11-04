from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # JWT
    jwt_secret_key: str = Field(min_length=32)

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
    max_upload_size_mb: int = 20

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


settings = Settings()