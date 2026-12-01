
import logging
import math
import re
import time

from sqlalchemy import text

from app.config.settings import settings
from app.database.engine import get_engine, release_engine
from app.database.vector_store import embeddings


logger = logging.getLogger(__name__)


# RRF 常用平滑常数
RRF_K = 60

# 每路检索的候选数量（默认值，可被 settings 覆盖）
CANDIDATE_MULTIPLIER = 4

# 合并同一文档内高度重复片段时的前缀长度（默认值）
DEDUP_PREFIX_CHARS = 120


def _normalize_for_dedup(content: str, prefix_chars: int) -> str:
    """生成用于近似重复判断的归一化前缀。"""

    compact = re.sub(r"\s+", "", content or "")

    return compact[:prefix_chars]


def _deduplicate_documents(
    documents: list[dict],
    prefix_chars: int,
) -> tuple[list[dict], int]:
    """
    去除内容高度重复的知识片段。

    只比较归一化后的前缀：同一份文档中因切分产生的重叠片段、
    以及不同文档中的重复段落在前缀相同的情况下会被合并。

    保留顺序在前（混合得分更高）的那一条。
    """

    seen: set[str] = set()
    unique: list[dict] = []

    for document in documents:
        content = document.get("content")

        if not isinstance(content, str) or not content.strip():
            continue

        key = _normalize_for_dedup(content, prefix_chars)

        if not key:
            continue

        if key in seen:
            continue

        seen.add(key)
        unique.append(document)

    return unique, len(documents) - len(unique)


