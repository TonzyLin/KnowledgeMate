
import asyncio

from app.ingestion.document_service import find_document_by_hash


async def main():
    print("========== KnowledgeMate 重复文档检测测试 ==========")

    # 使用之前成功入库的文件指纹
    file_hash = (
        "4a10d00705bd503e26a805c6524f9a0a"
        "ab4dbe11c7cd12900785c5c09c040229"
    )

    user_id = "test_user"

    result = await find_document_by_hash(
        file_hash=file_hash,
        user_id=user_id,
    )

    if result:
        print("\n找到了已存在的文档！")
        print(f"文档 ID：{result['document_id']}")
        print(f"文件名称：{result['file_name']}")
        print(f"文件指纹：{result['file_hash']}")
    else:
        print("\n没有找到重复文档。")

    print("\n========== 测试完成 ==========")


if __name__ == "__main__":
    asyncio.run(main())
