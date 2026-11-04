"""
Agent 工具注册表（§7.1、§7.4）。

设计要点：
1. 每个工具用 Pydantic 模型声明参数，schema 由模型自动生成，
   避免「描述与实际校验不一致」。
2. 统一执行入口负责参数校验、异常收敛、结果序列化，
   工具实现只关心业务逻辑。
3. 只允许注册只读工具。任何带副作用的操作必须显式标记，
   当前版本会在执行前直接拒绝，防止模型绕过人工确认。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ValidationError


logger = logging.getLogger(__name__)


# 工具结果写入模型上下文的最大字符数，避免上下文爆炸
MAX_TOOL_RESULT_CHARS = 6000


@dataclass
class ToolContext:
    """工具执行上下文：由服务层注入，不接受模型传入。"""

    user_id: str


@dataclass
class ToolResult:
    ok: bool
    summary: str
    data: Any = None
    error: str | None = None

    def to_payload(self) -> dict:
        payload = {
            "ok": self.ok,
            "summary": self.summary,
        }

        if self.error:
            payload["error"] = self.error

        if self.data is not None:
            payload["data"] = self.data

        return payload

    def to_json(self) -> str:
        """序列化为工具消息内容，超长时截断并标注。"""

        try:
            text = json.dumps(
                self.to_payload(),
                ensure_ascii=False,
                default=str,
            )
        except (TypeError, ValueError):
            logger.warning("工具结果无法序列化，已降级为摘要")
            text = json.dumps(
                {"ok": self.ok, "summary": self.summary},
                ensure_ascii=False,
            )

        if len(text) > MAX_TOOL_RESULT_CHARS:
            return (
                text[:MAX_TOOL_RESULT_CHARS]
                + f"...(结果过长已截断，原始长度 {len(text)} 字符)"
            )

        return text


ToolHandler = Callable[[BaseModel, ToolContext], Awaitable[ToolResult]]


@dataclass
class AgentTool:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: ToolHandler
    read_only: bool = True

    def to_openai_schema(self) -> dict:
        schema = self.args_model.model_json_schema()

        # OpenAI function calling 只接受 object 顶层结构
        schema.pop("title", None)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
            },
        }


@dataclass
class ToolRegistry:
    """工具注册表，进程内单例使用。"""

    _tools: dict[str, AgentTool] = field(default_factory=dict)

    def register(self, tool: AgentTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"工具名称重复注册：{tool.name}")

        self._tools[tool.name] = tool

    def get(self, name: str) -> AgentTool | None:
        return self._tools.get(name)

    def all_tools(self) -> list[AgentTool]:
        return list(self._tools.values())

    def to_openai_tools(self) -> list[dict]:
        return [tool.to_openai_schema() for tool in self._tools.values()]

    async def execute(
        self,
        name: str,
        raw_arguments: str | dict | None,
        context: ToolContext,
    ) -> ToolResult:
        """
        统一执行入口。

        负责：
        1. 工具是否存在。
        2. 是否允许执行（只读校验）。
        3. 参数解析与校验。
        4. 异常收敛为结构化错误。
        """

        tool = self.get(name)

        if tool is None:
            return ToolResult(
                ok=False,
                summary=f"未知工具：{name}",
                error="TOOL_NOT_FOUND",
            )

        if not tool.read_only:
            # 带副作用的工具必须经过人工确认，当前版本一律拒绝
            logger.warning("拒绝执行非只读工具：%s", name)

            return ToolResult(
                ok=False,
                summary=f"工具 {name} 需要人工确认，当前不可直接执行",
                error="TOOL_REQUIRES_CONFIRMATION",
            )

        arguments = self._parse_arguments(raw_arguments)

        if isinstance(arguments, ToolResult):
            return arguments

        try:
            validated = tool.args_model.model_validate(arguments)
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(x) for x in error['loc'])}: {error['msg']}"
                for error in exc.errors()[:5]
            )

            logger.info("工具参数校验失败 name=%s detail=%s", name, details)

            return ToolResult(
                ok=False,
                summary=f"工具 {name} 参数不合法：{details}",
                error="INVALID_ARGUMENTS",
            )

        # 用户身份只来自上下文，模型无法覆盖
        try:
            result = await tool.handler(validated, context)
        except Exception:
            logger.exception("工具执行失败：%s", name)

            return ToolResult(
                ok=False,
                summary=f"工具 {name} 执行失败，请稍后重试",
                error="TOOL_EXECUTION_ERROR",
            )

        if not isinstance(result, ToolResult):
            logger.error("工具 %s 返回类型不合法", name)

            return ToolResult(
                ok=False,
                summary=f"工具 {name} 返回结果格式不正确",
                error="TOOL_BAD_RESULT",
            )

        return result

    @staticmethod
    def _parse_arguments(raw_arguments: str | dict | None) -> dict | ToolResult:
        if raw_arguments is None:
            return {}

        if isinstance(raw_arguments, dict):
            return raw_arguments

        if isinstance(raw_arguments, str):
            text = raw_arguments.strip()

            if not text:
                return {}

            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return ToolResult(
                    ok=False,
                    summary="工具参数不是合法 JSON",
                    error="INVALID_ARGUMENTS",
                )

            if not isinstance(parsed, dict):
                return ToolResult(
                    ok=False,
                    summary="工具参数必须是 JSON 对象",
                    error="INVALID_ARGUMENTS",
                )

            return parsed

        return ToolResult(
            ok=False,
            summary="无法识别的工具参数类型",
            error="INVALID_ARGUMENTS",
        )
