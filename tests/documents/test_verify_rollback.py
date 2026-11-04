
import asyncio
from pprint import pprint

from app.ingestion.document_service import (
    list_document_versions,
    get_document_version_chunks,
)


async def main():
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"
    user_id = "test_user"

    # 1. 查询全部历史版本
    versions = await list_document_versions(
        document_id=document_id,
        user_id=user_id,
    )

    print("\n当前历史版本：")
    pprint(versions)

    version_numbers = [
        item["version"] for item in versions
    ]

    assert version_numbers == [4, 3, 2], (
        f"预期版本为 [4, 3, 2]，实际为 {version_numbers}"
    )

    # 2. 分别读取 V2 和 V4
    v2_chunks = await get_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=2,
    )

    v4_chunks = await get_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=4,
    )

    assert len(v2_chunks) == len(v4_chunks), (
        "V2 和 V4 的 Chunk 数量不一致"
    )

    # 3. 比较每个 Chunk 的文本内容
    v2_contents = [
        chunk["content"] for chunk in v2_chunks
    ]

    v4_contents = [
        chunk["content"] for chunk in v4_chunks
    ]

    assert v2_contents == v4_contents, (
        "V4 内容与 V2 不一致"
    )

    # 4. 检查回滚元数据
    for chunk in v4_chunks:
        metadata = chunk["langchain_metadata"]

        assert metadata["version"] == 4
        assert metadata["rollback_from_version"] == 2
        assert metadata["operation"] == "rollback"

    print("\nV2 和 V4 内容完全一致。")
    print("V4 回滚元数据验证通过。")
    print("\n所有回滚验证均已通过！")


if __name__ == "__main__":
    asyncio.run(main())
