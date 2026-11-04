
import asyncio
from pprint import pprint

from app.ingestion.rollback_service import rollback_document


async def main():
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"
    user_id = "test_user"

    # 将当前 V3 回滚到 V2
    result = await rollback_document(
        document_id=document_id,
        user_id=user_id,
        target_version=2,
    )

    print("\n文档回滚结果：")
    pprint(result)

    assert result["status"] == "success"
    assert result["restored_from_version"] == 2
    assert result["previous_version"] == 3
    assert result["new_version"] == 4

    print("\n文档回滚测试通过！")


if __name__ == "__main__":
    asyncio.run(main())
