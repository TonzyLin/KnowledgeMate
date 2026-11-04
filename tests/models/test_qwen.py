
import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

# 读取 .env
load_dotenv()

API_KEY = os.getenv("DASHSCOPE_API_KEY")
BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL",
    "https://dashscope.aliyuncs.com/compatible-mode/v1"
)

CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen3.8-max")
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "qwen3.7-text-embedding-flash"
)


def test_chat_model():
    print("\n========== 测试 Chat Model ==========")

    model = ChatOpenAI(
        model=CHAT_MODEL,
        api_key=API_KEY,
        base_url=BASE_URL,
        temperature=0.3,
        timeout=30,
        max_retries=1,
    )

    response = model.invoke("请用一句话介绍你自己。")

    print("模型回答：")
    print(response.content)
    print("Chat Model 测试成功！")


def test_embedding_model():
    print("\n========== 测试 Embedding Model ==========")

    embeddings = OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=API_KEY,
        base_url=BASE_URL,
        timeout=30,
        max_retries=1,

        # 关键配置：直接发送原始文本给百炼
        check_embedding_ctx_length=False,
    )

    vector = embeddings.embed_query("KnowledgeMate 是一个 AI 知识库项目。")

    print("向量维度：", len(vector))
    print("向量前 5 个值：", vector[:5])
    print("Embedding Model 测试成功！")


if __name__ == "__main__":
    if not API_KEY:
        raise ValueError("没有读取到 DASHSCOPE_API_KEY，请检查 .env")

    try:
        test_chat_model()
    except Exception as e:
        print("\nChat Model 测试失败：", repr(e))

    try:
        test_embedding_model()
    except Exception as e:
        print("\nEmbedding Model 测试失败：", repr(e))
