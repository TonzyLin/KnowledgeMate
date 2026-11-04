
from app.rag.prompt_builder import build_rag_prompt


def test_prompt_contains_query_and_context():
    """验证 Prompt 包含用户问题和检索到的知识内容。"""

    query = "KnowledgeMate 项目新增了什么功能？"

    retrieved_documents = [
        {
            "id": "test-chunk-001",
            "content": "本版本新增了文档更新功能。",
            "metadata": {
                "document_id": "test-document-001",
                "version": 2,
            },
            "distance": 0.2,
            "similarity": 0.8,
        }
    ]

    prompt = build_rag_prompt(
        query=query,
        retrieved_documents=retrieved_documents,
    )

    assert query in prompt
    assert "本版本新增了文档更新功能。" in prompt
    assert "test-document-001" in prompt
    assert "2" in prompt

    print("测试通过：Prompt 正确包含用户问题和知识片段。")


def test_prompt_without_retrieved_documents():
    """验证没有检索结果时的 Prompt。"""

    prompt = build_rag_prompt(
        query="这是一个测试问题",
        retrieved_documents=[],
    )

    assert "这是一个测试问题" in prompt
    assert "没有检索到相关知识" in prompt
    assert "如果知识库没有相关内容" in prompt

    print("测试通过：无检索结果时的 Prompt 正确。")


def test_prompt_rejects_empty_query():
    """验证空问题会触发参数异常。"""

    try:
        build_rag_prompt(
            query=" ",
            retrieved_documents=[],
        )
    except ValueError:
        print("测试通过：空问题被正确拦截。")
    else:
        raise AssertionError("空问题应该触发 ValueError")


if __name__ == "__main__":
    test_prompt_contains_query_and_context()
    test_prompt_without_retrieved_documents()
    test_prompt_rejects_empty_query()

    print("\nPrompt Builder 全部测试完成！")
