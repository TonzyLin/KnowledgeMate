import asyncio

from app.ingestion.document_service import list_documents


async def main():
    print("\n========== KnowledgeMate 文档列表测试 ==========")

    user_id = "test_user"

    documents = await list_documents(user_id)

    print(f"\n用户 ID：{user_id}")
    print(f"文档数量：{len(documents)}")

    for index, document in enumerate(documents, start=1):
        print(f"\n---------- 文档 {index} ----------")
        print("文档 ID：", document["document_id"])
        print("文件名称：", document["file_name"])
        print("文件指纹：", document["file_hash"])
        print("当前版本：", document["version"])
        print("Chunk 数量：", document["chunk_count"])

    print("\n========== 测试完成 ==========")


if __name__ == "__main__":
    asyncio.run(main())