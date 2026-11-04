import asyncio

from app.rag import retriever


async def main():
    print("正在测试 Embedding API 连接...")

    try:
        embedding = await retriever.embeddings.aembed_query(
            "这是一个 Embedding API 连通性测试"
        )

        print("API 调用成功")
        print(f"向量维度：{len(embedding)}")
        print(f"前 5 个数值：{embedding[:5]}")

    except Exception as exc:
        print("API 调用失败")
        print(f"错误类型：{type(exc).__name__}")
        print(f"错误信息：{exc}")
        raise


if __name__ == "__main__":
    asyncio.run(main())