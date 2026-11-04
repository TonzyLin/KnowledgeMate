import asyncio
from pprint import pprint

from app.ingestion.update_service import update_document


async def main():
    result = await update_document(
        file_path="data/test_document_v3.txt",
        document_id="8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4",
        user_id="test_user",
    )

    print("\nV3 更新结果：")
    pprint(result)

    assert result["status"] == "success"
    assert result["previous_version"] == 2
    assert result["new_version"] == 3

    print("\nV3 更新测试通过！")


if __name__ == "__main__":
    asyncio.run(main())