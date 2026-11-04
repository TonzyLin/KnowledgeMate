
import asyncio

from app.ingestion.document_service import delete_document


async def main():
    # 替换成之前自动入库测试成功时打印的 document_id
    document_id = "568a0561-4036-4be1-b5ea-e646f47a0f18"

    user_id = "test_user"

    print("========== KnowledgeMate 文档删除测试 ==========")

    deleted_count = await delete_document(
        document_id=document_id,
        user_id=user_id,
    )

    print(f"文档 ID：{document_id}")
    print(f"用户 ID：{user_id}")
    print(f"删除 Chunk 数量：{deleted_count}")

    print("\n========== 删除测试完成 ==========")


if __name__ == "__main__":
    asyncio.run(main())
