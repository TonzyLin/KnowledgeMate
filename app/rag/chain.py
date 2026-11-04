
import logging
import re
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.config.settings import settings
from app.rag.retriever import retrieve_documents, _deduplicate_documents
from app.rag.reranker import rerank_documents
from app.rag.query_rewriter import rewrite_query
from app.rag.prompt_builder import (
    build_rag_prompt,
    normalize_retrieved_documents,
    select_documents_within_budget,
)


logger = logging.getLogger(__name__)


# 引用编号匹配：[1]、[12] 等
_CITATION_PATTERN = re.compile(r"\[(\d{1,3})\]")

# 无法回答时的确定性回复（不调用大模型）
NO_EVIDENCE_ANSWER = (
    "知识库中未检索到与当前问题相关的内容。\n\n"
    "建议：确认相关文档已上传并处理完成，或换一种更具体的表述重新提问。"
)


logger = logging.getLogger(__name__)


# ============================================================
# 参数验证
# ============================================================

def _validate_parameters(
    query: str,
    user_id: str,
    min_similarity: float,
) -> None:
    """验证 RAG 请求参数。"""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("用户问题不能为空")

    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("user_id 不能为空")

    if (
        not isinstance(min_similarity, (int, float))
        or isinstance(min_similarity, bool)
        or not 0 <= min_similarity <= 1
    ):
        raise ValueError("min_similarity 必须是 0 到 1 之间的数值")


def _validate_conversation_history(
    conversation_history: list[dict] | None,
) -> None:
    """验证历史对话格式。"""

    if conversation_history is None:
        return

    if not isinstance(conversation_history, list):
        raise TypeError("conversation_history 必须是 list")

    for message in conversation_history:
        if not isinstance(message, dict):
            raise TypeError("历史对话中的每条消息必须是 dict")

        role = message.get("role")
        content = message.get("content")

        if role not in ("user", "assistant"):
            raise ValueError("历史对话 role 只能是 user 或 assistant")

        if not isinstance(content, str):
            raise TypeError("历史对话 content 必须是字符串")


# ============================================================
# 引用校验
# ============================================================


def _sanitize_citations(
    answer: str,
    citation_count: int,
) -> tuple[str, list[int]]:
    """
    移除回答中不存在对应来源的引用编号。

    规则：
    - [0] 永远非法。
    - 大于来源数量的编号（且小于 100）视为编造。
    - 形如 [2024] 的长数字不当作引用处理，避免误删正文。

    返回：
        (清洗后的回答, 被移除的非法编号列表)
    """

    if not isinstance(answer, str) or not answer:
        return answer, []

    invalid: list[int] = []

    def _replace(match: re.Match) -> str:
        number = int(match.group(1))

        if 1 <= number <= citation_count:
            return match.group(0)

        # 只清理明显属于引用区间的编号，避免误删 [2024] 这类正文
        if number == 0 or number < 100:
            invalid.append(number)
            return ""

        return match.group(0)

    cleaned = _CITATION_PATTERN.sub(_replace, answer)

    return cleaned, sorted(set(invalid))


def _build_retrieval_stats() -> dict:
    """初始化检索统计容器。"""

    return {
        "candidate_k": None,
        "vector_candidates": 0,
        "keyword_candidates": 0,
        "fused_candidates": 0,
        "dedup_removed": 0,
        "retrieved_count": 0,
        "reranked_count": 0,
        "context_count": 0,
        "final_top_n": None,
        "retrieve_top_k": None,
        "rerank_failed": False,
        "min_similarity": None,
        "retrieval_elapsed_ms": None,
        "retrieval_query": None,
        "query_rewrite_applied": False,
    }


# ============================================================
# 来源信息构建
# ============================================================


def _build_sources(
    retrieved_documents: list[dict],
) -> list[dict]:
    """
    将检索结果转换为 API 可返回的来源信息。
    引用编号必须与 Prompt 中的引用编号一致。
    """

    normalized_documents = normalize_retrieved_documents(
        retrieved_documents
    )

    sources = []

    for document in normalized_documents:
        metadata = document.get("metadata") or {}

        sources.append({
            "citation_id": document["citation_id"],
            "citation": document["citation"],
            "chunk_id": document.get("id"),
            "document_id": metadata.get("document_id"),
            "version": metadata.get("version"),
            "file_name": (
                metadata.get("file_name")
                or metadata.get("filename")
                or metadata.get("source")
            ),
            "content": document.get("content"),
            "similarity": document.get("similarity"),
            "keyword_score": document.get("keyword_score"),
            "hybrid_score": document.get("hybrid_score"),
            "rerank_score": document.get("rerank_score"),
            "rerank_rank": document.get("rerank_rank"),
            "chunk_index": metadata.get("chunk_index"),
            "page_number": metadata.get("page_number"),
            "paragraph_index": metadata.get("paragraph_index"),
            "char_start": metadata.get("char_start"),
            "char_end": metadata.get("char_end"),
            "section_path": metadata.get("section_path"),
        })

    return sources



