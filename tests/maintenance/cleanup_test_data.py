import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config.settings import settings


async def main():
    engine = create_async_engine(settings.database_async_url)

    async with engine.begin() as conn:
        result = await conn.execute(
            text("""
                DELETE FROM knowledge_documents
                WHERE langchain_metadata ->> 'document_id' = :document_id
            """),
            {"document_id": "doc_001"},
        )

        print(f"已清理测试数据：{result.rowcount} 条")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())