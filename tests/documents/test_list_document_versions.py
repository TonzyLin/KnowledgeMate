import asyncio
from pprint import pprint

from app.ingestion.document_service import list_document_versions


async def main():
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"
    user_id = "test_user"

    versions = await list_document_versions(
        document_id=document_id,
        user_id=user_id,
    )

    print("\n文档历史版本：")
    pprint(versions)

    assert len(versions) >= 1, "没有查询到文档历史版本"

    # 验证版本号按降序排列
    version_numbers = [
        item["version"]
        for item in versions
    ]

    assert version_numbers == sorted(
        version_numbers,
        reverse=True,
    ), "版本没有按降序排列"

    # 验证当前已知的 V2
    assert versions[0]["version"] == 2, "最新版本不是 V2"

    print("\n历史版本查询测试通过！")


if __name__ == "__main__":
    asyncio.run(main())