from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.models.chat_message import ChatMessage


class ConversationRepository:

    @staticmethod
    async def create(
        db: AsyncSession,
        user_id: str,
        title: str = "新对话",
    ) -> Conversation:
        conversation = Conversation(
            user_id=user_id,
            title=title,
        )

        db.add(conversation)
        await db.flush()

        return conversation

    @staticmethod
    async def get_by_id(
        db: AsyncSession,
        conversation_id: str,
        user_id: str,
    ) -> Conversation | None:
        result = await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )

        return result.scalar_one_or_none()

    @staticmethod
    async def list_by_user(
        db: AsyncSession,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Conversation]:
        result = await db.execute(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
            .offset(offset)
            .limit(limit)
        )

        return list(result.scalars().all())

    @staticmethod
    async def get_messages(
        db: AsyncSession,
        conversation_id: str,
    ) -> list[ChatMessage]:
        result = await db.execute(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation_id
            )
            .order_by(ChatMessage.sequence.asc())
        )

        return list(result.scalars().all())

    @staticmethod
    async def get_next_sequence(
        db: AsyncSession,
        conversation_id: str,
    ) -> int:
        result = await db.execute(
            select(func.max(ChatMessage.sequence)).where(
                ChatMessage.conversation_id == conversation_id
            )
        )

        current = result.scalar_one_or_none()

        return (current or 0) + 1

    @staticmethod
    async def add_message(
        db: AsyncSession,
        conversation_id: str,
        role: str,
        content: str,
        sequence: int,
        sources: list | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            conversation_id=conversation_id,
            role=role,
            content=content,
            sequence=sequence,
            sources=sources,
        )

        db.add(message)
        await db.flush()

        return message

    @staticmethod
    async def update_title(
        db: AsyncSession,
        conversation_id: str,
        user_id: str,
        title: str,
    ) -> Conversation | None:
        """
        只更新标题。

        `updated_at=Conversation.updated_at` 是刻意写的：
        SQLAlchemy 的 onupdate 只在 UPDATE 未包含该列时生效，
        而「最近对话」按 updated_at 倒序，
        改名不应该把会话顶到最前面。
        """
        result = await db.execute(
            update(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
            .values(
                title=title,
                updated_at=Conversation.updated_at,
            )
            .returning(Conversation)
        )

        return result.scalar_one_or_none()

    @staticmethod
    async def delete(
        db: AsyncSession,
        conversation: Conversation,
    ) -> None:
        await db.delete(conversation)
        await db.flush()