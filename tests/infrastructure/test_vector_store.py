
import asyncio

from langchain_core.documents import Document

from app.database.vector_store import (
    init_vector_table,
    get_vector_store,
)


async def main():
    print("========== 初始化向量数据表 ==========")

    # await init_vector_table()

    print("\n========== 创建 PGVectorStore ==========")

    vector_store = await get_vector_store()

    print("PGVectorStore 创建成功！")

    print("\n========== 写入第一条文档 ==========")

    documents = [
        Document(
            page_content="KnowledgeMate 是一个基于 LangChain、"
                         "PostgreSQL 和 pgvector 构建的 AI 知识库项目。",
            metadata={
                "source": "test_document.txt",
                "user_id": "test_user",
                "document_id": "doc_001",
                "chunk_index": 0,
            },
        )
    ]

    ids = await vector_store.aadd_documents(documents)

    print("写入成功！")
    print("Document IDs:", ids)

    print("\n========== 测试向量检索 ==========")

    results = await vector_store.asimilarity_search(
        "KnowledgeMate 使用什么技术构建？",
        k=3,
    )

    for index, doc in enumerate(results, start=1):
        print(f"\n结果 {index}:")
        print("内容:", doc.page_content)
        print("元数据:", doc.metadata)

    print("\n全部测试完成！")


if __name__ == "__main__":
    asyncio.run(main())
