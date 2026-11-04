import logging
import math

import httpx

from app.config.settings import settings


logger = logging.getLogger(__name__)

RERANK_TIMEOUT = 60.0


async def rerank_documents(
    query: str,
    documents: list[dict],
    top_n: int = 5,
) -> list[dict]:

    """
    使用 Qwen3.7-text-rerank 对候选知识片段重新排序。
    """

    if not query or not query.strip():
        raise ValueError("Reranker 查询内容不能为空")

    if not isinstance(documents, list):
        raise ValueError("documents 必须是列表")

    if (
        not isinstance(top_n, int)
        or isinstance(top_n, bool)
        or top_n <= 0
    ):
        raise ValueError("top_n 必须是大于 0 的整数")

    if not documents:
        return []

    api_key = settings.dashscope_api_key
    endpoint = settings.rerank_base_url
    model = settings.rerank_model

    if not api_key:
        raise RuntimeError("未配置 DashScope API Key")

    if not endpoint:
        raise RuntimeError("未配置 RERANK_BASE_URL")

    endpoint = endpoint.strip().rstrip("/")

    # 保留原始文档，确保评分后可以还原完整 metadata
    valid_documents = []
    texts = []

    for document in documents:

        if not isinstance(document, dict):
            continue

        content = document.get("content")

        if not isinstance(content, str) or not content.strip():
            continue

        valid_documents.append(document)
        texts.append(content.strip())

    if not texts:
        return []

    # Qwen3.7-text-rerank 官方请求格式
    request_data = {
        "model": model,
        "input": {
            "query": query.strip(),
            "documents": texts,
        },
        "parameters": {
            "top_n": min(top_n, len(texts)),
        },
    }

    try:
        async with httpx.AsyncClient(
            timeout=RERANK_TIMEOUT
        ) as client:

            response = await client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=request_data,
            )

            response.raise_for_status()
            result = response.json()

    except httpx.HTTPStatusError as exc:

        logger.error(
            "Reranker HTTP 请求失败: status=%s, body=%s",
            exc.response.status_code,
            exc.response.text[:2000],
        )

        raise RuntimeError(
            f"Reranker API 请求失败，HTTP "
            f"{exc.response.status_code}"
        ) from exc

    except httpx.RequestError as exc:

        logger.exception("Reranker 网络请求失败")

        raise RuntimeError(
            f"Reranker 网络请求失败: {exc}"
        ) from exc

    # 兼容官方返回结构
    output = result.get("output", {})

    results = output.get("results")

    if results is None:
        results = result.get("results")

    if not isinstance(results, list):
        logger.error(
            "Reranker 返回结构异常: %s",
            result,
        )

        raise RuntimeError(
            "Reranker 返回结果格式不正确"
        )

    ranked_documents = []

    for item in results:

        if not isinstance(item, dict):
            continue

        index = item.get("index")

        score = item.get("relevance_score")

        if not isinstance(index, int) or isinstance(index, bool):
            continue

        if index < 0 or index >= len(valid_documents):
            continue

        try:
            score = float(score)
        except (TypeError, ValueError):
            continue

        if not math.isfinite(score):
            continue

        document = valid_documents[index]

        ranked_document = dict(document)

        ranked_document["rerank_score"] = score

        ranked_documents.append(ranked_document)

    # 根据相关性得分降序排列
    ranked_documents.sort(
        key=lambda item: item["rerank_score"],
        reverse=True,
    )

    # 重新生成排名
    for rank, document in enumerate(
        ranked_documents[:top_n],
        start=1,
    ):
        document["rerank_rank"] = rank

    return ranked_documents[:top_n]