async def retrieve_documents(
    query: str,
    user_id: str,
    top_k: int | None = None,
    min_similarity: float = 0.35,
    stats: dict | None = None,
) -> list[dict]:
    """
    混合检索知识库。

    检索流程：
    1. 将问题转换为 Embedding。
    2. 执行 pgvector 语义检索。
    3. 执行 PostgreSQL 全文关键词检索。
    4. 使用 RRF 融合两路结果。
    5. 只检索指定用户的数据。
    6. 每份文档只检索最新版本。
    7. 去除内容高度重复的片段。
    8. 返回融合排序后的 Top K 结果。

    参数：
        stats: 可选的统计容器，若传入则填充候选数量、耗时等可解释信息。

    注意：
    PostgreSQL 全文检索是关键词检索，不等同于标准 BM25。
    """

    started_at = time.perf_counter()

    # 1. 参数校验
    if not query or not query.strip():
        raise ValueError("检索问题不能为空")

    if not user_id or not user_id.strip():
        raise ValueError("user_id 不能为空")

    query = query.strip()
    user_id = user_id.strip()

    if top_k is None:
        top_k = settings.retriever_top_k

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or top_k <= 0
    ):
        raise ValueError("top_k 必须是大于 0 的整数")

    if (
        not isinstance(min_similarity, (int, float))
        or isinstance(min_similarity, bool)
        or not math.isfinite(min_similarity)
        or not 0.0 <= min_similarity <= 1.0
    ):
        raise ValueError("min_similarity 必须在 0 到 1 之间")

    multiplier = getattr(
        settings,
        "retrieval_candidate_multiplier",
        CANDIDATE_MULTIPLIER,
    )

    if not isinstance(multiplier, int) or multiplier <= 0:
        multiplier = CANDIDATE_MULTIPLIER

    candidate_k = min(top_k * multiplier, 200)
    # SQL 层适度多取候选，避免过滤低相似度片段和去重后返回条数不足 top_k
    fetch_limit = min(max(top_k * 3, top_k + 8), 200)

    # 2. 生成查询向量
    query_embedding = await embeddings.aembed_query(query)

    if len(query_embedding) != settings.vector_dimension:
        raise ValueError(
            f"查询向量维度错误：期望 "
            f"{settings.vector_dimension}，实际 "
            f"{len(query_embedding)}"
        )

    if not all(math.isfinite(float(value)) for value in query_embedding):
        raise ValueError("查询向量包含非法数值")

    embedding_string = (
        "[" + ",".join(str(float(value)) for value in query_embedding) + "]"
    )

    # 3. 使用共享连接池，避免每次检索重复建连
    engine = get_engine()

    sql = text("""
        WITH current_documents AS (
            SELECT
                current_chunk.langchain_id,
                current_chunk.content,
                current_chunk.langchain_metadata,
                current_chunk.embedding
            FROM knowledge_documents AS current_chunk
            WHERE
                current_chunk.langchain_metadata ->> 'user_id' = :user_id

                AND NOT EXISTS (
                    SELECT 1
                    FROM knowledge_documents AS newer_chunk
                    WHERE
                        newer_chunk.langchain_metadata ->> 'document_id'
                        =
                        current_chunk.langchain_metadata ->> 'document_id'

                        AND newer_chunk.langchain_metadata ->> 'user_id'
                            = :user_id

                        AND COALESCE(
                            CASE
                                WHEN (
                                    newer_chunk.langchain_metadata ->> 'version'
                                ) ~ '^[0-9]+$'
                                THEN (
                                    newer_chunk.langchain_metadata ->> 'version'
                                )::INTEGER
                                ELSE NULL
                            END,
                            1
                        )
                        >
                        COALESCE(
                            CASE
                                WHEN (
                                    current_chunk.langchain_metadata ->> 'version'
                                ) ~ '^[0-9]+$'
                                THEN (
                                    current_chunk.langchain_metadata ->> 'version'
                                )::INTEGER
                                ELSE NULL
                            END,
                            1
                        )
                )
        ),

        vector_ranked AS (
            SELECT
                langchain_id,
                content,
                langchain_metadata,
                embedding <=> CAST(:query_embedding AS vector)
                    AS distance,
                ROW_NUMBER() OVER (
                    ORDER BY
                        embedding <=> CAST(:query_embedding AS vector) ASC
                ) AS rank
            FROM current_documents
            WHERE embedding IS NOT NULL
            ORDER BY distance ASC
            LIMIT :candidate_k
        ),

        keyword_ranked AS (
            SELECT
                langchain_id,
                content,
                langchain_metadata,
                ts_rank_cd(
                    to_tsvector('simple', COALESCE(content, '')),
                    plainto_tsquery('simple', :query)
                ) AS keyword_score,
                ROW_NUMBER() OVER (
                    ORDER BY
                        ts_rank_cd(
                            to_tsvector('simple', COALESCE(content, '')),
                            plainto_tsquery('simple', :query)
                        ) DESC
                ) AS rank
            FROM current_documents
            WHERE
                to_tsvector('simple', COALESCE(content, ''))
                @@ plainto_tsquery('simple', :query)
            ORDER BY keyword_score DESC
            LIMIT :candidate_k
        ),

        fused AS (
            SELECT
                langchain_id,
                MAX(content) AS content,

                -- JSON 类型不能使用 MAX() 聚合函数。
                -- ARRAY_AGG() 支持 JSON 类型，这里取一份 metadata。
                (ARRAY_AGG(langchain_metadata))[1] AS metadata,

                MAX(distance) AS distance,
                MAX(keyword_score) AS keyword_score,

                SUM(rrf_score) AS hybrid_score

            FROM (
                SELECT
                    langchain_id,
                    content,
                    langchain_metadata,
                    distance,
                    NULL::REAL AS keyword_score,
                    1.0 / (:rrf_k + rank) AS rrf_score
                FROM vector_ranked

                UNION ALL

                SELECT
                    langchain_id,
                    content,
                    langchain_metadata,
                    NULL::DOUBLE PRECISION AS distance,
                    keyword_score,
                    1.0 / (:rrf_k + rank) AS rrf_score
                FROM keyword_ranked
            ) AS candidates

            GROUP BY langchain_id
        )

        SELECT
            langchain_id,
            content,
            metadata,
            distance,
            keyword_score,
            hybrid_score,

            -- 两路候选数量，用于检索可解释性与耗时分析
            (SELECT COUNT(*) FROM vector_ranked)
                AS vector_candidate_count,
            (SELECT COUNT(*) FROM keyword_ranked)
                AS keyword_candidate_count

        FROM fused

        ORDER BY hybrid_score DESC

        LIMIT :fetch_limit
    """)

    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                sql,
                {
                    "user_id": user_id,
                    "query": query,
                    "query_embedding": embedding_string,
                    "candidate_k": candidate_k,
                    "fetch_limit": fetch_limit,
                    "rrf_k": RRF_K,
                },
            )

            rows = result.mappings().all()

            documents = []

            for row in rows:
                distance = row["distance"]

                similarity = None
                keyword_score = row.get("keyword_score")

                if distance is not None:
                    distance = float(distance)

                    if not math.isfinite(distance):
                        continue

                    similarity = 1.0 - distance

                    if not math.isfinite(similarity):
                        continue

                    # 对有向量结果的候选项执行相似度过滤
                    # 纯关键词命中的候选项仍然保留
                    if similarity < min_similarity:
                        if keyword_score is None:
                            continue

                raw_hybrid_score = row.get("hybrid_score")

                if raw_hybrid_score is None:
                    # 没有融合得分的行无法排序，直接跳过
                    continue

                hybrid_score = float(raw_hybrid_score)

                if not math.isfinite(hybrid_score):
                    continue

                documents.append({
                    "id": str(row["langchain_id"]),
                    "content": row["content"],
                    "metadata": row.get("metadata"),
                    "distance": distance,
                    "similarity": similarity,
                    "keyword_score": (
                        float(keyword_score)
                        if keyword_score is not None
                        else None
                    ),
                    "hybrid_score": hybrid_score,
                })

            # 去除内容高度重复的片段（保留排名更高的一条）
            dedup_prefix = getattr(
                settings,
                "retrieval_dedup_prefix_chars",
                DEDUP_PREFIX_CHARS,
            )

            if not isinstance(dedup_prefix, int) or dedup_prefix <= 0:
                dedup_prefix = DEDUP_PREFIX_CHARS

            documents, dedup_removed = _deduplicate_documents(
                documents,
                dedup_prefix,
            )

            documents = documents[:top_k]

            elapsed_ms = round(
                (time.perf_counter() - started_at) * 1000, 2
            )

            vector_candidate_count = (
                int(rows[0].get("vector_candidate_count") or 0)
                if rows
                else 0
            )
            keyword_candidate_count = (
                int(rows[0].get("keyword_candidate_count") or 0)
                if rows
                else 0
            )

            logger.info(
                "retrieval done: user=%s top_k=%s candidate_k=%s "
                "vector_candidates=%s keyword_candidates=%s "
                "fused=%s dedup_removed=%s returned=%s "
                "min_similarity=%s elapsed_ms=%s",
                user_id,
                top_k,
                candidate_k,
                vector_candidate_count,
                keyword_candidate_count,
                len(rows),
                dedup_removed,
                len(documents),
                min_similarity,
                elapsed_ms,
            )

            if stats is not None:
                stats.update({
                    "candidate_k": candidate_k,
                    "vector_candidates": vector_candidate_count,
                    "keyword_candidates": keyword_candidate_count,
                    "fused_candidates": len(rows),
                    "dedup_removed": dedup_removed,
                    "retrieved_count": len(documents),
                    "min_similarity": min_similarity,
                    "retrieval_elapsed_ms": elapsed_ms,
                })

            return documents

    finally:
        await release_engine(engine)
