import asyncio
from pprint import pprint

from app.ingestion.document_service import (
    list_document_versions,
)


async def main():
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"
    user_id = "test_user"

    versions = await list_document_versions(
        document_id=document_id,
        user_id=user_id,
    )

    print("\n当前文档历史版本：")
    pprint(versions)

    version_numbers = [
        item["version"]
        for item in versions
    ]

    assert version_numbers == [3, 2], (
        f"预期历史版本为 [3, 2]，实际为 {version_numbers}"
    )

    assert versions[0]["file_name"] == "test_document_v3.txt"
    assert versions[1]["file_name"] == "test_document_v2.txt"

    print("\n历史版本保留验证通过！")


if __name__ == "__main__":
    asyncio.run(main())