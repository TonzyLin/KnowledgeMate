"""
刷新令牌服务测试（使用真实数据库，单测不 mock 服务层）。

覆盖：签发、轮换、重放撤销、过期拒绝、登出幂等、哈希确定性。
每个用例自建 NullPool engine，避免 AsyncSessionLocal 跨事件循环报错。
"""

import asyncio
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.config.settings import settings
from app.core.exceptions import AuthenticationException
from app.security.jwt import verify_access_token
from app.security.refresh_token import (
    generate_refresh_token,
    hash_refresh_token,
)
from app.services.auth_service import AuthService


TEST_USER_ID = "00000000-0000-0000-0000-00000000a001"
TEST_USERNAME = "km-test-refresh-user"


def run_with_db(scenario):
    async def runner():
        engine = create_async_engine(
            settings.database_async_url,
            poolclass=NullPool,
        )
        factory = async_sessionmaker(engine, expire_on_commit=False)

        try:
            async with factory() as db:
                await db.execute(
                    text(
                        """
                        INSERT INTO users
                            (id, username, password_hash, is_active, created_at)
                        VALUES
                            (:id, :username, 'test-hash', TRUE, now())
                        ON CONFLICT (id) DO NOTHING
                        """
                    ),
                    {"id": TEST_USER_ID, "username": TEST_USERNAME},
                )
                await db.commit()

                try:
                    return await scenario(db)
                finally:
                    await db.execute(
                        text(
                            "DELETE FROM refresh_tokens WHERE user_id = :uid"
                        ),
                        {"uid": TEST_USER_ID},
                    )
                    await db.execute(
                        text("DELETE FROM users WHERE id = :uid"),
                        {"uid": TEST_USER_ID},
                    )
                    await db.commit()
        finally:
            await engine.dispose()

    return asyncio.run(runner())


def test_hash_is_deterministic_and_unique():
    raw = generate_refresh_token()

    assert len(raw) >= 40
    assert raw != generate_refresh_token()
    assert hash_refresh_token(raw) == hash_refresh_token(raw)
    assert hash_refresh_token(raw) != hash_refresh_token(raw + "x")

    with pytest.raises(ValueError):
        hash_refresh_token("")


def test_issue_session_returns_valid_access_token():
    async def scenario(db):
        tokens = await AuthService.issue_session(db, TEST_USER_ID)

        assert verify_access_token(tokens.access_token) == TEST_USER_ID
        assert tokens.refresh_token
        assert tokens.expires_in == settings.access_token_expire_minutes * 60

    run_with_db(scenario)


def test_refresh_rotates_token_and_revokes_old_one():
    async def scenario(db):
        issued = await AuthService.issue_session(db, TEST_USER_ID)
        rotated = await AuthService.refresh_session(
            db, issued.refresh_token
        )

        assert rotated.refresh_token != issued.refresh_token
        assert verify_access_token(rotated.access_token) == TEST_USER_ID

        old_hash = hash_refresh_token(issued.refresh_token)
        revoked = await db.execute(
            text(
                """
                SELECT revoked_at FROM refresh_tokens
                WHERE token_hash = :h
                """
            ),
            {"h": old_hash},
        )
        assert revoked.scalar_one() is not None

    run_with_db(scenario)


def test_replay_of_old_token_revokes_every_session():
    async def scenario(db):
        issued = await AuthService.issue_session(db, TEST_USER_ID)
        rotated = await AuthService.refresh_session(
            db, issued.refresh_token
        )

        with pytest.raises(AuthenticationException):
            await AuthService.refresh_session(db, issued.refresh_token)

        # 重放被视为泄露：新会话也必须失效
        with pytest.raises(AuthenticationException):
            await AuthService.refresh_session(db, rotated.refresh_token)

    run_with_db(scenario)


def test_expired_token_is_rejected():
    async def scenario(db):
        issued = await AuthService.issue_session(db, TEST_USER_ID)

        await db.execute(
            text(
                """
                UPDATE refresh_tokens SET expires_at = now() - interval '1 day'
                WHERE token_hash = :h
                """
            ),
            {"h": hash_refresh_token(issued.refresh_token)},
        )
        await db.commit()

        with pytest.raises(AuthenticationException):
            await AuthService.refresh_session(db, issued.refresh_token)

    run_with_db(scenario)


def test_missing_and_unknown_token_are_rejected():
    async def scenario(db):
        for raw in (None, "", generate_refresh_token()):
            with pytest.raises(AuthenticationException):
                await AuthService.refresh_session(db, raw)

        # 无令牌登出是幂等的，不应抛异常
        await AuthService.revoke_session(db, None)

    run_with_db(scenario)


def test_logout_revokes_current_session():
    async def scenario(db):
        issued = await AuthService.issue_session(db, TEST_USER_ID)

        await AuthService.revoke_session(db, issued.refresh_token)
        await AuthService.revoke_session(db, issued.refresh_token)

        with pytest.raises(AuthenticationException):
            await AuthService.refresh_session(db, issued.refresh_token)

    run_with_db(scenario)
