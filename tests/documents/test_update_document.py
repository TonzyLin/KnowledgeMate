import asyncio
from pathlib import Path

from app.ingestion.update_service import update_document


async def main():
    # 获取项目根目录
    project_root = Path(__file__).resolve().parent.parent

    # 第二版测试文档路径
    file_path = project_root / "data" / "test_document_v2.txt"

    # 已经入库的原始文档 ID
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"

    # 测试用户 ID
    user_id = "test_user"

    result = await update_document(
        file_path=str(file_path),
        document_id=document_id,
        user_id=user_id,
    )

    print("\n文档更新结果：")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())