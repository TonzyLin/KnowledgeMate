
import asyncio

from app.rag.chain import generate_answer


async def main():
    print("开始测试 KnowledgeMate RAG 完整问答流程...\n")

    query = "KnowledgeMate 的第二个文档版本新增了什么功能？"

    result = await generate_answer(
        query=query,
        user_id="test_user",
        top_k=4,
    )

    print("=" * 60)
    print("RAG 问答结果")
    print("=" * 60)

    print(f"\n用户问题：{result['query']}")
    print(f"\n检索片段数量：{result['retrieved_count']}")

    print("\n大模型回答：")
    print(result["answer"])

    print("\n引用来源：")

    for index, source in enumerate(result["sources"], start=1):
        print(f"\n来源 {index}")
        print(f"文档 ID：{source['document_id']}")
        print(f"版本号：{source['version']}")
        print(f"知识片段 ID：{source['chunk_id']}")
        print(f"相似度：{source['similarity']:.4f}")
        print(f"内容：{source['content']}")

    print("\n" + "=" * 60)
    print("RAG 完整问答测试完成！")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
