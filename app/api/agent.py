"""
Agent API（§7.1、§7.5）。

与聊天接口分离，避免把 Agent 逻辑塞进 /chat。
所有工具执行都绑定当前登录用户，不接受客户端传入身份。
"""

import json
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.agent.service import default_agent_service
from app.schemas.agent import (
    AgentRequest,
    AgentResponse,
    AgentStepResponse,
    AgentToolsResponse,
)
from app.security.dependencies import get_current_user


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["Agent"])


@router.get("/tools", response_model=AgentToolsResponse)
async def list_agent_tools(
    user_id: str = Depends(get_current_user),
):
    """返回当前版本可用的只读工具清单。"""

    return AgentToolsResponse(
        tools=default_agent_service.list_tools(),
    )


@router.post("", response_model=AgentResponse)
async def run_agent(
    request: AgentRequest,
    user_id: str = Depends(get_current_user),
):
    """一次性执行 Agent，返回最终回答与完整步骤记录。"""

    answer = ""
    steps: list[dict] = []
    tool_calls = 0
    elapsed_ms = 0.0
    stopped_reason = None
    error_message = None

    async for event in default_agent_service.stream(
        question=request.question,
        user_id=user_id,
        max_steps=request.max_steps,
        timeout=request.timeout,
    ):
        event_type = event.get("type")

        if event_type == "token":
            answer += event.get("content") or ""
        elif event_type == "done":
            if not answer and isinstance(event.get("answer"), str):
                answer = event["answer"]
            steps = event.get("steps") or []
            tool_calls = event.get("tool_calls") or 0
            elapsed_ms = event.get("elapsed_ms") or 0.0
            stopped_reason = event.get("stopped_reason")
        elif event_type == "error":
            error = event.get("error") or {}
            error_message = error.get("message") or "智能助手执行失败"

    if error_message and not answer:
        answer = error_message

    return AgentResponse(
        answer=answer,
        steps=[AgentStepResponse(**step) for step in steps],
        tool_calls=tool_calls,
        elapsed_ms=elapsed_ms,
        stopped_reason=stopped_reason,
    )


@router.post("/stream")
async def stream_agent(
    request: AgentRequest,
    http_request: Request,
    user_id: str = Depends(get_current_user),
):
    """SSE 流式执行 Agent，逐步推送状态与工具调用过程。"""

    async def event_generator():
        try:
            async for event in default_agent_service.stream(
                question=request.question,
                user_id=user_id,
                max_steps=request.max_steps,
                timeout=request.timeout,
            ):
                # 客户端中断时停止执行，释放模型与工具资源
                if await http_request.is_disconnected():
                    logger.info("Agent 客户端已断开，停止执行")
                    break

                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        except Exception:
            logger.exception("Agent 流式执行失败")

            payload = {
                "type": "error",
                "error": {
                    "code": "AGENT_STREAM_ERROR",
                    "message": "智能助手执行失败，请稍后重试",
                },
            }

            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
