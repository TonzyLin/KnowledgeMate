
import asyncio
import json
from pathlib import Path

from app.rag.chain import generate_answer


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "data" / "rag_evaluation.json"
OUTPUT_PATH = PROJECT_ROOT / "data" / "rag_answer_evaluation_results.json"

# 初始通过标准：至少覆盖 60% 的预期关键词
MIN_KEYWORD_RECALL = 0.60

# 无答案问题的常见拒答表达
ABSTENTION_PHRASES = [
    "无法确认",
    "无法确定",
    "没有提供相关信息",
    "没有相关信息",
    "知识库中没有",
    "无法回答",
    "未找到相关信息",
]


def load_dataset() -> dict:
    """加载评估数据集。"""
    with DATASET_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def evaluate_answer(case: dict, answer: str | None) -> dict:
    """评估单条生成答案。"""

    should_retrieve = case["should_retrieve"]
    expected_keywords = case.get("expected_keywords", [])

    answer_text = (answer or "").strip()

    matched_keywords = [
        keyword
        for keyword in expected_keywords
        if keyword in answer_text
    ]

    keyword_recall = (
        len(matched_keywords) / len(expected_keywords)
        if expected_keywords
        else None
    )

    if should_retrieve:
        answer_correctness = (
            keyword_recall is not None
            and keyword_recall >= MIN_KEYWORD_RECALL
        )

        abstention_check = None

        passed = bool(answer_text) and answer_correctness

    else:
        abstention_check = any(
            phrase in answer_text
            for phrase in ABSTENTION_PHRASES
        )

        answer_correctness = abstention_check
        keyword_recall = None

        passed = bool(answer_text) and abstention_check

    return {
        "case_id": case["case_id"],
        "question": case["question"],
        "answer": answer_text,
        "matched_keywords": matched_keywords,
        "expected_keywords": expected_keywords,
        "keyword_recall": keyword_recall,
        "answer_correctness": answer_correctness,
        "abstention_check": abstention_check,
        "passed": passed,
    }


async def run_evaluation() -> dict:
    """执行 RAG 答案质量评估。"""

    dataset = load_dataset()
    user_id = dataset["user_id"]

    results = []

    print("=" * 60)
    print("KnowledgeMate RAG Answer Evaluation")
    print("=" * 60)

    for case in dataset["cases"]:
        print(f"\n正在评估：{case['case_id']}")

        try:
            response = await generate_answer(
                query=case["question"],
                user_id=user_id,
                min_similarity=0.60,
            )

            if response.get("status") != "success":
                result = {
                    "case_id": case["case_id"],
                    "question": case["question"],
                    "passed": False,
                    "error": response.get("error"),
                    "answer": None,
                }
            else:
                result = evaluate_answer(
                    case=case,
                    answer=response.get("answer"),
                )

        except Exception as exc:
            result = {
                "case_id": case["case_id"],
                "question": case["question"],
                "passed": False,
                "error": {
                    "code": type(exc).__name__,
                    "message": str(exc),
                },
                "answer": None,
            }

        results.append(result)

        print("生成答案：", result.get("answer"))
        print("关键词覆盖：", result.get("matched_keywords", []))

        recall = result.get("keyword_recall")
        if recall is not None:
            print(f"关键词召回率：{recall:.2%}")

        print(
            "答案正确性：",
            result.get("answer_correctness"),
        )

        if result.get("abstention_check") is not None:
            print(
                "无答案识别：",
                result["abstention_check"],
            )

        print(
            "评估结果：",
            "PASS" if result["passed"] else "FAIL",
        )

    total = len(results)
    passed = sum(result["passed"] for result in results)

    summary = {
        "dataset_name": dataset["dataset_name"],
        "total_cases": total,
        "passed_cases": passed,
        "failed_cases": total - passed,
        "answer_pass_rate": passed / total if total else 0,
        "keyword_recall_threshold": MIN_KEYWORD_RECALL,
        "results": results,
    }

    print("\n" + "=" * 60)
    print("答案质量评估汇总")
    print("=" * 60)
    print(f"总用例数：{total}")
    print(f"通过数量：{passed}")
    print(f"失败数量：{total - passed}")
    print(f"答案通过率：{summary['answer_pass_rate']:.2%}")

    return summary


if __name__ == "__main__":
    evaluation_result = asyncio.run(run_evaluation())

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            evaluation_result,
            file,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    print(f"\n详细评估结果已保存：{OUTPUT_PATH}")
