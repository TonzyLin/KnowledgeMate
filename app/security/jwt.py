from datetime import datetime, timedelta, timezone

import jwt

from app.config.settings import settings


ALGORITHM = "HS256"
# 保留常量名以兼容既有引用，实际有效期由配置集中管理
ACCESS_TOKEN_EXPIRE_MINUTES = settings.access_token_expire_minutes


def create_access_token(user_id: str) -> str:
    if not user_id or not user_id.strip():
        raise ValueError("user_id 不能为空")

    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=ALGORITHM,
    )


def verify_access_token(token: str) -> str:
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "iat", "exp"],
        },
    )

    user_id = payload.get("sub")

    if not isinstance(user_id, str) or not user_id.strip():
        raise jwt.InvalidTokenError("无效的用户身份")

    return user_id