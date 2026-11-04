import math


def _validate_k(k: int) -> None:
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k 必须是大于等于 1 的整数")


def _validate_inputs(
    retrieved_ids: list[str],
    relevance_grades: dict[str, int],
) -> None:
    if not isinstance(retrieved_ids, list):
        raise ValueError("retrieved_ids 必须是列表")

    if not isinstance(relevance_grades, dict):
        raise ValueError("relevance_grades 必须是字典")

    for chunk_id, grade in relevance_grades.items():
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("chunk_id 不能为空")

        if not isinstance(grade, int) or isinstance(grade, bool):
            raise ValueError("相关性等级必须是整数")

        if grade not in (0, 1, 2, 3):
            raise ValueError("相关性等级只能是 0、1、2、3")


def _is_relevant(
    chunk_id: str,
    relevance_grades: dict[str, int],
) -> bool:
    return relevance_grades.get(chunk_id, 0) > 0


def calculate_precision(
    retrieved_ids: list[str],
    relevance_grades: dict[str, int],
    k: int = 5,
) -> float:
    """
    Precision@K：
    前 K 个检索结果中相关结果所占比例。
    """
    _validate_k(k)
    _validate_inputs(retrieved_ids, relevance_grades)

    results = retrieved_ids[:k]

    if not results:
        return 0.0

    relevant_count = sum(
        1
        for chunk_id in results
        if _is_relevant(chunk_id, relevance_grades)
    )

    return relevant_count / k


def calculate_recall(
    retrieved_ids: list[str],
    relevance_grades: dict[str, int],
    k: int = 5,
) -> float:
    """
    Recall@K：
    前 K 个结果找回的相关 Chunk 占全部已标注相关 Chunk 的比例。
    """
    _validate_k(k)
    _validate_inputs(retrieved_ids, relevance_grades)

    total_relevant = sum(
        1
        for grade in relevance_grades.values()
        if grade > 0
    )

    if total_relevant == 0:
        return 0.0

    results = retrieved_ids[:k]

    retrieved_relevant = sum(
        1
        for chunk_id in results
        if _is_relevant(chunk_id, relevance_grades)
    )

    return retrieved_relevant / total_relevant


def calculate_mrr(
    retrieved_ids: list[str],
    relevance_grades: dict[str, int],
    k: int = 5,
) -> float:
    """
    MRR@K：
    第一个相关结果排名的倒数。
    """
    _validate_k(k)
    _validate_inputs(retrieved_ids, relevance_grades)

    for rank, chunk_id in enumerate(retrieved_ids[:k], start=1):
        if _is_relevant(chunk_id, relevance_grades):
            return 1.0 / rank

    return 0.0


def calculate_ndcg(
    retrieved_ids: list[str],
    relevance_grades: dict[str, int],
    k: int = 5,
) -> float:
    """
    NDCG@K：
    使用分级相关性计算排序质量。

    DCG = sum((2^rel - 1) / log2(rank + 1))
    NDCG = DCG / IDCG
    """
    _validate_k(k)
    _validate_inputs(retrieved_ids, relevance_grades)

    results = retrieved_ids[:k]

    def gain(grade: int, rank: int) -> float:
        return (2 ** grade - 1) / math.log2(rank + 1)

    dcg = sum(
        gain(relevance_grades.get(chunk_id, 0), rank)
        for rank, chunk_id in enumerate(results, start=1)
    )

    ideal_grades = sorted(
        relevance_grades.values(),
        reverse=True,
    )[:k]

    idcg = sum(
        gain(grade, rank)
        for rank, grade in enumerate(ideal_grades, start=1)
    )

    if idcg == 0:
        return 0.0

    return dcg / idcg


def calculate_all_metrics(
    retrieved_ids: list[str],
    relevance_grades: dict[str, int],
    k: int = 5,
) -> dict:
    """
    一次性计算全部检索指标。
    """
    _validate_k(k)
    _validate_inputs(retrieved_ids, relevance_grades)

    return {
        f"precision@{k}": calculate_precision(
            retrieved_ids,
            relevance_grades,
            k,
        ),
        f"recall@{k}": calculate_recall(
            retrieved_ids,
            relevance_grades,
            k,
        ),
        f"mrr@{k}": calculate_mrr(
            retrieved_ids,
            relevance_grades,
            k,
        ),
        f"ndcg@{k}": calculate_ndcg(
            retrieved_ids,
            relevance_grades,
            k,
        ),
    }

# ============================================================
# 指标口径说明（唯一来源）
# ============================================================

# 前端与报告只展示这里列出的指标，避免出现后端未计算的名词。
METRIC_DEFINITIONS: list[dict] = [
    {
        "key": "precision",
        "name": "Precision@K",
        "description": "前 K 个结果中相关片段所占比例。",
        "formula": "相关片段数(前K) / K",
        "range": "0–1，越大越好",
    },
    {
        "key": "recall",
        "name": "Recall@K",
        "description": "前 K 个结果覆盖了多少已标注的相关片段。",
        "formula": "相关片段数(前K) / 全部已标注相关片段数",
        "range": "0–1，越大越好",
    },
    {
        "key": "mrr",
        "name": "MRR@K",
        "description": "第一个相关片段排名的倒数。",
        "formula": "1 / 第一个相关片段的名次",
        "range": "0–1，越大越好",
    },
    {
        "key": "ndcg",
        "name": "NDCG@K",
        "description": "按分级相关性（0–3）计算的排序质量。",
        "formula": "DCG@K / IDCG@K，其中 DCG = Σ(2^rel-1)/log2(rank+1)",
        "range": "0–1，越大越好",
    },
]
