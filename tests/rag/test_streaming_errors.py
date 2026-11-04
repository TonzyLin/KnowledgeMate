
import asyncio
from unittest.mock import AsyncMock, patch

from app.rag.chain import stream_answer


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
        "query": "测试异常处理",
        "search_query": "测试异常处理",
        "query_rewrite": {},
        "retrieval_stats": {},
    }


async def collect_events():
    events = []

    async for event in stream_answer(
        query="测试异常处理",
        user_id="test_user",
        top_k=4,
        min_similarity=0.35,
    ):
        events.append(event)

    return events


async def test_retrieval_error():
    """测试知识检索失败。"""

    with patch(
        "app.rag.chain._retrieve_and_build_prompt",
        new_callable=AsyncMock,
        side_effect=RuntimeError("模拟检索失败"),
    ):
        events = await collect_events()

    assert len(events) == 1

    error = events[0]

    assert error["type"] == "error"
    assert error["error"]["code"] == "RAG_STREAM_ERROR"
    assert error["error"]["message"] == "流式知识库问答失败，请稍后重试"
    assert error["partial_answer"] == ""

    # 内部异常信息不应泄露给调用方
    assert "模拟检索失败" not in error["error"]["message"]

    print("流式检索失败测试通过！")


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
        events = await collect_events()

    assert len(events) == 1

    error = events[0]

    assert error["type"] == "error"
    assert error["error"]["code"] == "RAG_STREAM_ERROR"

    mock_client.close.assert_awaited_once()

    print("流式模型 API 失败测试通过！")
    print("客户端关闭检查通过！")


async def test_stream_interrupted():
    """测试流式生成中断及部分答案保留。"""

    async def mock_stream():
        yield type(
            "MockChunk",
            (),
            {
                "choices": [
                    type(
                        "MockChoice",
                        (),
                        {
                            "delta": type(
                                "MockDelta",
                                (),
                                {"content": "KnowledgeMate "}
                            )()
                        }
                    )()
                ]
            }
        )()

        yield type(
            "MockChunk",
            (),
            {
                "choices": [
                    type(
                        "MockChoice",
                        (),
                        {
                            "delta": type(
                                "MockDelta",
                                (),
                                {"content": "支持文档更新。"}
                            )()
                        }
                    )()
                ]
            }
        )()

        raise RuntimeError("模拟流式连接中断")

    mock_client = AsyncMock()
    mock_client.chat.completions.create.return_value = mock_stream()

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
        events = await collect_events()

    assert len(events) == 3

    assert events[0] == {
        "type": "token",
        "content": "KnowledgeMate ",
    }

    assert events[1] == {
        "type": "token",
        "content": "支持文档更新。",
    }

    error = events[2]

    assert error["type"] == "error"
    assert error["error"]["code"] == "RAG_STREAM_ERROR"
    assert error["partial_answer"] == "KnowledgeMate 支持文档更新。"

    mock_client.close.assert_awaited_once()

    print("流式中断异常测试通过！")
    print("部分答案保留检查通过！")
    print("客户端关闭检查通过！")


async def main():
    print("开始测试统一后的流式异常返回结构...\n")

    await test_retrieval_error()
    await test_model_api_error()
    await test_stream_interrupted()

    print("\n全部流式异常处理测试通过！")


if __name__ == "__main__":
    asyncio.run(main())
