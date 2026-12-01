from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class AgentRequest(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    ]

    max_steps: int | None = Field(default=None, ge=1, le=8)

    timeout: float | None = Field(default=None, ge=5.0, le=180.0)


class AgentToolInfo(BaseModel):
    name: str
    description: str
    read_only: bool
    parameters: dict


class AgentToolsResponse(BaseModel):
    tools: list[AgentToolInfo] = Field(default_factory=list)


class AgentStepResponse(BaseModel):
    index: int
    tool: str
    arguments: dict
    status: str
    summary: str
    duration_ms: float
    error: str | None = None


class AgentResponse(BaseModel):
    answer: str
    steps: list[AgentStepResponse] = Field(default_factory=list)
    tool_calls: int = 0
    elapsed_ms: float = 0.0
    stopped_reason: str | None = None