# ============================================================
# 核心检索与 Prompt 构建
# ============================================================

async def _retrieve_and_build_prompt(
    query: str,
    user_id: str,
    top_k: int | None,
    min_similarity: float,
    conversation_history: list[dict] | None = None,
) -> dict:
    """
    RAG 核心流程：

    1. 验证请求参数
    2. 可选查询改写（仅在多轮且存在指代时执行）
    3. 混合检索（记录候选数量与耗时）
    4. Reranker 重排序（失败时按配置降级为混合检索顺序）
    5. 去除重复片段
    6. 上下文预算控制
    7. 统一引用编号
    8. 构建 Prompt

    返回：
        {
            "prompt": str,
            "documents": list[dict],   # 已编号、已限额的最终片段
            "query": str,              # 原始问题
            "search_query": str,       # 实际检索用问题
            "query_rewrite": dict,
            "retrieval_stats": dict,
        }
    """

    # 参数验证
    _validate_parameters(
        query=query,
        user_id=user_id,
        min_similarity=min_similarity,
    )

    _validate_conversation_history(conversation_history)

    original_query = query.strip()

    stats = _build_retrieval_stats()
    stats["min_similarity"] = float(min_similarity)

    # 最终进入上下文的片段数量
    final_top_n = top_k

    if (
        not isinstance(final_top_n, int)
        or isinstance(final_top_n, bool)
        or final_top_n <= 0
    ):
        final_top_n = settings.retriever_top_k

    # 检索阶段扩大候选池，让重排真正有可挑选的余地；
    # 否则「检索 top_k -> 重排 top_k」只是对同一批结果换序。
    retrieve_top_k = min(max(final_top_n * 2, final_top_n + 4), 50)

    stats["final_top_n"] = final_top_n
    stats["retrieve_top_k"] = retrieve_top_k

    # 第一阶段：查询改写（可选，失败自动回退）
    rewrite_info = await rewrite_query(
        query=original_query,
        conversation_history=conversation_history,
    )

    search_query = rewrite_info.get("rewritten_query") or original_query
    search_query = search_query.strip()

    stats["retrieval_query"] = search_query
    stats["query_rewrite_applied"] = bool(
        rewrite_info.get("rewrite_applied")
    )

    # 第二阶段：混合检索
    retrieved_documents = await retrieve_documents(
        query=search_query,
        user_id=user_id,
        top_k=retrieve_top_k,
        min_similarity=min_similarity,
        stats=stats,
    )

    stats["retrieved_count"] = len(retrieved_documents)

    # 第三阶段：Reranker 重排序（失败可降级）
    reranked_documents: list[dict] = []

    if retrieved_documents:
        rerank_top_n = min(final_top_n, len(retrieved_documents))

        try:
            reranked_documents = await rerank_documents(
                query=search_query,
                documents=retrieved_documents,
                top_n=rerank_top_n,
            )

        except Exception:
            if not getattr(settings, "rerank_fallback_enabled", True):
                raise

            logger.exception(
                "Reranker 失败，降级为混合检索顺序（user=%s）",
                user_id,
            )

            stats["rerank_failed"] = True
            reranked_documents = retrieved_documents[:rerank_top_n]

    stats["reranked_count"] = len(reranked_documents)

    # 第四阶段：去除重复片段
    if reranked_documents:
        dedup_prefix = getattr(
            settings,
            "retrieval_dedup_prefix_chars",
            120,
        )

        if not isinstance(dedup_prefix, int) or dedup_prefix <= 0:
            dedup_prefix = 120

        reranked_documents, dedup_removed = _deduplicate_documents(
            reranked_documents,
            dedup_prefix,
        )

        stats["dedup_removed"] += dedup_removed

    # 第五阶段：上下文预算控制（先限额，再编号，保证一一对应）
    reranked_documents = select_documents_within_budget(
        reranked_documents,
    )

    # 第六阶段：统一过滤和引用编号
    reranked_documents = normalize_retrieved_documents(
        reranked_documents
    )

    stats["context_count"] = len(reranked_documents)

    # 第七阶段：构建 Prompt
    prompt = build_rag_prompt(
        query=original_query,
        retrieved_documents=reranked_documents,
        conversation_history=conversation_history,
    )

    logger.info(
        "rag prepared: user=%s rewrite=%s rewrite_applied=%s "
        "retrieved=%s reranked=%s context=%s rerank_failed=%s",
        user_id,
        rewrite_info.get("rewrite_applied"),
        stats["query_rewrite_applied"],
        stats["retrieved_count"],
        stats["reranked_count"],
        stats["context_count"],
        stats["rerank_failed"],
    )

    return {
        "prompt": prompt,
        "documents": reranked_documents,
        "query": original_query,
        "search_query": search_query,
        "query_rewrite": rewrite_info,
        "retrieval_stats": stats,
    }


