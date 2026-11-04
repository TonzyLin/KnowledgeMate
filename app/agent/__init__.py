"""
Agent 模块。

对外暴露注册表与服务，避免调用方直接依赖工具实现细节。
"""

from app.agent.registry import (
    AgentTool,
    ToolContext,
    ToolRegistry,
    ToolResult,
)
from app.agent.service import AgentService, default_agent_service
from app.agent.tools import build_registry


__all__ = [
    "AgentTool",
    "ToolContext",
    "ToolRegistry",
    "ToolResult",
    "AgentService",
    "default_agent_service",
    "build_registry",
]
