"""
Agent 服务层（§7.1–§7.4）。

职责边界：
- 只负责「理解目标 -> 选择工具 -> 校验参数 -> 执行 -> 汇总」，
  不直接访问数据库，所有数据访问都通过工具完成。
- 与聊天 API 分离：聊天接口保持单轮 RAG，Agent 走独立入口。

安全约束：
- 用户身份由 API 层注入，模型无法通过参数覆盖。
- 仅允许只读工具，带副作用的工具在注册表层被拒绝。
- 有最大步数、最大执行时间与重复调用保护。
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field

from openai import AsyncOpenAI

from app.agent.registry import ToolContext, ToolRegistry, ToolResult
from app.agent.tools import build_registry
from app.config.settings import settings


logger = logging.getLogger(__name__)


# 默认最大执行步数
DEFAULT_MAX_STEPS = 5

# 默认整体超时（秒）
DEFAULT_TIMEOUT = 90.0

# 同一工具同样参数允许的重复次数
MAX_REPEATED_CALLS = 2

# 参数摘要写入日志的最大长度
ARG_LOG_CHARS = 300


SYSTEM_PROMPT = """你是 KnowledgeMate 的知识助手，可以帮助用户在自己上传的知识库中查找和总结信息。

【工具使用规则】
1. 需要事实依据时必须调用工具，不要凭常识回答知识库相关问题。
2. 优先使用 knowledge_search 了解有哪些资料；需要具体原文时用 chunk_lookup。
3. 用户问题明确且只需一次检索即可回答时，可以直接调用 knowledge_answer。
4. 不要用相同参数重复调用同一个工具；如果结果不足，换关键词或换工具。
5. 工具报错时，向用户说明缺少什么信息，不要编造结果。

