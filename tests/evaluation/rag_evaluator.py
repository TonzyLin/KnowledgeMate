
import asyncio
import json
from pathlib import Path

from app.rag.retriever import retrieve_documents


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "data" / "rag_evaluation.json"


def load_dataset() -> dict:
    """加载 RAG 评估数据集。"""
    with DATASET_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_metadata_value(metadata: dict, *keys):
    """兼容不同的 metadata 字段名称。"""
    for key in keys:
        if key in metadata:
            return metadata[key]
    return None


def evaluate_case_retrieval(
    case: dict,
    retrieved_documents: list[dict],
) -> dict:
    """评估单条用例的检索结果。"""

    should_retrieve = case["should_retrieve"]

    expected_document_id = case.get("expected_document_id")
    expected_version = case.get("expected_version")
    expected_keywords = case.get("expected_keywords", [])

    retrieved_count = len(retrieved_documents)

    matched_documents = []
    matched_versions = []

    all_content = []

    for document in retrieved_documents:
        metadata = document.get("metadata") or {}

        document_id = get_metadata_value(
            metadata, "document_id", "doc_id"
        )
        version = get_metadata_value(
            metadata, "version", "document_version"
        )

        content = document.get("content", "")
        all_content.append(content)

        if expected_document_id and document_id == expected_document_id:
            matched_documents.append(document)

            if expected_version is not None and version == expected_version:
                matched_versions.append(document)

    combined_content = "\n".join(all_content)

    matched_keywords = [
        keyword
        for keyword in expected_keywords
        if keyword in combined_content
    ]

    keyword_recall = (
        len(matched_keywords) / len(expected_keywords)
        if expected_keywords
        else None
    )

    if should_retrieve:
        hit = retrieved_count > 0
        document_match = len(matched_documents) > 0
        version_match = len(matched_versions) > 0

        passed = hit and document_match and version_match
    else:
        hit = retrieved_count == 0
        document_match = None
        version_match = None
        passed = hit

    return {
        "case_id": case["case_id"],
        "question": case["question"],
        "passed": passed,
        "should_retrieve": should_retrieve,
        "retrieved_count": retrieved_count,
        "hit": hit,
        "document_match": document_match,
        "version_match": version_match,
        "matched_keywords": matched_keywords,
        "expected_keywords": expected_keywords,
        "keyword_recall": keyword_recall,
        "retrieved_documents": retrieved_documents,
    }


async def run_evaluation() -> dict:
    """执行整个检索评估数据集。"""

    dataset = load_dataset()
    user_id = dataset["user_id"]
    cases = dataset["cases"]

    results = []

    print("=" * 60)
    print("KnowledgeMate RAG Retrieval Evaluation")
    print("=" * 60)

    for case in cases:
        print(f"\n正在评估：{case['case_id']}")

        retrieved_documents = await retrieve_documents(
            query=case["question"],
            user_id=user_id,
        )

        result = evaluate_case_retrieval(
            case=case,
            retrieved_documents=retrieved_documents,
        )

        results.append(result)

        print(f"检索数量：{result['retrieved_count']}")
        print(f"检索命中：{result['hit']}")
        print(f"文档匹配：{result['document_match']}")
        print(f"版本匹配：{result['version_match']}")
        print(f"关键词覆盖：{result['matched_keywords']}")

        if result["keyword_recall"] is not None:
            print(
                "关键词召回率："
                f"{result['keyword_recall']:.2%}"
            )

        print(
            "评估结果："
            f"{'PASS' if result['passed'] else 'FAIL'}"
        )

    total = len(results)
    passed = sum(result["passed"] for result in results)

    accuracy = passed / total if total else 0

    summary = {
        "dataset_name": dataset["dataset_name"],
        "total_cases": total,
        "passed_cases": passed,
        "failed_cases": total - passed,
        "retrieval_accuracy": accuracy,
        "results": results,
    }

    print("\n" + "=" * 60)
    print("评估汇总")
    print("=" * 60)
    print(f"总用例数：{total}")
    print(f"通过数量：{passed}")
    print(f"失败数量：{total - passed}")
    print(f"检索准确率：{accuracy:.2%}")

    return summary


if __name__ == "__main__":
    evaluation_result = asyncio.run(run_evaluation())

    output_path = (
        PROJECT_ROOT / "data" / "rag_evaluation_results.json"
    )

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            evaluation_result,
            file,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    print(f"\n详细评估结果已保存：{output_path}")
