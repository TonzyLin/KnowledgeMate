"""
Agent 单元测试。

覆盖：
1. 工具注册表的参数校验、未知工具、非只读工具拒绝。
2. Agent 编排的最大步数、重复调用保护、工具失败不中断、模型异常收敛。

测试不访问数据库和外部模型：工具与模型均使用替身。
"""

import asyncio
from types import SimpleNamespace

import pytest
from pydantic import BaseModel, Field

from app.agent import service as service_module
from app.agent.registry import (
    AgentTool,
    ToolContext,
    ToolRegistry,
    ToolResult,
)
from app.agent.service import AgentService


# ============================================================
# 注册表
# ============================================================


class EchoArgs(BaseModel):
    text: str = Field(min_length=1, max_length=20)


async def _echo_handler(args: EchoArgs, context: ToolContext) -> ToolResult:
    return ToolResult(
        ok=True,
        summary=f"echo: {args.text}",
        data={"text": args.text, "user_id": context.user_id},
    )


def _build_echo_registry() -> ToolRegistry:
    registry = ToolRegistry()

    registry.register(
        AgentTool(
            name="echo",
            description="回声工具",
            args_model=EchoArgs,
            handler=_echo_handler,
        )
    )

    return registry


def test_registry_rejects_unknown_tool():
    registry = _build_echo_registry()

    result = asyncio.run(
        registry.execute("missing", {}, ToolContext(user_id="u1"))
    )

    assert result.ok is False
    assert result.error == "TOOL_NOT_FOUND"


def test_registry_validates_arguments():
    registry = _build_echo_registry()

    result = asyncio.run(
        registry.execute("echo", {"text": ""}, ToolContext(user_id="u1"))
    )

    assert result.ok is False
    assert result.error == "INVALID_ARGUMENTS"
    assert "text" in result.summary


def test_registry_rejects_bad_json():
    registry = _build_echo_registry()

    result = asyncio.run(
        registry.execute("echo", "not-json", ToolContext(user_id="u1"))
    )

    assert result.ok is False
    assert result.error == "INVALID_ARGUMENTS"


def test_registry_rejects_side_effect_tool():
    registry = ToolRegistry()

    registry.register(
        AgentTool(
            name="danger",
            description="有副作用的工具",
            args_model=EchoArgs,
            handler=_echo_handler,
            read_only=False,
        )
    )

    result = asyncio.run(
        registry.execute("danger", {"text": "x"}, ToolContext(user_id="u1"))
    )

    assert result.ok is False
    assert result.error == "TOOL_REQUIRES_CONFIRMATION"


def test_registry_passes_context_user_id():
    registry = _build_echo_registry()

    # 模型额外传入 user_id 不应覆盖上下文身份
    result = asyncio.run(
        registry.execute(
            "echo",
            {"text": "hi", "user_id": "attacker"},
            ToolContext(user_id="real-user"),
        )
    )

    assert result.ok is True
    assert result.data["user_id"] == "real-user"


def test_registry_openai_schema_shape():
    registry = _build_echo_registry()
    schema = registry.to_openai_tools()[0]

    assert schema["type"] == "function"
    assert schema["function"]["name"] == "echo"
    assert schema["function"]["parameters"]["type"] == "object"


def test_tool_result_truncates_long_payload():
    result = ToolResult(ok=True, summary="big", data={"text": "x" * 9000})
    payload = result.to_json()

    assert len(payload) < 9000
    assert "截断" in payload


# ============================================================
# 编排
# ============================================================


class FakeFunction:
    def __init__(self, name: str, arguments: str):
        self.name = name
        self.arguments = arguments


class FakeToolCall:
    def __init__(self, call_id: str, name: str, arguments: str):
        self.id = call_id
        self.type = "function"
        self.function = FakeFunction(name, arguments)

    def model_dump(self) -> dict:
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.function.name,
                "arguments": self.function.arguments,
            },
        }


def _message(content=None, tool_calls=None):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=content,
                    tool_calls=tool_calls,
                )
            )
        ]
    )


class FakeStream:
    def __init__(self, content: str) -> None:
        self._content = content

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        if self._content:
            yield SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content=self._content),
                    )
                ]
            )


class FakeCompletions:
    def __init__(self, script: list):
        self.script = list(script)

    async def create(self, **kwargs):
        item = self.script.pop(0) if self.script else _message(content="兜底")

        if isinstance(item, Exception):
            raise item

        # 最终回答阶段会以 stream=True 请求；其余调用直接返回整条消息
        if kwargs.get("stream"):
            content = item.choices[0].message.content or ""
            return FakeStream(content)

        return item


class FakeClient:
    def __init__(self, script: list):
        self.chat = SimpleNamespace(completions=FakeCompletions(script))


