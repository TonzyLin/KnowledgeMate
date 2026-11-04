"""配置启动校验测试：生产环境弱配置必须快速失败。"""

import pytest
from pydantic import ValidationError

from app.config.settings import Settings


_BASE = {
    "_env_file": None,
    "app_env": "production",
    "cors_origins": "https://kb.example.com",
    "database_async_url": (
        "postgresql+asyncpg://kb_user:strong-password@db:5432/knowledgemate"
    ),
    "database_sync_url": (
        "postgresql://kb_user:strong-password@db:5432/knowledgemate"
    ),
    "jwt_secret_key": "Zq7" * 16,
    "dashscope_api_key": "sk-real-key",
}


def build(**overrides) -> Settings:
    return Settings(**{**_BASE, **overrides})


def test_valid_production_config_passes():
    config = build()

    assert config.is_production
    assert config.cookie_secure is True
    assert config.cors_origin_list == ["https://kb.example.com"]


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValidationError, match="通配"):
        build(cors_origins="*")


def test_production_rejects_localhost_cors():
    with pytest.raises(ValidationError, match="localhost"):
        build(cors_origins="http://localhost:5173")


def test_production_rejects_weak_jwt_secret():
    with pytest.raises(ValidationError, match="弱密钥"):
        build(jwt_secret_key="change-this-to-a-random-value-1234567890")


def test_production_rejects_sample_database_password():
    with pytest.raises(ValidationError, match="示例数据库密码"):
        build(
            database_async_url=(
                "postgresql+asyncpg://knowledge_user:"
                "change_this_password@db:5432/knowledgemate"
            )
        )


def test_production_requires_model_api_key():
    with pytest.raises(ValidationError, match="DASHSCOPE_API_KEY"):
        build(dashscope_api_key="")


def test_development_allows_local_defaults():
    config = build(
        app_env="development",
        cors_origins="http://localhost:5173,http://127.0.0.1:5173",
        jwt_secret_key="dev-only-secret-key-with-enough-length",
        dashscope_api_key="",
    )

    assert config.cookie_secure is False
    assert len(config.cors_origin_list) == 2


def test_invalid_env_and_expiry_are_rejected():
    with pytest.raises(ValidationError, match="APP_ENV"):
        build(app_env="prod")

    with pytest.raises(ValidationError, match="ACCESS_TOKEN"):
        build(access_token_expire_minutes=0)

    with pytest.raises(ValidationError, match="REFRESH_TOKEN"):
        build(refresh_token_expire_days=0)
