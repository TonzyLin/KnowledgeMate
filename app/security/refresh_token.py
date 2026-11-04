"""
刷新令牌的生成与哈希。

服务端只保存 SHA-256 哈希，原始令牌仅通过 httpOnly Cookie 下发，
数据库泄露也不会直接导致会话被接管。
"""

import hashlib
import secrets


def generate_refresh_token() -> str:
    """生成高熵、URL 安全的随机令牌。"""

    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    if not raw_token:
        raise ValueError("刷新令牌不能为空")

    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
