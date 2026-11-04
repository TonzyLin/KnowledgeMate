import asyncio

from app.ingestion.document_service import (
    get_document_by_id,
    list_documents,
    count_document_version_chunks,
)


async def main():
    user_id = "test_user"
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"

    print("\n========== 更新后查询测试 ==========")

    # 1. 查询文档详情
    document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    print("\n文档详情：")
    print(document)

    # 2. 查询文档列表
    documents = await list_documents(user_id=user_id)

    print("\n文档列表：")
    for item in documents:
        print(item)

    # 3. 查询旧版本 Chunk 数量
    old_chunk_count = await count_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=1,
    )

    print(f"\n旧版本（版本 1）Chunk 数量：{old_chunk_count}")

    # 4. 查询新版本 Chunk 数量
    new_chunk_count = await count_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=2,
    )

    print(f"新版本（版本 2）Chunk 数量：{new_chunk_count}")

    # 5. 验证更新结果
    assert document is not None, "文档不存在"
    assert document["version"] == 2, "当前版本不是 2"
    assert old_chunk_count == 0, "旧版本没有完全删除"
    assert new_chunk_count == 1, "新版本 Chunk 数量不正确"
    assert len(documents) == 1, "文档列表出现重复记录"

    print("\n所有更新验证均已通过！")


if __name__ == "__main__":
    asyncio.run(main())