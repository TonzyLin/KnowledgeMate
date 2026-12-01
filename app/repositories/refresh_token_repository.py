"""刷新令牌持久化访问（仓储层只负责查询与写入）。"""

from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    @staticmethod
    async def create(
        db: AsyncSession,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        record = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )

        db.add(record)
        await db.flush()

        return record

    @staticmethod
    async def get_by_hash(
        db: AsyncSession,
        token_hash: str,
    ) -> RefreshToken | None:
        result = await db.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )

        return result.scalar_one_or_none()

    @staticmethod
    async def revoke_all_for_user(
        db: AsyncSession,
        user_id: str,
        revoked_at: datetime,
    ) -> int:
        result = await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )

        return result.rowcount or 0

    @staticmethod
    async def purge_expired(
        db: AsyncSession,
        now: datetime,
    ) -> int:
        """清理过期记录，避免表随登录次数无限增长。"""

        result = await db.execute(
            delete(RefreshToken).where(
                RefreshToken.expires_at < now
            )
        )

        return result.rowcount or 0
