
import asyncio

from app.ingestion.document_service import get_document_by_id
from app.rag.retriever import retrieve_documents


async def main():
    user_id = "test_user"
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"

    print("开始测试 RAG 检索...")

    # 1. 查询当前文档版本
    current_document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    if not current_document:
        raise RuntimeError("测试文档不存在")

    current_version = current_document["version"]

    print(f"当前文档版本：V{current_version}")

    # 2. 执行向量检索
    results = await retrieve_documents(
        query="测试文档的主要内容是什么？",
        user_id=user_id,
        top_k=4,
    )

    print(f"\n检索到 {len(results)} 个知识片段")

    # 3. 检查结果
    for index, item in enumerate(results, start=1):
        metadata = item["metadata"]

        print(f"\n--- 检索结果 {index} ---")
        print(f"文档 ID：{metadata.get('document_id')}")
        print(f"用户 ID：{metadata.get('user_id')}")
        print(f"版本号：V{metadata.get('version', 1)}")
        print(f"相似度：{item['similarity']:.4f}")
        print(f"内容：{item['content'][:200]}")

        assert metadata.get("user_id") == user_id, (
            "检索结果包含其他用户的数据"
        )

        assert int(metadata.get("version", 1)) == current_version, (
            "检索到了非最新版本的数据"
        )

    assert len(results) <= 4, "返回结果超过 top_k 限制"

    print("\nRAG 检索测试完成！")


if __name__ == "__main__":
    asyncio.run(main())
