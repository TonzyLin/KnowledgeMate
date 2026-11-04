
import asyncio

from app.rag.retriever import retrieve_documents


async def main():
    print("开始测试 RAG 相似度阈值过滤...\n")

    query = "KnowledgeMate 的第二个文档版本新增了什么功能？"
    user_id = "test_user"

    # 测试一：使用正常阈值，验证相关知识能够被检索
    print("测试一：正常相似度阈值")

    normal_results = await retrieve_documents(
        query=query,
        user_id=user_id,
        top_k=4,
        min_similarity=0.35,
    )

    print(f"检索结果数量：{len(normal_results)}")

    assert len(normal_results) > 0, (
        "正常阈值下应该检索到相关知识"
    )

    for document in normal_results:
        print(
            f"相似度：{document['similarity']:.4f}"
        )

        assert document["similarity"] >= 0.35

    print("测试一通过！\n")

    # 测试二：设置最高阈值，验证低于阈值的结果被过滤
    print("测试二：最高相似度阈值")

    strict_results = await retrieve_documents(
        query=query,
        user_id=user_id,
        top_k=4,
        min_similarity=1.0,
    )

    print(f"检索结果数量：{len(strict_results)}")

    assert len(strict_results) == 0, (
        "当前测试问题的检索结果应低于 1.0，"
        "因此应该被过滤"
    )

    print("测试二通过！\n")

    print("RAG 相似度阈值过滤测试全部完成！")


if __name__ == "__main__":
    asyncio.run(main())
