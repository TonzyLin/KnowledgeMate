"""
会话重命名测试。

覆盖：
1. 标题首尾空白被清理；
2. 改名不改变 updated_at（列表按最近活跃排序，改名不该置顶）；
3. 空标题被拒绝；
4. 不存在 / 非本人会话被拒绝；
5. 改名后列表返回新标题。

每个用例自建 engine（NullPool）并显式 dispose：
`AsyncSessionLocal` 是进程级单例，绑定在首次导入的事件循环上，
而 pytest 用例各自 `asyncio.run()` 新建循环，复用会报
"Event loop is closed"。
"""

import asyncio

from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.config.settings import settings
from app.repositories.conversation_repository import ConversationRepository
from app.services.conversation_service import ConversationService


USER_ID = "8672452a-8255-4c59-a153-4bd83664fd59"
OTHER_USER_ID = "00000000-0000-0000-0000-0000000000ff"


def run_with_db(scenario):
    """在独立 engine 上执行 scenario(db)，结束后释放连接。"""

    async def runner():
        engine = create_async_engine(
            settings.database_async_url,
            poolclass=NullPool,
        )
        factory = async_sessionmaker(engine, expire_on_commit=False)

        try:
            async with factory() as db:
                return await scenario(db)
        finally:
            await engine.dispose()

    return asyncio.run(runner())


async def create_conversation(db, title: str = "原始标题") -> str:
    conversation = await ConversationRepository.create(
        db=db,
        user_id=USER_ID,
        title=title,
    )
    await db.commit()

    return conversation.id


async def cleanup_conversation(db, conversation_id: str) -> None:
    conversation = await ConversationRepository.get_by_id(
        db=db,
        conversation_id=conversation_id,
        user_id=USER_ID,
    )

    if conversation:
        await ConversationRepository.delete(db, conversation)
        await db.commit()


def test_rename_strips_title_and_keeps_updated_at():
    async def scenario(db):
        conversation_id = await create_conversation(db)

        before = await ConversationRepository.get_by_id(
            db=db,
            conversation_id=conversation_id,
            user_id=USER_ID,
        )
        before_updated_at = before.updated_at

        result = await ConversationService.update_conversation_title(
            db=db,
            conversation_id=conversation_id,
            user_id=USER_ID,
            title="   重命名后的标题   ",
        )

        after = await ConversationRepository.get_by_id(
            db=db,
            conversation_id=conversation_id,
            user_id=USER_ID,
        )
        after_updated_at = after.updated_at

        await cleanup_conversation(db, conversation_id)

        return result["title"], before_updated_at, after_updated_at

    title, before_updated_at, after_updated_at = run_with_db(scenario)

    assert title == "重命名后的标题"
    assert after_updated_at == before_updated_at


def test_rename_rejects_blank_title():
    async def scenario(db):
        conversation_id = await create_conversation(db)

        try:
            await ConversationService.update_conversation_title(
                db=db,
                conversation_id=conversation_id,
                user_id=USER_ID,
                title="    ",
            )
        except ValueError as exc:
            return str(exc)
        finally:
            await cleanup_conversation(db, conversation_id)

        return ""

    assert "不能为空" in run_with_db(scenario)


def test_rename_missing_conversation_raises():
    async def scenario(db):
        try:
            await ConversationService.update_conversation_title(
                db=db,
                conversation_id="11111111-1111-1111-1111-111111111111",
                user_id=USER_ID,
                title="任意标题",
            )
        except ValueError as exc:
            return str(exc)

        return ""

    assert "不存在" in run_with_db(scenario)


def test_rename_other_users_conversation_raises():
    async def scenario(db):
        conversation_id = await create_conversation(db, "别人的会话")

        try:
            await ConversationService.update_conversation_title(
                db=db,
                conversation_id=conversation_id,
                user_id=OTHER_USER_ID,
                title="越权改名",
            )
        except ValueError as exc:
            return str(exc)
        finally:
            await cleanup_conversation(db, conversation_id)

        return ""

    assert "不存在" in run_with_db(scenario)


def test_renamed_title_visible_in_list():
    async def scenario(db):
        conversation_id = await create_conversation(db, "列表可见性")

        try:
            await ConversationService.update_conversation_title(
                db=db,
                conversation_id=conversation_id,
                user_id=USER_ID,
                title="列表里的新名字",
            )

            conversations = await ConversationService.list_conversations(
                db=db,
                user_id=USER_ID,
                limit=100,
                offset=0,
            )
        finally:
            await cleanup_conversation(db, conversation_id)

        return [
            item["title"]
            for item in conversations
            if item["conversation_id"] == conversation_id
        ]

    assert run_with_db(scenario) == ["列表里的新名字"]
