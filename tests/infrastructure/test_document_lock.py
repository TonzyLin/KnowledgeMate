
import asyncio

from app.ingestion.document_lock import document_lock


async def worker(name: str):
    document_id = "8ad6a1d3-f6af-4bd1-8da2-fa09d230cdc4"
    user_id = "test_user"

    print(f"{name}：正在等待文档锁...")

    async with document_lock(
        document_id=document_id,
        user_id=user_id,
    ):
        print(f"{name}：成功获取文档锁")

        # 模拟持有锁期间的业务操作
        await asyncio.sleep(2)

        print(f"{name}：即将释放文档锁")


async def main():
    await asyncio.gather(
        worker("任务 A"),
        worker("任务 B"),
    )


if __name__ == "__main__":
    asyncio.run(main())
