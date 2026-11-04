
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.user_repository import UserRepository
from app.security.password import hash_password, verify_password
from app.security.jwt import create_access_token


class UserService:

    @staticmethod
    async def register_user(
        db: AsyncSession,
        username: str,
        password: str,
    ):
        """注册新用户。"""

        # 1. 检查用户名是否已存在
        existing_user = await UserRepository.get_by_username(
            db,
            username,
        )

        if existing_user:
            raise ValueError("用户名已被注册")

        # 2. 对密码进行安全哈希
        hashed_password = hash_password(password)

        # 3. 创建用户
        user = await UserRepository.create(
            db=db,
            username=username,
            password_hash=hashed_password,
        )

        # 4. 提交事务
        await db.commit()

        # 5. 刷新对象
        await db.refresh(user)

        return user

    @staticmethod
    async def authenticate_user(
        db: AsyncSession,
        username: str,
        password: str,
    ):
        """校验账号密码并返回用户对象（不签发任何令牌）。"""

        user = await UserRepository.get_by_username(
            db,
            username,
        )

        if not user or not user.is_active:
            raise ValueError("用户名或密码错误")

        if not verify_password(
            password,
            user.password_hash,
        ):
            raise ValueError("用户名或密码错误")

        return user

    @staticmethod
    async def login_user(
        db: AsyncSession,
        username: str,
        password: str,
    ) -> str:
        """验证用户身份并签发 JWT（保留给不需要会话管理的调用方）。"""

        user = await UserService.authenticate_user(
            db=db,
            username=username,
            password=password,
        )

        return create_access_token(user.id)

