
import logging
from datetime import datetime, timezone
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import AsyncSessionLocal
from app.models.conversation import Conversation
from app.repositories.conversation_repository import ConversationRepository
from app.rag.chain import generate_answer, stream_answer
from app.schemas.chat import SourceResponse


logger = logging.getLogger(__name__)


class ChatService:

    @staticmethod
    def _build_history(messages, limit: int = 10) -> list[dict]:
        """将数据库消息转换为 RAG Prompt 所需的历史格式。"""

        return [
            {
                "role": message.role,
                "content": message.content,
            }
            for message in messages[-limit:]
            if message.role in ("user", "assistant")
        ]

    @staticmethod
    def _build_sources(raw_sources: list[dict]) -> list[dict]:
        """
        统一构建完整的知识来源信息。

        使用 SourceResponse 校验并透传全部字段，
        避免手工枚举字段时遗漏新增的定位信息。
        """

        sources = []

        for source in raw_sources or []:
            if not isinstance(source, dict):
                continue

            try:
                model = SourceResponse(**source)
            except Exception:
                # 单个来源字段异常不应影响整次问答
                continue

            sources.append(model.model_dump(exclude_none=True))

        return sources

    @staticmethod
    async def _get_or_create_conversation(
        db: AsyncSession,
        user_id: str,
        conversation_id: str | None,
        question: str,
    ) -> tuple[Conversation, list[dict]]:
        """获取已有会话或创建新会话，并加载此前的对话历史。"""

        if conversation_id:
            conversation = await ConversationRepository.get_by_id(
                db=db,
                conversation_id=conversation_id,
                user_id=user_id,
            )

            if not conversation:
                raise ValueError("会话不存在或无权访问")

            messages = await ConversationRepository.get_messages(
                db=db,
                conversation_id=conversation.id,
            )

            history = ChatService._build_history(messages)

            return conversation, history

        title = question.strip().replace("\n", " ")[:50] or "新对话"

        conversation = await ConversationRepository.create(
            db=db,
            user_id=user_id,
            title=title,
        )

        return conversation, []

    @staticmethod
    async def ask(
        db: AsyncSession,
        question: str,
        user_id: str,
        top_k: int = 5,
        conversation_id: str | None = None,
    ) -> dict:
        """普通问答：读取历史、调用 RAG、保存用户问题和 AI 回答。"""

        try:
            conversation, history = (
                await ChatService._get_or_create_conversation(
                    db=db,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    question=question,
                )
            )

            user_sequence = await ConversationRepository.get_next_sequence(
                db=db,
                conversation_id=conversation.id,
            )

            await ConversationRepository.add_message(
                db=db,
                conversation_id=conversation.id,
                role="user",
                content=question,
                sequence=user_sequence,
            )

            result = await generate_answer(
                query=question,
                user_id=user_id,
                top_k=top_k,
                conversation_history=history,
            )

            if result.get("status") != "success":
                error = result.get("error") or {}

                raise RuntimeError(
                    error.get("message", "RAG 问答处理失败")
                )

            answer = result.get("answer") or ""

            # 保留完整的 RAG 来源信息
            sources = ChatService._build_sources(
                result.get("sources") or []
            )

            assistant_sequence = user_sequence + 1

            await ConversationRepository.add_message(
                db=db,
                conversation_id=conversation.id,
                role="assistant",
                content=answer,
                sequence=assistant_sequence,
                sources=sources,
            )

            conversation.updated_at = datetime.now(timezone.utc)

            await db.commit()

            return {
                "answer": answer,
                "conversation_id": conversation.id,
                "sources": sources,
                "grounded": bool(result.get("grounded", True)),
                "no_evidence": bool(result.get("no_evidence", False)),
                "invalid_citations": result.get("invalid_citations") or [],
                "query_rewrite": result.get("query_rewrite") or {},
                "retrieval_stats": result.get("retrieval_stats") or {},
            }

        except Exception:
            await db.rollback()
            raise

    @staticmethod
    async def ask_stream(
        db: AsyncSession | None,
        question: str,
        user_id: str,
        top_k: int = 5,
        conversation_id: str | None = None,
    ) -> AsyncIterator[dict]:
        """
        流式问答：

        1. 创建或获取会话并保存用户问题（短事务，随即释放数据库连接）。
        2. 逐步返回模型生成内容。
        3. 收到 done 事件后打开短事务保存完整 AI 回答和来源。
        """

        resolved_conversation_id: str | None = None
        user_sequence: int | None = None
        history: list[dict] = []

        try:
            async def _prepare(session: AsyncSession) -> tuple[str, list[dict], int]:
                conversation, conv_history = (
                    await ChatService._get_or_create_conversation(
                        db=session,
                        user_id=user_id,
                        conversation_id=conversation_id,
                        question=question,
                    )
                )

                seq = await ConversationRepository.get_next_sequence(
                    db=session,
                    conversation_id=conversation.id,
                )

                await ConversationRepository.add_message(
                    db=session,
                    conversation_id=conversation.id,
                    role="user",
                    content=question,
                    sequence=seq,
                )

                conversation.updated_at = datetime.now(timezone.utc)
                await session.commit()
                return conversation.id, conv_history, seq

            if db is not None:
                try:
                    resolved_conversation_id, history, user_sequence = (
                        await _prepare(db)
                    )
                except Exception:
                    await db.rollback()
                    raise
            else:
                async with AsyncSessionLocal() as session:
                    try:
                        resolved_conversation_id, history, user_sequence = (
                            await _prepare(session)
                        )
                    except Exception:
                        await session.rollback()
                        raise

            yield {
                "type": "conversation",
                "conversation_id": resolved_conversation_id,
            }

            async for event in stream_answer(
                query=question,
                user_id=user_id,
                top_k=top_k,
                conversation_history=history,
            ):
                if event.get("type") == "done":
                    answer = event.get("answer") or ""

                    # 保留完整的 RAG 来源信息
                    sources = ChatService._build_sources(
                        event.get("sources") or []
                    )

                    assistant_sequence = user_sequence + 1

                    async def _save_assistant(session: AsyncSession) -> None:
                        await ConversationRepository.add_message(
                            db=session,
                            conversation_id=resolved_conversation_id,
                            role="assistant",
                            content=answer,
                            sequence=assistant_sequence,
                            sources=sources,
                        )

                        conv = await ConversationRepository.get_by_id(
                            db=session,
                            conversation_id=resolved_conversation_id,
                            user_id=user_id,
                        )
                        if conv is not None:
                            conv.updated_at = datetime.now(timezone.utc)

                        await session.commit()

                    if db is not None:
                        try:
                            await _save_assistant(db)
                        except Exception:
                            await db.rollback()
                            raise
                    else:
                        async with AsyncSessionLocal() as session:
                            try:
                                await _save_assistant(session)
                            except Exception:
                                await session.rollback()
                                raise

                    yield {
                        **event,
                        "conversation_id": resolved_conversation_id,
                        "sources": sources,
                    }

                else:
                    yield {
                        **event,
                        "conversation_id": resolved_conversation_id,
                    }

        except ValueError as exc:
            logger.warning("流式问答参数或会话错误: %s", exc)

            yield {
                "type": "error",
                "error": {
                    "code": "INVALID_ARGUMENT",
                    "message": str(exc),
                },
                "conversation_id": resolved_conversation_id,
            }

        except Exception:
            logger.exception("流式问答处理失败")

            yield {
                "type": "error",
                "error": {
                    "code": "CHAT_STREAM_ERROR",
                    "message": "流式问答处理失败，请稍后重试",
                },
                "conversation_id": resolved_conversation_id,
            }
