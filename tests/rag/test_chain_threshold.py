
import asyncio

from app.rag.chain import generate_answer


async def main():
    print("开始测试 RAG 完整问答的相似度阈值...\n")

    query = "KnowledgeMate 的第二个文档版本新增了什么功能？"
    user_id = "test_user"

    # 测试一：正常阈值
    print("=" * 55)
    print("测试一：正常相似度阈值 0.35")
    print("=" * 55)

    normal_result = await generate_answer(
        query=query,
        user_id=user_id,
        top_k=4,
        min_similarity=0.35,
    )

    print(f"\n检索结果数量：{normal_result['retrieved_count']}")
    print(f"实际阈值：{normal_result['min_similarity']}")
    print(f"\n模型回答：\n{normal_result['answer']}")

    assert normal_result["status"] == "success"
    assert normal_result["retrieved_count"] > 0
    assert len(normal_result["sources"]) > 0

    print("\n测试一通过！")

    # 测试二：最高阈值
    print("\n" + "=" * 55)
    print("测试二：严格相似度阈值 1.0")
    print("=" * 55)

    strict_result = await generate_answer(
        query=query,
        user_id=user_id,
        top_k=4,
        min_similarity=1.0,
    )

    print(f"\n检索结果数量：{strict_result['retrieved_count']}")
    print(f"实际阈值：{strict_result['min_similarity']}")
    print(f"\n模型回答：\n{strict_result['answer']}")

    assert strict_result["status"] == "success"
    assert strict_result["retrieved_count"] == 0
    assert len(strict_result["sources"]) == 0

    print("\n测试二通过！")

    print("\nRAG 完整问答相似度阈值测试完成！")


if __name__ == "__main__":
    asyncio.run(main())
