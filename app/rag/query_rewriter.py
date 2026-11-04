"""
查询理解与改写（§5.1）。

设计原则：
1. 只在「多轮对话 + 存在指代/省略」时改写，简单查询不额外调用模型。
2. 永远保留原始问题，改写结果单独返回，便于日志与评估对比。
3. 改写失败（超时、限流、返回异常）一律回退到原始问题，不阻断问答。
4. 改写只做「补全指代、补全省略」，不允许改变用户意图或引入新主题。
"""

import logging

from openai import AsyncOpenAI

from app.config.settings import settings


logger = logging.getLogger(__name__)


# 指代词 / 省略式追问的标志
_REFERENCE_TOKENS = (
    "它",
    "他",
    "她",
    "这个",
    "那个",
    "这些",
    "那些",
    "这种",
    "那种",
    "上面",
    "上述",
    "前面",
    "刚才",
    "之前",
    "该",
    "其",
    "此",
    "继续",
    "还有",
    "另外",
    "再",
    "呢",
)

# 短问题阈值：低于该长度通常依赖上下文
_SHORT_QUERY_LENGTH = 12

# 长问题阈值：超过该长度且不含指代词，视为自洽问题，不改写
_LONG_QUERY_LENGTH = 40

# 改写结果长度上限，防止模型输出失控
_MAX_REWRITTEN_LENGTH = 500


def should_rewrite(
    query: str,
    conversation_history: list[dict] | None,
) -> bool:
    """
    判断是否需要执行查询改写。

    只有同时满足以下条件才改写：
    1. 开启查询改写配置。
    2. 存在有效的历史对话（首轮无上下文，改写没有意义）。
    3. 问题较短，或包含明显指代词。
    """

    if not settings.query_rewrite_enabled:
        return False

    if not isinstance(query, str) or not query.strip():
        return False

    if not conversation_history:
        return False

    # 历史里必须至少有一条用户消息，否则没有可补全的依据
    has_user_turn = any(
        isinstance(message, dict) and message.get("role") == "user"
        for message in conversation_history
    )

    if not has_user_turn:
        return False

    normalized = query.strip()

    if len(normalized) <= _SHORT_QUERY_LENGTH:
        return True

    if any(token in normalized for token in _REFERENCE_TOKENS):
        # 长句且带指代词：仍可能是自洽问题，交给长度规则兜底
        return len(normalized) <= _LONG_QUERY_LENGTH * 2

    return False


def _build_history_text(
    conversation_history: list[dict] | None,
    limit: int = 6,
) -> str:
    """把历史对话拼成改写提示词所需的文本。"""

    parts = []

    for message in (conversation_history or [])[-limit:]:
        if not isinstance(message, dict):
            continue

        role = message.get("role")
        content = message.get("content")

        if role not in ("user", "assistant"):
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        role_name = "用户" if role == "user" else "助手"

        # 助手回复通常很长，只保留前 300 字用于理解主题
        text = content.strip()[:300]

        parts.append(f"{role_name}：{text}")

    return "\n".join(parts)


def _build_rewrite_prompt(
    query: str,
    conversation_history: list[dict] | None,
) -> str:
    history = _build_history_text(conversation_history)

    return f"""你是一个查询改写助手。请把用户的最新问题改写成一个可以独立检索的完整问题。

【历史对话】
{history}

【最新问题】
{query.strip()}

【改写规则】
1. 只补全指代（如「它」「这个」）和省略的主语/对象，不要添加历史中没有的信息。
2. 不要改变用户的原始意图，不要引入新的主题。
3. 不要回答问题，只输出改写后的问题本身。
4. 如果最新问题本身已经完整、无需改写，原样输出。
5. 只输出一行文本，不要解释、不要加引号、不要加编号。

【改写结果】"""


def _clean_rewritten(text: str) -> str:
    """清洗模型输出：去掉引号、编号、多余换行。"""

    cleaned = (text or "").strip()

    if not cleaned:
        return ""

    # 只取第一段有效内容
    cleaned = cleaned.split("\n")[0].strip()

    # 去掉常见的包裹符号
    for prefix in ("改写结果：", "改写后的问题：", "问题："):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()

    cleaned = cleaned.strip("\"'“”‘’「」")

    return cleaned.strip()


async def rewrite_query(
    query: str,
    conversation_history: list[dict] | None = None,
) -> dict:
    """
    执行可选的查询改写。

    返回：
        {
            "original_query": 原始问题,
            "rewritten_query": 用于检索的问题（失败时等于原始问题）,
            "rewrite_applied": 是否真正改写了,
            "rewrite_error": 失败原因（成功为 None）,
        }
    """

    result = {
        "original_query": query if isinstance(query, str) else "",
        "rewritten_query": query if isinstance(query, str) else "",
        "rewrite_applied": False,
        "rewrite_error": None,
    }

    if not should_rewrite(query, conversation_history):
        return result

    client = None

    try:
        client = AsyncOpenAI(
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
            timeout=settings.query_rewrite_timeout,
            max_retries=settings.model_max_retries,
        )

        response = await client.chat.completions.create(
            model=settings.query_rewrite_model or settings.chat_model,
            messages=[
                {
                    "role": "user",
                    "content": _build_rewrite_prompt(
                        query,
                        conversation_history,
                    ),
                }
            ],
            temperature=0.0,
        )

        raw = response.choices[0].message.content or ""
        rewritten = _clean_rewritten(raw)

        if not rewritten:
            result["rewrite_error"] = "模型返回空改写结果"
            return result

        if len(rewritten) > _MAX_REWRITTEN_LENGTH:
            result["rewrite_error"] = "改写结果过长，已回退原始问题"
            return result

        # 改写没有变化时视为未改写，便于统计真实改写率
        if rewritten == query.strip():
            result["rewritten_query"] = query.strip()
            return result

        result["rewritten_query"] = rewritten
        result["rewrite_applied"] = True

        logger.info(
            "query_rewrite applied: original=%r rewritten=%r",
            query,
            rewritten,
        )

        return result

    except Exception as exc:
        # 改写属于增强能力，任何异常都不得阻断问答
        logger.warning("query_rewrite failed, fallback to original: %s", exc)

        result["rewrite_error"] = f"{type(exc).__name__}: {exc}"
        return result

    finally:
        if client is not None:
            try:
                await client.close()
            except Exception:  # pragma: no cover - 关闭失败不影响主流程
                logger.debug("query_rewrite client close failed", exc_info=True)
