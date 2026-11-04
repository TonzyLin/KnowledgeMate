
import asyncio
from pathlib import Path

from app.ingestion.ingestion_service import ingest_document


# 获取项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent

# 测试文件路径
TEST_FILE = PROJECT_ROOT / "data" / "test_document.txt"


async def main():
    print("========== KnowledgeMate 文档自动入库测试 ==========")

    if not TEST_FILE.exists():
        raise FileNotFoundError(f"测试文件不存在：{TEST_FILE}")

    print(f"\n测试文件：{TEST_FILE.name}")

    result = await ingest_document(
        file_path=str(TEST_FILE),
        user_id="test_user",
    )

    print("\n========== 入库结果 ==========")
    print("状态：", result["status"])
    print("文档 ID：", result["document_id"])
    print("文件名称：", result["file_name"])
    print("分块数量：", result["chunk_count"])
    print("文件指纹：", result["file_hash"])
    print("提示信息：", result.get("message", ""))
    print("\n========== 测试完成 ==========")


if __name__ == "__main__":
    asyncio.run(main())
