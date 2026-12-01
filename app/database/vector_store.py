import logging

from langchain_postgres.v2.indexes import DistanceStrategy
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGEngine, PGVectorStore

from app.config.settings import settings

logger = logging.getLogger(__name__)


# 1. 初始化 Qwen Embedding 模型
#
# chunk_size 是「单次请求携带的文本条数」，不是文本长度。
# langchain 默认 1000，会把一份 PDF 的所有分块塞进一次请求，
# 而 DashScope 限制 batch size ≤ 20：
#   400 InternalError.Algo.InvalidParameter:
#   Value error, batch size is invalid, it should not be larger than 20.
# 设成 10 留出余量，避免大批量文档入库直接失败。
embeddings = OpenAIEmbeddings(
    model=settings.embedding_model,
    api_key=settings.dashscope_api_key,
    base_url=settings.dashscope_base_url,
    check_embedding_ctx_length=False,
    chunk_size=10,
    timeout=60,
    max_retries=2,
)


# 2. 创建 PGEngine
pg_engine = PGEngine.from_connection_string(
    url=settings.database_async_url
)


# 3. 初始化向量数据表
async def init_vector_table():
    await pg_engine.ainit_vectorstore_table(
        table_name="knowledge_documents",
        vector_size=settings.vector_dimension,
        schema_name="public",
        content_column="content",
        embedding_column="embedding",
        metadata_json_column="langchain_metadata",
        overwrite_existing=False,
    )

    logger.info("向量数据表初始化成功！")


# 4. 创建 PGVectorStore
#
# PGVectorStore.create() 每次调用都会重新构建实例；
# 生产环境长期运行在单事件循环上，进程内缓存单例即可避免重复创建。
_vector_store: PGVectorStore | None = None


async def get_vector_store() -> PGVectorStore:
    global _vector_store

    if _vector_store is None:
        _vector_store = await PGVectorStore.create(
            engine=pg_engine,
            embedding_service=embeddings,
            table_name="knowledge_documents",
            schema_name="public",
            content_column="content",
            embedding_column="embedding",
            distance_strategy=DistanceStrategy.COSINE_DISTANCE,
        )

    return _vector_store
