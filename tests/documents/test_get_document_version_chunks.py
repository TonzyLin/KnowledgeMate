import asyncio
from pprint import pprint

from app.ingestion.document_service import (
    get_document_version_chunks,
)


async def main():
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"
    user_id = "test_user"
    version = 2

    chunks = await get_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=version,
    )

    print("\n历史版本 Chunk 内容：")
    pprint(chunks)

    assert len(chunks) == 1, (
        f"预期 V2 有 1 个 Chunk，实际得到 {len(chunks)} 个"
    )

    assert chunks[0]["content"], "Chunk 内容为空"

    metadata = chunks[0]["langchain_metadata"]

    assert metadata["document_id"] == document_id
    assert metadata["user_id"] == user_id
    assert int(metadata["version"]) == version

    print("\n历史版本 Chunk 读取测试通过！")


if __name__ == "__main__":
    asyncio.run(main())