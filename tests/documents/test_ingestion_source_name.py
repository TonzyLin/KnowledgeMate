"""
入库文件名相关的回归测试。

背景缺陷：
上传文件保存到磁盘时使用 uuid 随机名，入库时又把 `path.name`
写进向量元数据，导致知识库列表与引用来源显示 32 位十六进制文件名。

修复方式：入库/更新支持传入原始文件名，写入 `source`。
"""

import pytest

from app.ingestion import ingestion_service
from app.ingestion.metadata_backfill import looks_like_storage_name


class FakeVectorStore:
    """捕获入库的 Chunk，避免真实调用 Embedding 接口。"""

    def __init__(self) -> None:
        self.documents = []

    async def aadd_documents(self, documents, ids=None):
        self.documents = list(documents)

        if ids is not None:
            return ids

        return [str(index) for index in range(len(self.documents))]


@pytest.fixture
def fake_store(monkeypatch):
    store = FakeVectorStore()

    async def fake_get_vector_store():
        return store

    async def fake_find_document_by_hash(file_hash, user_id):
        return None

    monkeypatch.setattr(
        ingestion_service,
        "get_vector_store",
        fake_get_vector_store,
    )
    monkeypatch.setattr(
        ingestion_service,
        "find_document_by_hash",
        fake_find_document_by_hash,
    )

    return store


def _write_temp_file(tmp_dir, name: str) -> str:
    # 模拟 save_upload_file 的随机命名
    path = tmp_dir / name
    path.write_text(
        "第一段内容，用于验证文件名写入。\n\n第二段内容。",
        encoding="utf-8",
    )

    return str(path)


async def test_ingest_uses_original_file_name(tmp_path, fake_store):
    random_name = "5a01a9f522ca4941904f29c9496a3c50.txt"
    file_path = _write_temp_file(tmp_path, random_name)

    result = await ingestion_service.ingest_document(
        file_path=file_path,
        user_id="user-1",
        file_name="季度报告.txt",
    )

    assert result["status"] == "success"
    assert result["file_name"] == "季度报告.txt"
    assert fake_store.documents

    for document in fake_store.documents:
        assert document.metadata["source"] == "季度报告.txt"
        assert document.metadata["user_id"] == "user-1"
        assert document.metadata["version"] == 1


async def test_ingest_falls_back_to_disk_name(tmp_path, fake_store):
    file_path = _write_temp_file(tmp_path, "fallback.md")

    result = await ingestion_service.ingest_document(
        file_path=file_path,
        user_id="user-1",
    )

    assert result["file_name"] == "fallback.md"
    assert fake_store.documents[0].metadata["source"] == "fallback.md"


async def test_ingest_ignores_blank_file_name(tmp_path, fake_store):
    file_path = _write_temp_file(tmp_path, "blank.txt")

    result = await ingestion_service.ingest_document(
        file_path=file_path,
        user_id="user-1",
        file_name="   ",
    )

    assert result["file_name"] == "blank.txt"
    assert fake_store.documents[0].metadata["source"] == "blank.txt"


def test_looks_like_storage_name():
    assert looks_like_storage_name("5a01a9f522ca4941904f29c9496a3c50.txt")
    assert looks_like_storage_name("5a01a9f522ca4941904f29c9496a3c50")
    assert not looks_like_storage_name("季度报告.txt")
    assert not looks_like_storage_name("test_document_v2.txt")
    assert not looks_like_storage_name(None)
    assert not looks_like_storage_name("")
