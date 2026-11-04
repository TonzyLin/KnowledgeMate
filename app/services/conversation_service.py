from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.conversation_repository import (
    ConversationRepository,
)


class ConversationService:

    @staticmethod
    async def create_conversation(
        db: AsyncSession,
        user_id: str,
        title: str = "新对话",
    ) -> dict:
        conversation = await ConversationRepository.create(
            db=db,
            user_id=user_id,
            title=title,
        )

        await db.commit()
        await db.refresh(conversation)

        return {
            "conversation_id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at,
        }

    @staticmethod
    async def list_conversations(
        db: AsyncSession,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        conversations = await ConversationRepository.list_by_user(
            db=db,
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

        return [
            {
                "conversation_id": item.id,
                "title": item.title,
                "created_at": item.created_at,
                "updated_at": item.updated_at,
            }
            for item in conversations
        ]

    @staticmethod
    async def get_history(
        db: AsyncSession,
        conversation_id: str,
        user_id: str,
    ) -> dict:
        conversation = await ConversationRepository.get_by_id(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if not conversation:
            raise ValueError("会话不存在")

        messages = await ConversationRepository.get_messages(
            db=db,
            conversation_id=conversation_id,
        )

        return {
            "conversation_id": conversation.id,
            "title": conversation.title,
            "messages": [
                {
                    "message_id": message.id,
                    "role": message.role,
                    "content": message.content,
                    "sources": message.sources or [],
                    "sequence": message.sequence,
                    "created_at": message.created_at,
                }
                for message in messages
            ],
        }

    @staticmethod
    async def update_conversation_title(
        db: AsyncSession,
        conversation_id: str,
        user_id: str,
        title: str,
    ) -> dict:
        """
        重命名会话。

        只改标题，不回写 updated_at：
        列表按「最近活跃」倒序，改名不应该把会话顶到最前面。
        """
        normalized = (title or "").strip()

        if not normalized:
            raise ValueError("会话标题不能为空")

        conversation = await ConversationRepository.update_title(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
            title=normalized,
        )

        if not conversation:
            raise ValueError("会话不存在")

        await db.commit()
        await db.refresh(conversation)

        return {
            "conversation_id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at,
        }

    @staticmethod
    async def delete_conversation(
        db: AsyncSession,
        conversation_id: str,
        user_id: str,
    ) -> None:
        conversation = await ConversationRepository.get_by_id(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if not conversation:
            raise ValueError("会话不存在")

        await ConversationRepository.delete(db, conversation)
        await db.commit()