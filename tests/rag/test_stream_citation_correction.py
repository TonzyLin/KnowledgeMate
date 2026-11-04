"""
流式回答的非法引用自动修正测试。

约束：流式文本已逐字展示给前端，无法中途回收。
因此完成事件必须返回「清洗后的完整答案」，
前端在 done 时用该答案覆盖已显示内容。

这里验证：
1. done 事件的 answer 已移除不存在的引用编号。
2. 保留合法编号与正文中的年份等方括号内容。
3. 同时上报被移除的编号，便于前端提示。
"""

from types import SimpleNamespace

import pytest

from app.rag import chain


class FakeStream:
    def __init__(self, parts: list[str]) -> None:
        self.parts = parts

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        for part in self.parts:
            yield SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content=part),
                    )
                ]
            )


class FakeCompletions:
    def __init__(self, parts: list[str]) -> None:
        self.parts = parts

    async def create(self, **kwargs):
        return FakeStream(self.parts)


class FakeClient:
    def __init__(self, parts: list[str]) -> None:
        self.chat = SimpleNamespace(
            completions=FakeCompletions(parts),
        )
        self.closed = False

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def stub_chain(monkeypatch):
    document = {
        "id": "chunk-1",
        "content": "系统默认端口为 8000。",
        "metadata": {
            "document_id": "doc-1",
            "user_id": "user-1",
            "source": "guide.md",
            "version": 1,
            "chunk_index": 0,
            "char_start": 0,
            "char_end": 11,
        },
        "similarity": 0.9,
        "hybrid_score": 0.03,
    }

    async def fake_rewrite(query, conversation_history=None):
        return {
            "original_query": query,
            "rewritten_query": query,
            "rewrite_applied": False,
            "rewrite_error": None,
        }

    async def fake_retrieve(
        query,
        user_id,
        top_k=None,
        min_similarity=0.35,
        stats=None,
    ):
        return [dict(document)]

    async def fake_rerank(query, documents, top_n=5):
        result = []

        for index, item in enumerate(documents[:top_n], start=1):
            enriched = dict(item)
            enriched["rerank_score"] = 1.0 - index * 0.1
            enriched["rerank_rank"] = index
            result.append(enriched)

        return result

    monkeypatch.setattr(chain, "rewrite_query", fake_rewrite)
    monkeypatch.setattr(chain, "retrieve_documents", fake_retrieve)
    monkeypatch.setattr(chain, "rerank_documents", fake_rerank)


async def _collect(parts: list[str]) -> list[dict]:
    events = []

    async for event in chain.stream_answer(
        query="默认端口是多少？",
        user_id="user-1",
    ):
        events.append(event)

    return events


async def test_stream_done_returns_corrected_answer(monkeypatch, stub_chain):
    client = FakeClient([
        "系统默认端口为 8000",
        "。[1]",
        "另外可参考 [7] 与 2024 年的配置说明。",
    ])

    monkeypatch.setattr(chain, "AsyncOpenAI", lambda **kwargs: client)

    events = await _collect([])
    done = events[-1]

    assert done["type"] == "done"
    assert "[1]" in done["answer"]
    assert "[7]" not in done["answer"]
    assert "2024" in done["answer"]
    assert done["invalid_citations"] == [7]
    assert done["answer_corrected"] is True
    assert done["raw_answer"] and "[7]" in done["raw_answer"]
    assert client.closed is True


async def test_stream_done_keeps_valid_answer(monkeypatch, stub_chain):
    client = FakeClient(["系统默认端口为 8000。[1]"])

    monkeypatch.setattr(chain, "AsyncOpenAI", lambda **kwargs: client)

    done = (await _collect([]))[-1]

    assert done["answer"] == "系统默认端口为 8000。[1]"
    assert done["invalid_citations"] == []
    assert done["answer_corrected"] is False
    assert done["raw_answer"] is None


async def test_stream_tokens_are_still_streamed(monkeypatch, stub_chain):
    client = FakeClient(["第一段", "第二段"])

    monkeypatch.setattr(chain, "AsyncOpenAI", lambda **kwargs: client)

    events = await _collect([])

    token_events = [event for event in events if event["type"] == "token"]

    assert [event["content"] for event in token_events] == ["第一段", "第二段"]
    assert events[-1]["type"] == "done"