def _install_fake_client(monkeypatch, script: list) -> FakeClient:
    client = FakeClient(script)
    monkeypatch.setattr(
        service_module,
        "get_async_openai",
        lambda: client,
    )
    return client


async def _collect(agent: AgentService) -> list[dict]:
    return [
        event
        async for event in agent.stream(question="测试问题", user_id="u1")
    ]


def test_agent_runs_tool_then_answers(monkeypatch):
    client = _install_fake_client(
        monkeypatch,
        [
            _message(
                tool_calls=[
                    FakeToolCall("c1", "echo", '{"text": "hello"}')
                ]
            ),
            _message(content="最终回答"),
        ],
    )

    agent = AgentService(registry=_build_echo_registry())
    events = asyncio.run(_collect(agent))

    assert [event["type"] for event in events][:4] == [
        "start",
        "status",
        "tool_start",
        "tool_end",
    ]

    done = events[-1]

    assert done["type"] == "done"
    assert done["answer"] == "最终回答"
    assert done["tool_calls"] == 1
    assert done["steps"][0]["tool"] == "echo"
    assert done["steps"][0]["status"] == "success"
    assert done["stopped_reason"] == "answered"


def test_agent_stops_at_max_steps(monkeypatch):
    script = [
        _message(tool_calls=[FakeToolCall(f"c{i}", "echo", '{"text": "x"}')])
        for i in range(6)
    ]

    client = _install_fake_client(monkeypatch, script)

    agent = AgentService(
        registry=_build_echo_registry(),
        max_steps=2,
    )

    done = asyncio.run(_collect(agent))[-1]

    assert done["type"] == "done"
    assert done["stopped_reason"] == "max_steps"
    assert len(done["steps"]) == 2


def test_agent_rejects_repeated_calls(monkeypatch):
    _install_fake_client(
        monkeypatch,
        [
            _message(tool_calls=[FakeToolCall("a", "echo", '{"text": "same"}')]),
            _message(tool_calls=[FakeToolCall("b", "echo", '{"text": "same"}')]),
            _message(tool_calls=[FakeToolCall("c", "echo", '{"text": "same"}')]),
            _message(content="ok"),
        ],
    )

    agent = AgentService(
        registry=_build_echo_registry(),
        max_steps=3,
    )

    done = asyncio.run(_collect(agent))[-1]

    assert done["steps"][-1]["status"] == "error"
    assert done["steps"][-1]["error"] == "REPEATED_CALL"


def test_agent_survives_tool_failure(monkeypatch):
    registry = ToolRegistry()

    async def failing_handler(
        args: EchoArgs,
        context: ToolContext,
    ) -> ToolResult:
        raise RuntimeError("工具内部异常")

    registry.register(
        AgentTool(
            name="boom",
            description="总是失败",
            args_model=EchoArgs,
            handler=failing_handler,
        )
    )

    _install_fake_client(
        monkeypatch,
        [
            _message(tool_calls=[FakeToolCall("a", "boom", '{"text": "x"}')]),
            _message(content="工具失败了，我换个方式回答"),
        ],
    )

    agent = AgentService(registry=registry)
    done = asyncio.run(_collect(agent))[-1]

    assert done["type"] == "done"
    assert done["steps"][0]["status"] == "error"
    assert done["steps"][0]["error"] == "TOOL_EXECUTION_ERROR"
    assert done["answer"]


def test_agent_reports_model_error(monkeypatch):
    client = _install_fake_client(monkeypatch, [RuntimeError("模型挂了")])

    agent = AgentService(registry=_build_echo_registry())
    last = asyncio.run(_collect(agent))[-1]

    assert last["type"] == "error"
    assert last["error"]["code"] == "AGENT_ERROR"


def test_agent_rejects_empty_question():
    agent = AgentService(registry=_build_echo_registry())

    async def run():
        return [
            event
            async for event in agent.stream(question="   ", user_id="u1")
        ]

    events = asyncio.run(run())

    assert events[0]["type"] == "error"
    assert events[0]["error"]["code"] == "INVALID_ARGUMENT"


@pytest.mark.parametrize("max_steps", [1, 3])
def test_agent_respects_max_steps_bounds(monkeypatch, max_steps):
    script = [
        _message(tool_calls=[FakeToolCall(f"s{i}", "echo", f'{{"text": "v{i}"}}')])
        for i in range(6)
    ] + [_message(content="汇总完成")]

    _install_fake_client(monkeypatch, script)

    agent = AgentService(
        registry=_build_echo_registry(),
        max_steps=max_steps,
    )

    done = asyncio.run(_collect(agent))[-1]

    assert len(done["steps"]) <= max_steps
