import asyncio

from app.ingestion.document_service import delete_document_version


async def main():
    print("\n========== 文档版本删除测试 ==========")

    deleted_count = await delete_document_version(
        document_id="8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4",
        user_id="test_user",
        version=999,
    )

    print("指定删除版本：999")
    print("实际删除 Chunk 数量：", deleted_count)

    if deleted_count == 0:
        print("测试通过：没有误删现有文档")
    else:
        print("请检查删除结果")

    print("\n========== 测试完成 ==========")


if __name__ == "__main__":
    asyncio.run(main())