# ============================================================
# 普通 RAG 问答
# ============================================================

async def generate_answer(
    query: str,
    user_id: str,
    top_k: int | None = None,
    min_similarity: float = 0.35,
    conversation_history: list[dict] | None = None,
) -> dict:
    """
    执行完整 RAG 问答。

    返回：
        success:
            {
                "status": "success",
                "query": "...",
                "answer": "...",
                "retrieved_count": 5,
                "sources": [...]
            }

        error:
            {
                "status": "error",
                "error": {
                    "code": "...",
                    "message": "..."
                }
            }
    """

    client = None
    prepared: dict = {}
    retrieved_documents: list[dict] = []

    try:
        # 检索、重排序、上下文构建
        prepared = await _retrieve_and_build_prompt(
            query=query,
            user_id=user_id,
            top_k=top_k,
            min_similarity=min_similarity,
            conversation_history=conversation_history,
        )

        prompt = prepared["prompt"]
        retrieved_documents = prepared["documents"]
        stats = prepared["retrieval_stats"]
        rewrite_info = prepared["query_rewrite"]

        sources = _build_sources(retrieved_documents)

        # 无检索结果时确定性拒答：不调用大模型，避免用无依据内容填充回答
        if not retrieved_documents and getattr(
            settings,
            "refuse_when_no_evidence",
            True,
        ):
            logger.info(
                "RAG 无检索结果，返回确定性拒答（user=%s）",
                user_id,
            )

            return {
                "status": "success",
                "query": query.strip(),
                "answer": NO_EVIDENCE_ANSWER,
                "retrieved_count": 0,
                "sources": [],
                "min_similarity": min_similarity,
                "grounded": False,
                "no_evidence": True,
                "invalid_citations": [],
                "query_rewrite": rewrite_info,
                "retrieval_stats": stats,
            }

        # 初始化模型客户端
        client = AsyncOpenAI(
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
            timeout=settings.model_timeout,
            max_retries=settings.model_max_retries,
        )

        # 调用大语言模型
        response = await client.chat.completions.create(
            model=settings.chat_model,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            temperature=0.3,
        )

        raw_answer = response.choices[0].message.content

        if not raw_answer or not raw_answer.strip():
            raise RuntimeError("模型未返回有效回答")

        # 移除编造的引用编号（来源之外的编号）
        answer, invalid_citations = _sanitize_citations(
            raw_answer.strip(),
            len(retrieved_documents),
        )

        if not answer.strip():
            # 极端情况下清洗后为空，保留原文避免丢回答
            answer = raw_answer.strip()

        if invalid_citations:
            logger.warning(
                "回答包含非法引用编号已清理: user=%s invalid=%s",
                user_id,
                invalid_citations,
            )

        return {
            "status": "success",
            "query": query.strip(),
            "answer": answer,
            "retrieved_count": len(retrieved_documents),
            "sources": sources,
            "min_similarity": min_similarity,
            "grounded": True,
            "no_evidence": False,
            "invalid_citations": invalid_citations,
            "query_rewrite": rewrite_info,
            "retrieval_stats": stats,
        }

    except ValueError as exc:
        logger.warning("RAG 参数错误: %s", exc)

        return {
            "status": "error",
            "error": {
                "code": "INVALID_ARGUMENT",
                "message": str(exc),
            },
            "query": query.strip() if isinstance(query, str) else query,
            "retrieved_count": len(retrieved_documents),
            "sources": _build_sources(retrieved_documents),
        }

    except TypeError as exc:
        logger.warning("RAG 参数类型错误: %s", exc)

        return {
            "status": "error",
            "error": {
                "code": "INVALID_ARGUMENT_TYPE",
                "message": str(exc),
            },
            "query": query.strip() if isinstance(query, str) else query,
            "retrieved_count": len(retrieved_documents),
            "sources": _build_sources(retrieved_documents),
        }

    except Exception:
        logger.exception("RAG 问答执行失败")

        return {
            "status": "error",
            "error": {
                "code": "RAG_GENERATION_ERROR",
                "message": "知识库问答执行失败，请稍后重试",
            },
            "query": query.strip() if isinstance(query, str) else query,
            "retrieved_count": len(retrieved_documents),
            "sources": _build_sources(retrieved_documents),
        }

    finally:
        if client is not None:
            await client.close()


# ============================================================
# 流式 RAG 问答
# ============================================================

