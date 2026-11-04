
from pwdlib import PasswordHash


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """
    对用户密码进行安全哈希。
    """
    if not isinstance(password, str) or not password:
        raise ValueError("密码不能为空")

    if len(password) < 8:
        raise ValueError("密码长度不能少于 8 位")

    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """
    验证用户输入的密码是否正确。
    """
    if not plain_password or not hashed_password:
        return False

    return password_hash.verify(
        plain_password,
        hashed_password,
    )
