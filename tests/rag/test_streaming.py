
import asyncio

from app.rag.chain import stream_answer


async def main():
    print("开始测试 KnowledgeMate RAG 流式问答...\n")

    query = "KnowledgeMate 的第二个文档版本新增了什么功能？"

    full_answer = ""
    final_result = None
    token_count = 0

    print("用户问题：", query)
    print("\n模型实时回答：")
    print("-" * 60)

    async for event in stream_answer(
        query=query,
        user_id="test_user",
        top_k=4,
        min_similarity=0.35,
    ):
        if event["type"] == "token":
            content = event["content"]

            print(content, end="", flush=True)

            full_answer += content
            token_count += 1

        elif event["type"] == "done":
            final_result = event

    print("\n" + "-" * 60)

    # 验证流式输出
    assert token_count > 0, "没有收到模型文本片段"

    assert full_answer.strip(), "模型回答不能为空"

    assert final_result is not None, "没有收到完成事件"

    assert final_result["status"] == "success"

    assert final_result["answer"] == full_answer.strip()

    assert final_result["retrieved_count"] > 0

    assert len(final_result["sources"]) > 0

    print("\n流式输出统计：")
    print(f"文本片段数量：{token_count}")
    print(f"回答总字符数：{len(full_answer)}")
    print(f"检索知识片段数量：{final_result['retrieved_count']}")

    print("\n引用来源：")

    for index, source in enumerate(
        final_result["sources"],
        start=1,
    ):
        print(f"\n来源 {index}")
        print(f"文档 ID：{source['document_id']}")
        print(f"版本号：{source['version']}")
        print(f"相似度：{source['similarity']:.4f}")
        print(f"内容：{source['content']}")

    print("\nRAG 流式问答测试全部完成！")


if __name__ == "__main__":
    asyncio.run(main())
