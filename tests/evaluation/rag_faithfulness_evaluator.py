
import asyncio
import json
import re
from pathlib import Path

from openai import AsyncOpenAI

from app.config.settings import settings
from app.rag.chain import generate_answer
from app.rag.retriever import retrieve_documents


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = PROJECT_ROOT / "data" / "rag_evaluation.json"

OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "rag_faithfulness_evaluation_results.json"
)

MIN_FAITHFULNESS = 0.80


def load_dataset() -> dict:
    """加载 RAG 评估数据集。"""
    with DATASET_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def extract_json(text: str) -> dict:
    """从模型响应中提取 JSON。"""

    text = text.strip()

    # 去除 Markdown 代码块标记
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    return json.loads(text)


def build_evaluation_prompt(
    question: str,
    context: str,
    answer: str,
) -> str:
    """构建忠实度评估 Prompt。"""

    return f"""
你是一个严格的 RAG 答案忠实度评估专家。

你的任务是判断模型答案中的事实陈述是否得到知识库内容支持。

请遵循以下规则：

1. 将答案拆分成独立的事实陈述（claims）。
2. 逐条检查每个事实是否能从知识库内容中找到明确依据。
3. 如果知识库没有提供依据，即使事实看起来合理，也必须判定为 unsupported。
4. 不要使用外部知识。
5. 忽略纯粹的礼貌表达和不包含事实的连接语句。
6. 如果答案没有任何事实陈述，claims 返回空数组。
7. 不要因为答案与问题相关就判定其忠实。

用户问题：
{question}

知识库内容：
<context>
{context}
</context>

模型答案：
<answer>
{answer}
</answer>

请只返回合法 JSON，不要返回 Markdown 代码块。

JSON 格式：
{{
    "claims": [
        {{
            "claim": "事实陈述",
            "supported": true,
            "reason": "知识库中的支持依据"
        }}
    ],
    "supported_count": 1,
    "unsupported_count": 0,
    "faithfulness_score": 1.0,
    "overall_judgment": "faithful"
}}

faithfulness_score 必须为 0 到 1 之间的数字。

overall_judgment 只能是：
- faithful
- partially_faithful
- unfaithful
- insufficient_evidence

注意：
supported_count 和 unsupported_count 必须与 claims 数量一致。
faithfulness_score 必须等于 supported_count / claims 数量。
如果 claims 为空，score 返回 null，judgment 返回 insufficient_evidence。
"""