async def stream_answer(
    query: str,
    user_id: str,
    top_k: int | None = None,
    min_similarity: float = 0.35,
    conversation_history: list[dict] | None = None,
) -> AsyncIterator[dict]:
    """
    流式执行 RAG 问答。

    事件类型：

    token:
        {"type": "token", "content": "..."}

    done:
        {
            "type": "done",
            "status": "success",
            "query": "...",
            "answer": "...",
            "retrieved_count": 5,
            "sources": [...]
        }

    error:
        {
            "type": "error",
            "error": {
                "code": "...",
                "message": "..."
            },
            "partial_answer": "..."
        }
    """

    client = None
    prepared: dict = {}
    retrieved_documents: list[dict] = []
    answer_parts = []

    try:
        # 检索、重排序、上下文构建
        prepared = await _retrieve_and_build_prompt(
            query=query,
            user_id=user_id,
            top_k=top_k,
            min_similarity=min_similarity,
            conversation_history=conversation_history,
        )

        prompt = prepared["prompt"]
        retrieved_documents = prepared["documents"]
        stats = prepared["retrieval_stats"]
        rewrite_info = prepared["query_rewrite"]

        sources = _build_sources(retrieved_documents)

        # 无检索结果时确定性拒答：不调用大模型
        if not retrieved_documents and getattr(
            settings,
            "refuse_when_no_evidence",
            True,
        ):
            logger.info(
                "流式 RAG 无检索结果，返回确定性拒答（user=%s）",
                user_id,
            )

            yield {
                "type": "token",
                "content": NO_EVIDENCE_ANSWER,
            }

            yield {
                "type": "done",
                "status": "success",
                "query": query.strip(),
                "answer": NO_EVIDENCE_ANSWER,
                "retrieved_count": 0,
                "sources": [],
                "min_similarity": min_similarity,
                "grounded": False,
                "no_evidence": True,
                "invalid_citations": [],
                "query_rewrite": rewrite_info,
                "retrieval_stats": stats,
            }

            return

        # 初始化模型客户端
        client = AsyncOpenAI(
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
            timeout=settings.model_timeout,
            max_retries=settings.model_max_retries,
        )

        # 请求模型流式输出
        stream = await client.chat.completions.create(
            model=settings.chat_model,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            temperature=0.3,
            stream=True,
        )

        async for chunk in stream:
            if not chunk.choices:
                continue

            content = chunk.choices[0].delta.content

            if not content:
                continue

            answer_parts.append(content)

            yield {
                "type": "token",
                "content": content,
            }

        answer = "".join(answer_parts).strip()

        if not answer:
            raise RuntimeError("模型未返回有效回答")

        # 流式文本已经逐字展示，无法中途回收；
        # 因此在这里生成「清洗后的完整答案」，
        # 由前端在 done 事件时用该答案覆盖已显示内容，
        # 从而保证最终看到的内容不含编造的引用编号。
        cleaned_answer, invalid_citations = _sanitize_citations(
            answer,
            len(retrieved_documents),
        )

        if not cleaned_answer.strip():
            # 极端情况：整段回答只有非法引用，保留原文避免清空内容
            cleaned_answer = answer

        if invalid_citations:
            logger.warning(
                "流式回答包含非法引用编号，已自动修正: user=%s invalid=%s",
                user_id,
                invalid_citations,
            )

        # 输出完成事件
        yield {
            "type": "done",
            "status": "success",
            "query": query.strip(),
            "answer": cleaned_answer,
            "answer_corrected": bool(invalid_citations),
            "raw_answer": answer if invalid_citations else None,
            "retrieved_count": len(retrieved_documents),
            "sources": sources,
            "min_similarity": min_similarity,
            "grounded": True,
            "no_evidence": False,
            "invalid_citations": invalid_citations,
            "query_rewrite": rewrite_info,
            "retrieval_stats": stats,
        }

    except ValueError as exc:
        logger.warning("流式 RAG 参数错误: %s", exc)

        yield {
            "type": "error",
            "error": {
                "code": "INVALID_ARGUMENT",
                "message": str(exc),
            },
            "partial_answer": "".join(answer_parts),
            "retrieved_count": len(retrieved_documents),
            "sources": _build_sources(retrieved_documents),
        }

    except TypeError as exc:
        logger.warning("流式 RAG 参数类型错误: %s", exc)

        yield {
            "type": "error",
            "error": {
                "code": "INVALID_ARGUMENT_TYPE",
                "message": str(exc),
            },
            "partial_answer": "".join(answer_parts),
            "retrieved_count": len(retrieved_documents),
            "sources": _build_sources(retrieved_documents),
        }

    except Exception:
        logger.exception("流式 RAG 问答执行失败")

        yield {
            "type": "error",
            "error": {
                "code": "RAG_STREAM_ERROR",
                "message": "流式知识库问答失败，请稍后重试",
            },
            "partial_answer": "".join(answer_parts),
            "retrieved_count": len(retrieved_documents),
            "sources": _build_sources(retrieved_documents),
        }

    finally:
        if client is not None:
            await client.close()
