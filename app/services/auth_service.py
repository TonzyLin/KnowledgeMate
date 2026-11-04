"""
会话服务：签发、轮换、撤销刷新令牌。

控制器只负责把原始令牌写入/读取 httpOnly Cookie，
业务规则（有效期、重放检测、用户状态）全部在本层。
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import settings
from app.core.exceptions import AuthenticationException
from app.repositories.refresh_token_repository import (
    RefreshTokenRepository,
)
from app.repositories.user_repository import UserRepository
from app.security.jwt import create_access_token
from app.security.refresh_token import (
    generate_refresh_token,
    hash_refresh_token,
)


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    expires_in: int


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


class AuthService:
    @staticmethod
    def _expires_in() -> int:
        return settings.access_token_expire_minutes * 60

    @staticmethod
    async def _create_record(
        db: AsyncSession,
        user_id: str,
    ) -> str:
        raw_token = generate_refresh_token()

        await RefreshTokenRepository.create(
            db=db,
            user_id=user_id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=_now()
            + timedelta(days=settings.refresh_token_expire_days),
        )

        return raw_token

    @classmethod
    async def issue_session(
        cls,
        db: AsyncSession,
        user_id: str,
    ) -> SessionTokens:
        """登录成功后建立新会话。"""

        # 顺带清理过期记录（每次登录一次，无需独立定时任务）
        await RefreshTokenRepository.purge_expired(db, _now())

        raw_token = await cls._create_record(db, user_id)
        await db.commit()

        return SessionTokens(
            access_token=create_access_token(user_id),
            refresh_token=raw_token,
            expires_in=cls._expires_in(),
        )

    @classmethod
    async def refresh_session(
        cls,
        db: AsyncSession,
        raw_token: str | None,
    ) -> SessionTokens:
        """
        用刷新令牌换取新的访问令牌，并执行一次性轮换。

        已撤销令牌被再次使用 = 疑似令牌泄露重放，
        立即撤销该用户的全部会话，要求重新登录。
        """

        if not raw_token:
            raise AuthenticationException("登录状态已失效，请重新登录")

        record = await RefreshTokenRepository.get_by_hash(
            db,
            hash_refresh_token(raw_token),
        )

        if record is None:
            raise AuthenticationException("登录状态已失效，请重新登录")

        now = _now()

        if record.revoked_at is not None:
            await RefreshTokenRepository.revoke_all_for_user(
                db,
                record.user_id,
                now,
            )
            await db.commit()

            raise AuthenticationException(
                "检测到会话重复使用，已撤销全部登录状态"
            )

        if _as_utc(record.expires_at) <= now:
            raise AuthenticationException("登录状态已过期，请重新登录")

        user = await UserRepository.get_by_id(
            db=db,
            user_id=record.user_id,
        )

        if not user or not user.is_active:
            await RefreshTokenRepository.revoke_all_for_user(
                db,
                record.user_id,
                now,
            )
            await db.commit()

            raise AuthenticationException("用户不存在或已被禁用")

        # 轮换与新建在同一事务内，避免出现两个同时有效的会话
        record.revoked_at = now
        new_raw_token = await cls._create_record(db, record.user_id)
        await db.commit()

        return SessionTokens(
            access_token=create_access_token(record.user_id),
            refresh_token=new_raw_token,
            expires_in=cls._expires_in(),
        )

    @staticmethod
    async def revoke_session(
        db: AsyncSession,
        raw_token: str | None,
    ) -> None:
        """退出登录：撤销当前刷新令牌（幂等）。"""

        if not raw_token:
            return

        record = await RefreshTokenRepository.get_by_hash(
            db,
            hash_refresh_token(raw_token),
        )

        if record is None or record.revoked_at is not None:
            return

        record.revoked_at = _now()
        await db.commit()