async def evaluate_faithfulness(
    client: AsyncOpenAI,
    question: str,
    context: str,
    answer: str,
) -> dict:
    """调用 Qwen 评估答案忠实度。"""

    prompt = build_evaluation_prompt(
        question=question,
        context=context,
        answer=answer,
    )

    response = await client.chat.completions.create(
        model=settings.chat_model,
        messages=[
            {
                "role": "system",
                "content": "你是严格、客观的 RAG 忠实度评估专家。",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0,
    )

    content = response.choices[0].message.content

    if not content:
        raise ValueError("忠实度评估模型返回了空内容")

    result = extract_json(content)

    claims = result.get("claims")

    if not isinstance(claims, list):
        raise ValueError("评估结果 claims 必须是数组")

    # 不直接信任模型给出的统计数字，重新计算
    for claim in claims:
        if (
            not isinstance(claim, dict)
            or not isinstance(claim.get("supported"), bool)
            or not isinstance(claim.get("claim"), str)
        ):
            raise ValueError("评估结果包含无效的 claim")

    supported_count = sum(
        1 for claim in claims if claim["supported"]
    )

    unsupported_count = len(claims) - supported_count

    score = (
        supported_count / len(claims)
        if claims
        else None
    )

    if not claims:
        judgment = "insufficient_evidence"
    elif score == 1:
        judgment = "faithful"
    elif score >= 0.5:
        judgment = "partially_faithful"
    else:
        judgment = "unfaithful"

    return {
        "claims": claims,
        "supported_count": supported_count,
        "unsupported_count": unsupported_count,
        "faithfulness_score": score,
        "overall_judgment": judgment,
    }


async def run_evaluation() -> dict:
    """执行全部忠实度评估用例。"""

    dataset = load_dataset()

    client = AsyncOpenAI(
        api_key=settings.dashscope_api_key,
        base_url=settings.dashscope_base_url,
    )

    results = []

    try:
        print("=" * 60)
        print("KnowledgeMate RAG Faithfulness Evaluation")
        print("=" * 60)

        for case in dataset["cases"]:
            case_id = case["case_id"]

            print(f"\n正在评估：{case_id}")

            try:
                # 第一步：获取检索上下文
                retrieved_documents = await retrieve_documents(
                    query=case["question"],
                    user_id=dataset["user_id"],
                    min_similarity=0.60,
                )

                context = "\n\n".join(
                    document.get("content", "")
                    for document in retrieved_documents
                )

                # 第二步：生成 RAG 答案
                answer_response = await generate_answer(
                    query=case["question"],
                    user_id=dataset["user_id"],
                    min_similarity=0.60,
                )

                if answer_response.get("status") != "success":
                    raise RuntimeError(
                        f"答案生成失败：{answer_response.get('error')}"
                    )

                answer = answer_response.get("answer") or ""

                # 第三步：无检索上下文时不计算忠实度
                if not retrieved_documents:
                    result = {
                        "case_id": case_id,
                        "question": case["question"],
                        "answer": answer,
                        "retrieved_count": 0,
                        "claims": [],
                        "supported_count": 0,
                        "unsupported_count": 0,
                        "faithfulness_score": None,
                        "overall_judgment": "insufficient_evidence",
                        "passed": None,
                        "message": "没有检索到上下文，不计算忠实度。",
                    }

                else:
                    evaluation = await evaluate_faithfulness(
                        client=client,
                        question=case["question"],
                        context=context,
                        answer=answer,
                    )

                    score = evaluation["faithfulness_score"]

                    passed = (
                        score is not None
                        and score >= MIN_FAITHFULNESS
                    )

                    result = {
                        "case_id": case_id,
                        "question": case["question"],
                        "answer": answer,
                        "retrieved_count": len(retrieved_documents),
                        **evaluation,
                        "passed": passed,
                    }

                results.append(result)

                print("生成答案：", answer)
                print("事实总数：", len(result["claims"]))
                print("有依据的事实：", result["supported_count"])
                print("无依据的事实：", result["unsupported_count"])

                score = result["faithfulness_score"]

                if score is not None:
                    print(f"忠实度：{score:.2%}")
                    print(
                        "评估结果：",
                        "PASS" if result["passed"] else "FAIL",
                    )
                else:
                    print("忠实度：N/A")
                    print("评估结果：不适用")

                for claim in result["claims"]:
                    print(
                        f"\n事实：{claim['claim']}"
                    )
                    print(
                        "是否有依据：",
                        claim["supported"],
                    )
                    print(
                        "判断理由：",
                        claim.get("reason", ""),
                    )

            except Exception as exc:
                results.append({
                    "case_id": case_id,
                    "question": case["question"],
                    "passed": False,
                    "error": {
                        "code": type(exc).__name__,
                        "message": str(exc),
                    },
                })

                print(
                    f"评估失败：{type(exc).__name__}: {exc}"
                )

    finally:
        await client.close()

    evaluated_results = [
        result
        for result in results
        if result.get("faithfulness_score") is not None
    ]

    total = len(evaluated_results)

    passed = sum(
        result["passed"]
        for result in evaluated_results
    )

    average_score = (
        sum(
            result["faithfulness_score"]
            for result in evaluated_results
        ) / total
        if total
        else None
    )

    summary = {
        "dataset_name": dataset["dataset_name"],
        "total_cases": len(results),
        "evaluated_cases": total,
        "skipped_cases": len(results) - total,
        "passed_cases": passed,
        "failed_cases": total - passed,
        "average_faithfulness": average_score,
        "minimum_faithfulness": MIN_FAITHFULNESS,
        "results": results,
    }

    print("\n" + "=" * 60)
    print("Faithfulness Evaluation Summary")
    print("=" * 60)
    print(f"总用例数：{summary['total_cases']}")
    print(f"实际评估数：{total}")
    print(f"跳过数量：{summary['skipped_cases']}")
    print(f"通过数量：{passed}")
    print(f"失败数量：{total - passed}")

    if average_score is not None:
        print(f"平均忠实度：{average_score:.2%}")
    else:
        print("平均忠实度：N/A")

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

    print(f"\n评估结果已保存：{OUTPUT_PATH}")
