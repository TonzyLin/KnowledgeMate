import asyncio

from app.ingestion.document_service import get_document_by_id


async def main():
    print("\n========== KnowledgeMate 文档详情测试 ==========")

    document = await get_document_by_id(
        document_id="8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4",
        user_id="test_user",
    )

    if document is None:
        print("没有找到文档")
    else:
        print("文档 ID：", document["document_id"])
        print("文件名称：", document["file_name"])
        print("文件指纹：", document["file_hash"])
        print("当前版本：", document["version"])

    print("\n========== 测试完成 ==========")


if __name__ == "__main__":
    asyncio.run(main())