【回答规则】
1. 只基于工具返回的内容回答，不得编造事实或引用。
2. 引用知识片段时，注明文件名和位置（页码/章节）以及 chunk_id。
3. 工具没有找到依据时，明确说明「知识库中未检索到相关内容」。
4. 用中文回答，结构清晰，先给结论再给依据。
"""


@dataclass
class AgentStep:
    """一次工具调用的可追踪记录。"""

    index: int
    tool: str
    arguments: dict
    status: str
    summary: str
    duration_ms: float
    error: str | None = None


@dataclass
class AgentRunState:
    """一次 Agent 执行的完整状态。"""

    question: str
    steps: list[AgentStep] = field(default_factory=list)
    tool_calls: int = 0
    started_at: float = field(default_factory=time.perf_counter)

    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self.started_at) * 1000, 2)

    def to_dict(self) -> dict:
        return {
            "question": self.question,
            "tool_calls": self.tool_calls,
            "steps": [asdict(step) for step in self.steps],
        }


def _summarize_arguments(arguments: str | dict | None) -> dict:
    """把工具参数收敛为可展示、可记录的摘要。"""

    if isinstance(arguments, dict):
        payload = arguments
    elif isinstance(arguments, str):
        try:
            payload = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            return {"raw": arguments[:ARG_LOG_CHARS]}
    else:
        return {}

    if not isinstance(payload, dict):
        return {}

    summary = {}

    for key, value in payload.items():
        if isinstance(value, str) and len(value) > ARG_LOG_CHARS:
            summary[key] = value[:ARG_LOG_CHARS] + "…"
        else:
            summary[key] = value

    return summary


async def _close_client(client: AsyncOpenAI | None) -> None:
    if client is None:
        return

    try:
        await client.close()
    except Exception:  # pragma: no cover - 关闭失败不影响主流程
        logger.debug("agent client close failed", exc_info=True)


class AgentService:
    """Agent 执行服务。"""

    def __init__(
        self,
        registry: ToolRegistry | None = None,
        max_steps: int = DEFAULT_MAX_STEPS,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.registry = registry or build_registry()
        self.max_steps = max_steps
        self.timeout = timeout

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------

    def list_tools(self) -> list[dict]:
        """返回工具清单，供前端展示能力范围。"""

        return [
            {
                "name": tool.name,
                "description": tool.description,
                "read_only": tool.read_only,
                "parameters": tool.args_model.model_json_schema(),
            }
            for tool in self.registry.all_tools()
        ]

    async def stream(
        self,
        question: str,
        user_id: str,
        max_steps: int | None = None,
        timeout: float | None = None,
    ) -> AsyncIterator[dict]:
        """
        流式执行 Agent，逐步产出事件。

        事件类型：
        - start:      开始执行，附带工具清单
        - status:     状态切换（thinking / summarizing）
        - tool_start: 工具调用开始
        - tool_end:   工具调用结束
        - token:      最终回答内容
        - done:       执行完成，附带步骤记录
        - error:      执行失败
        """

        question = (question or "").strip()

        if not question:
            yield {
                "type": "error",
                "error": {"code": "INVALID_ARGUMENT", "message": "问题不能为空"},
            }
            return

        if not isinstance(user_id, str) or not user_id.strip():
            yield {
                "type": "error",
                "error": {
                    "code": "INVALID_ARGUMENT",
                    "message": "user_id 不能为空",
                },
            }
            return

        steps_limit = max_steps or self.max_steps
        time_limit = timeout or self.timeout

        if steps_limit < 1:
            steps_limit = 1

        state = AgentRunState(question=question)
        context = ToolContext(user_id=user_id)

        yield {
            "type": "start",
            "question": question,
            "max_steps": steps_limit,
            "tools": [tool.name for tool in self.registry.all_tools()],
        }

        client = None
        call_counts: dict[str, int] = {}

        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]

        try:
            client = AsyncOpenAI(
                api_key=settings.dashscope_api_key,
                base_url=settings.dashscope_base_url,
                timeout=settings.model_timeout,
                max_retries=settings.model_max_retries,
            )

            tools_schema = self.registry.to_openai_tools()

            for step_index in range(1, steps_limit + 1):
                if state.elapsed_ms() > time_limit * 1000:
                    logger.info("Agent 超时，提前结束 step=%s", step_index)
                    break

                yield {
                    "type": "status",
                    "state": "thinking",
                    "step": step_index,
                    "elapsed_ms": state.elapsed_ms(),
                }

                response = await client.chat.completions.create(
                    model=settings.chat_model,
                    messages=messages,
                    tools=tools_schema,
                    tool_choice="auto",
                    temperature=0.2,
                )

                message = response.choices[0].message
                tool_calls = message.tool_calls or []

                if not tool_calls:
                    answer = (message.content or "").strip()

                    if not answer:
                        answer = "未能生成有效回答，请补充更具体的问题。"

                    yield {
                        "type": "token",
                        "content": answer,
                    }

                    yield {
                        "type": "done",
                        "answer": answer,
                        "steps": [asdict(step) for step in state.steps],
                        "tool_calls": state.tool_calls,
                        "elapsed_ms": state.elapsed_ms(),
                        "stopped_reason": "answered",
                    }

                    return

                messages.append({
                    "role": "assistant",
                    "content": message.content or "",
                    "tool_calls": [
                        tool_call.model_dump() for tool_call in tool_calls
                    ],
                })

                for tool_call in tool_calls:
                    name = tool_call.function.name
                    raw_arguments = tool_call.function.arguments
                    arguments_summary = _summarize_arguments(raw_arguments)

                    yield {
                        "type": "tool_start",
                        "step": step_index,
                        "tool": name,
                        "arguments": arguments_summary,
                        "elapsed_ms": state.elapsed_ms(),
                    }

                    # 重复调用保护：同工具同参数超过上限直接拒绝
                    call_key = (
                        f"{name}:"
                        + json.dumps(
                            arguments_summary,
                            ensure_ascii=False,
                            sort_keys=True,
                            default=str,
                        )
                    )

                    call_counts[call_key] = call_counts.get(call_key, 0) + 1

                    started = time.perf_counter()

                    if call_counts[call_key] > MAX_REPEATED_CALLS:
                        logger.warning(
                            "Agent 重复调用被拒绝 tool=%s", name
                        )

                        result = ToolResult(
                            ok=False,
                            summary=(
                                f"已拒绝重复调用 {name}：相同参数调用次数过多，"
                                "请换一种方式或直接回答"
                            ),
                            error="REPEATED_CALL",
                        )
                    else:
                        result = await self.registry.execute(
                            name=name,
                            raw_arguments=raw_arguments,
                            context=context,
                        )

                    duration_ms = round(
                        (time.perf_counter() - started) * 1000, 2
                    )

                    state.tool_calls += 1

                    state.steps.append(
                        AgentStep(
                            index=step_index,
                            tool=name,
                            arguments=arguments_summary,
                            status="success" if result.ok else "error",
                            summary=result.summary,
                            duration_ms=duration_ms,
                            error=result.error,
                        )
                    )

                    logger.info(
                        "agent tool: step=%s tool=%s status=%s "
                        "duration_ms=%s args=%s summary=%s",
                        step_index,
                        name,
                        "success" if result.ok else "error",
                        duration_ms,
                        json.dumps(
                            arguments_summary,
                            ensure_ascii=False,
                            default=str,
                        )[:ARG_LOG_CHARS],
                        result.summary[:200],
                    )

                    yield {
                        "type": "tool_end",
                        "step": step_index,
                        "tool": name,
                        "status": "success" if result.ok else "error",
                        "summary": result.summary,
                        "error": result.error,
                        "duration_ms": duration_ms,
                        "elapsed_ms": state.elapsed_ms(),
                    }

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result.to_json(),
                    })

            # 达到步数上限或超时：要求模型基于已有结果直接作答
            yield {
                "type": "status",
                "state": "summarizing",
                "elapsed_ms": state.elapsed_ms(),
            }

            messages.append({
                "role": "user",
                "content": (
                    "请基于以上工具执行结果，直接给出最终回答。"
                    "不要再调用工具；如果信息不足，请明确说明缺少什么。"
                ),
            })

            response = await client.chat.completions.create(
                model=settings.chat_model,
                messages=messages,
                temperature=0.2,
            )

            answer = (
                response.choices[0].message.content or ""
            ).strip()

            if not answer:
                answer = (
                    "已达到最大执行步数，但未能汇总出有效结论。"
                    "建议把问题拆得更具体一些。"
                )

            yield {
                "type": "token",
                "content": answer,
            }

            yield {
                "type": "done",
                "answer": answer,
                "steps": [asdict(step) for step in state.steps],
                "tool_calls": state.tool_calls,
                "elapsed_ms": state.elapsed_ms(),
                "stopped_reason": (
                    "timeout"
                    if state.elapsed_ms() > time_limit * 1000
                    else "max_steps"
                ),
            }

        except asyncio.CancelledError:
            logger.info("Agent 被取消")
            raise

        except Exception:
            logger.exception("Agent 执行失败")

            yield {
                "type": "error",
                "error": {
                    "code": "AGENT_ERROR",
                    "message": "智能助手执行失败，请稍后重试",
                },
                "steps": [asdict(step) for step in state.steps],
                "elapsed_ms": state.elapsed_ms(),
            }

        finally:
            await _close_client(client)


# 进程内复用的默认服务实例
default_agent_service = AgentService()
