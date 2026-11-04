from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class DocumentFile(Base):
    """
    文档版本与原始文件的映射。

    向量表里只保存切分后的 Chunk，原始文件保存在本地磁盘。
    该表用于把 (document_id, version) 精确对应到磁盘文件，
    从而支持「打开原文」与按版本追溯。

    约束：
    - 同一文档同一版本只能有一条记录。
    - 只记录仍然保留在磁盘上的文件；文件被清理后记录应先删除。
    """

    __tablename__ = "document_files"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version",
            name="uq_document_files_document_version",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
    )

    document_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    file_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    file_size: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    storage_path: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )
