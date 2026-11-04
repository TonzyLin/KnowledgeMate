"""
评估诊断（§6.3）。

输入一次评估中保存的检索/重排结果与人工相关性标注，
输出可解释的问题清单与优化建议。

设计原则：
1. 只使用运行记录里已经保存的数据，不重新检索，保证与指标口径一致。
2. 结论必须能对应到具体的 Chunk 和排名，不使用模糊描述。
3. 不引入新的指标名词，只做事实判断。
"""

from typing import Iterable


def _to_int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None

    return number


def _result_rank(result: dict, fallback_index: int) -> int:
    """取结果的名次：优先 rerank_rank，其次 original_rank，最后按顺序。"""

    for key in ("rerank_rank", "original_rank"):
        rank = _to_int(result.get(key))

        if rank is not None and rank > 0:
            return rank

    return fallback_index


def diagnose_question(
    retrieved_results: list[dict] | None,
    reranked_results: list[dict] | None,
    relevance_grades: dict[str, int],
) -> dict:
    """
    对单个问题给出诊断结论。

    返回：
        {
            "relevant_total": 已标注相关片段总数,
            "retrieved_relevant": 检索阶段召回的相关片段数,
            "reranked_relevant": 重排后保留的相关片段数,
            "missed": [未召回的相关片段],
            "rerank_dropped": [重排后被排除的相关片段],
            "rank_changes": [排名变化的相关片段],
            "empty_retrieval": 检索结果是否为空,
            "no_labels": 是否没有有效标注,
            "issues": [问题类型],
            "suggestions": [可解释建议],
        }
    """

    retrieved_results = retrieved_results or []
    reranked_results = reranked_results or []

    relevant_ids = {
        chunk_id
        for chunk_id, grade in (relevance_grades or {}).items()
        if isinstance(grade, int) and grade > 0
    }

    retrieved_rank: dict[str, int] = {}

    for index, result in enumerate(retrieved_results, start=1):
        if not isinstance(result, dict):
            continue

        chunk_id = result.get("chunk_id")

        if not isinstance(chunk_id, str) or not chunk_id:
            continue

        retrieved_rank.setdefault(chunk_id, _result_rank(result, index))

    reranked_rank: dict[str, int] = {}

    for index, result in enumerate(reranked_results, start=1):
        if not isinstance(result, dict):
            continue

        chunk_id = result.get("chunk_id")

        if not isinstance(chunk_id, str) or not chunk_id:
            continue

        reranked_rank.setdefault(chunk_id, _result_rank(result, index))

    relevant_total = len(relevant_ids)
    retrieved_relevant = len(relevant_ids & retrieved_rank.keys())
    reranked_relevant = len(relevant_ids & reranked_rank.keys())

    missed = [
        {"chunk_id": chunk_id, "relevance_grade": relevance_grades[chunk_id]}
        for chunk_id in sorted(relevant_ids - retrieved_rank.keys())
    ]

    rerank_dropped = [
        {
            "chunk_id": chunk_id,
            "relevance_grade": relevance_grades[chunk_id],
            "original_rank": retrieved_rank[chunk_id],
        }
        for chunk_id in sorted(
            (relevant_ids & retrieved_rank.keys()) - reranked_rank.keys()
        )
    ]

    rank_changes = []

    for chunk_id in sorted(relevant_ids & retrieved_rank.keys() & reranked_rank.keys()):
        before = retrieved_rank[chunk_id]
        after = reranked_rank[chunk_id]

        if before == after:
            continue

        rank_changes.append({
            "chunk_id": chunk_id,
            "relevance_grade": relevance_grades[chunk_id],
            "original_rank": before,
            "rerank_rank": after,
            "delta": before - after,
        })

    issues: list[str] = []
    suggestions: list[str] = []

    no_labels = relevant_total == 0
    empty_retrieval = not retrieved_rank

    if no_labels:
        issues.append("missing_labels")
        suggestions.append(
            "该问题没有可用的相关性标注（等级大于 0），"
            "指标会按 0 处理。建议先补充标注再评估。"
        )

    if empty_retrieval:
        issues.append("empty_retrieval")
        suggestions.append(
            "该问题在本轮参数下没有检索到任何片段。"
            "建议检查知识库是否包含相关资料，或适当降低 min_similarity。"
        )

    if missed:
        issues.append("missed_recall")
        suggestions.append(
            f"有 {len(missed)} 个已标注相关片段没有进入检索结果。"
            "建议优先扩充相关文档或调整切分粒度，"
            "单纯提高 top_k 往往只能缓解部分问题。"
        )

    if rerank_dropped:
        issues.append("rerank_dropped")
        suggestions.append(
            f"有 {len(rerank_dropped)} 个相关片段通过了检索，"
            "但在重排后被截断或排除。"
            "建议提高 rerank_top_n，或检查重排模型对这些片段的相关性打分。"
        )

    degraded = [item for item in rank_changes if item["delta"] < 0]
    improved = [item for item in rank_changes if item["delta"] > 0]

    if degraded:
        issues.append("rank_degraded")
        suggestions.append(
            f"有 {len(degraded)} 个相关片段的排名在重排后下降。"
            "建议抽查这些片段是否真的回答了问题，"
            "并对比其与更高排名片段的重排分数差异。"
        )

    if improved and not degraded and not missed and not rerank_dropped:
        issues.append("rank_improved")
        suggestions.append(
            f"有 {len(improved)} 个相关片段的排名在重排后提升，"
            "当前未发现漏召回或排名下降。可保持现有参数。"
        )

    if not issues:
        issues.append("healthy")
        suggestions.append(
            "根据现有标注和保存的检索结果，本问题未发现明显问题。"
        )

    return {
        "relevant_total": relevant_total,
        "retrieved_relevant": retrieved_relevant,
        "reranked_relevant": reranked_relevant,
        "missed": missed,
        "rerank_dropped": rerank_dropped,
        "rank_changes": rank_changes,
        "empty_retrieval": empty_retrieval,
        "no_labels": no_labels,
        "issues": issues,
        "suggestions": suggestions,
    }


def summarize_diagnosis(
    diagnoses: Iterable[dict],
) -> dict:
    """汇总多个问题的诊断结果，用于数据集级别的结论。"""

    diagnoses = list(diagnoses)

    counter: dict[str, int] = {}

    for diagnosis in diagnoses:
        for issue in diagnosis.get("issues", []):
            counter[issue] = counter.get(issue, 0) + 1

    total = len(diagnoses)

    return {
        "question_count": total,
        "issue_counts": counter,
        "affected_question_count": sum(
            1
            for diagnosis in diagnoses
            if any(
                issue not in ("healthy", "rank_improved")
                for issue in diagnosis.get("issues", [])
            )
        ),
    }
