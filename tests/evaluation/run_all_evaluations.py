
import asyncio
import json
from datetime import datetime
from pathlib import Path

from tests.evaluation.rag_evaluator import (
    run_evaluation as run_retrieval_evaluation,
)

from tests.evaluation.rag_answer_evaluator import (
    run_evaluation as run_answer_evaluation,
)

from tests.evaluation.rag_faithfulness_evaluator import (
    run_evaluation as run_faithfulness_evaluation,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]

OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "rag_complete_evaluation_report.json"
)


async def run_all_evaluations() -> dict:
    """统一执行全部 RAG 质量评估。"""

    print("\n" + "#" * 60)
    print("KnowledgeMate Complete RAG Evaluation")
    print("#" * 60)

    evaluation_results = {}

    evaluators = [
        (
            "retrieval",
            "RAG 检索评估",
            run_retrieval_evaluation,
        ),
        (
            "answer",
            "RAG 答案质量评估",
            run_answer_evaluation,
        ),
        (
            "faithfulness",
            "RAG 答案忠实度评估",
            run_faithfulness_evaluation,
        ),
    ]

    for key, name, evaluator in evaluators:
        print("\n" + "=" * 60)
        print(f"开始执行：{name}")
        print("=" * 60)

        try:
            result = await evaluator()

            evaluation_results[key] = {
                "status": "success",
                "result": result,
            }

        except Exception as exc:
            evaluation_results[key] = {
                "status": "error",
                "error": {
                    "code": type(exc).__name__,
                    "message": str(exc),
                },
            }

            print(f"{name}执行失败：{exc}")

    # 提取三个维度的核心指标
    retrieval = evaluation_results.get(
        "retrieval", {}
    ).get("result", {})

    answer = evaluation_results.get(
        "answer", {}
    ).get("result", {})

    faithfulness = evaluation_results.get(
        "faithfulness", {}
    ).get("result", {})

    report = {
        "project": "KnowledgeMate",
        "report_type": "Complete RAG Evaluation",
        "generated_at": datetime.now().astimezone().isoformat(),

        "summary": {
            "retrieval_accuracy": retrieval.get(
                "retrieval_accuracy"
            ),
            "answer_pass_rate": answer.get(
                "answer_pass_rate"
            ),
            "average_faithfulness": faithfulness.get(
                "average_faithfulness"
            ),
        },

        "evaluation_status": {
            key: value["status"]
            for key, value in evaluation_results.items()
        },

        "details": evaluation_results,
    }

    return report


if __name__ == "__main__":
    report = asyncio.run(run_all_evaluations())

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    print("\n" + "#" * 60)
    print("KnowledgeMate RAG 综合评估报告")
    print("#" * 60)

    for name, value in report["summary"].items():
        if value is not None:
            print(f"{name}: {value:.2%}")
        else:
            print(f"{name}: N/A")

    print("\n各评估模块执行状态：")

    for name, status in report["evaluation_status"].items():
        print(f"{name}: {status}")

    print(f"\n综合报告已保存：{OUTPUT_PATH}")
