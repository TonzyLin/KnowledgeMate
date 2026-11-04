
import asyncio
from unittest.mock import AsyncMock, patch

from app.rag.chain import generate_answer


def _stub_prepared() -> dict:
    """构造一个带检索结果的编排结果，用于绕过「无依据拒答」分支。"""

    return {
        "prompt": "测试 Prompt",
        "documents": [
            {
                "id": "chunk-1",
                "content": "测试知识片段",
                "metadata": {"document_id": "doc-1", "version": 1},
                "citation_id": 1,
                "citation": "[1]",
            }
        ],
        "query": "测试问题",
        "search_query": "测试问题",
        "query_rewrite": {},
        "retrieval_stats": {},
    }


async def test_retrieval_error():
    """测试知识检索失败：统一收敛为 RAG_GENERATION_ERROR。"""

    with patch(
        "app.rag.chain._retrieve_and_build_prompt",
        new_callable=AsyncMock,
        side_effect=RuntimeError("模拟检索失败"),
    ):
        result = await generate_answer(
            query="测试问题",
            user_id="test_user",
        )

    assert result["status"] == "error"
    assert result["error"]["code"] == "RAG_GENERATION_ERROR"
    assert result["error"]["message"] == "知识库问答执行失败，请稍后重试"
    assert result["retrieved_count"] == 0
    assert result["sources"] == []

    print("非流式检索失败测试通过！")


async def test_model_api_error():
    """测试模型 API 调用失败。"""

    mock_client = AsyncMock()
    mock_client.chat.completions.create.side_effect = (
        RuntimeError("模拟模型 API 调用失败")
    )

    with (
        patch(
            "app.rag.chain._retrieve_and_build_prompt",
            new_callable=AsyncMock,
            return_value=_stub_prepared(),
        ),
        patch(
            "app.rag.chain.AsyncOpenAI",
            return_value=mock_client,
        ),
    ):
        result = await generate_answer(
            query="测试问题",
            user_id="test_user",
        )

    assert result["status"] == "error"
    assert result["error"]["code"] == "RAG_GENERATION_ERROR"

    # 内部异常信息不应泄露给调用方
    assert "模拟模型 API 调用失败" not in result["error"]["message"]

    mock_client.close.assert_awaited_once()

    print("非流式模型 API 失败测试通过！")
    print("客户端关闭检查通过！")


async def test_empty_answer():
    """测试模型返回空答案。"""

    mock_response = type(
        "MockResponse",
        (),
        {
            "choices": [
                type(
                    "MockChoice",
                    (),
                    {
                        "message": type(
                            "MockMessage",
                            (),
                            {"content": "   "},
                        )()
                    },
                )()
            ]
        },
    )()

    mock_client = AsyncMock()
    mock_client.chat.completions.create.return_value = mock_response

    with (
        patch(
            "app.rag.chain._retrieve_and_build_prompt",
            new_callable=AsyncMock,
            return_value=_stub_prepared(),
        ),
        patch(
            "app.rag.chain.AsyncOpenAI",
            return_value=mock_client,
        ),
    ):
        result = await generate_answer(
            query="测试问题",
            user_id="test_user",
        )

    assert result["status"] == "error"
    assert result["error"]["code"] == "RAG_GENERATION_ERROR"

    mock_client.close.assert_awaited_once()

    print("模型空答案测试通过！")
    print("客户端关闭检查通过！")


async def main():
    print("开始测试非流式 RAG 异常处理...\n")

    await test_retrieval_error()
    await test_model_api_error()
    await test_empty_answer()

    print("\n全部非流式异常处理测试通过！")


if __name__ == "__main__":
    asyncio.run(main())
