"""
请求上下文（§8.1）。

用 contextvar 保存当前请求的 Trace ID，
使日志、异常处理、下游调用都能关联到同一次请求，
而无需在每层函数里透传参数。
"""

import contextvars


# 默认值 "-" 表示当前日志不在请求上下文中（如启动阶段、后台任务）
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id",
    default="-",
)


def set_request_id(request_id: str):
    """设置当前上下文的请求 ID，返回可用于重置的 token。"""

    return request_id_var.set(request_id)


def reset_request_id(token) -> None:
    """恢复上一个请求 ID。"""

    try:
        request_id_var.reset(token)
    except (ValueError, LookupError):
        # token 已在其他上下文使用，忽略即可
        pass


def get_request_id() -> str:
    """获取当前请求 ID。"""

    return request_id_var.get()
