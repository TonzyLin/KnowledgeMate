"""
评估接口校验测试（使用真实数据库）。

覆盖两个缺陷修复：
1. 同名数据集拒绝：创建 / 重命名 / 导入三处都校验重名（409）。
2. 相关性标注 Chunk 存在性：不存在的 Chunk ID 返回 400，
   导入时跳过并在 warnings 中说明。

每个用例自建 NullPool engine，避免 AsyncSessionLocal 跨事件循环报错。
"""

import asyncio
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.api.evaluation import (
    create_dataset,
    create_question,
    create_relevance_label,
    import_dataset,
    update_dataset,
)
from app.config.settings import settings
from app.schemas.evaluation import (
    DatasetImportRequest,
    EvaluationDatasetCreate,
    EvaluationDatasetUpdate,
    EvaluationQuestionCreate,
    RelevanceLabelCreate,
)

UID = "8672452a-8255-4c59-a153-4bd83664fd59"


async def make_db():
    engine = create_async_engine(settings.database_async_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    session = factory()
    return engine, session


async def cleanup_datasets(names):
    engine, db = await make_db()
    try:
        await db.execute(
            text(
                "DELETE FROM evaluation_relevance_labels WHERE question_id IN "
                "(SELECT id FROM evaluation_questions WHERE dataset_id IN "
                "(SELECT id FROM evaluation_datasets WHERE name = ANY(:names) AND user_id = :uid))"
            ),
            {"names": list(names), "uid": UID},
        )
        await db.execute(
            text(
                "DELETE FROM evaluation_questions WHERE dataset_id IN "
                "(SELECT id FROM evaluation_datasets WHERE name = ANY(:names) AND user_id = :uid)"
            ),
            {"names": list(names), "uid": UID},
        )
        await db.execute(
            text(
                "DELETE FROM evaluation_datasets WHERE name = ANY(:names) AND user_id = :uid"
            ),
            {"names": list(names), "uid": UID},
        )
        await db.commit()
    finally:
        await db.close()
        await engine.dispose()


def test_create_dataset_rejects_duplicate_name():
    async def scenario():
        engine, db = await make_db()
        name = f"QA单测重名-{uuid.uuid4().hex[:8]}"
        try:
            r1 = await create_dataset(
                EvaluationDatasetCreate(name=name, description=None), UID, db
            )
            assert r1.id

            with pytest.raises(HTTPException) as exc:
                await create_dataset(
                    EvaluationDatasetCreate(name=name, description=None), UID, db
                )
            assert exc.value.status_code == 409
            assert "同名" in exc.value.detail
        finally:
            await db.close()
            await engine.dispose()
            await cleanup_datasets([name])

    asyncio.run(scenario())


def test_update_dataset_rejects_rename_to_duplicate():
    async def scenario():
        engine, db = await make_db()
        name_a = f"QA单测改名A-{uuid.uuid4().hex[:8]}"
        name_b = f"QA单测改名B-{uuid.uuid4().hex[:8]}"
        try:
            a = await create_dataset(
                EvaluationDatasetCreate(name=name_a, description=None), UID, db
            )
            b = await create_dataset(
                EvaluationDatasetCreate(name=name_b, description=None), UID, db
            )

            with pytest.raises(HTTPException) as exc:
                await update_dataset(
                    b.id, EvaluationDatasetUpdate(name=name_a), UID, db
                )
            assert exc.value.status_code == 409

            r = await update_dataset(
                b.id, EvaluationDatasetUpdate(name=name_b + "-v2"), UID, db
            )
            assert r.name == name_b + "-v2"
        finally:
            await db.close()
            await engine.dispose()
            await cleanup_datasets([name_a, name_b, name_b + "-v2"])

    asyncio.run(scenario())


def test_create_label_rejects_unknown_chunk():
    async def scenario():
        engine, db = await make_db()
        name = f"QA单测标注-{uuid.uuid4().hex[:8]}"
        try:
            ds = await create_dataset(
                EvaluationDatasetCreate(name=name, description=None), UID, db
            )
            q = await create_question(
                ds.id, EvaluationQuestionCreate(question="单测问题"), UID, db
            )

            with pytest.raises(HTTPException) as exc:
                await create_relevance_label(
                    q.id,
                    RelevanceLabelCreate(
                        chunk_id="fake-chunk-id-xyz", document_id=None, relevance_grade=2
                    ),
                    UID,
                    db,
                )
            assert exc.value.status_code == 400
            assert "格式无效" in exc.value.detail

            # 合法 UUID 但知识库中不存在 → 400 存在性错误
            ghost = str(uuid.uuid4())
            with pytest.raises(HTTPException) as exc2:
                await create_relevance_label(
                    q.id,
                    RelevanceLabelCreate(
                        chunk_id=ghost, document_id=None, relevance_grade=2
                    ),
                    UID,
                    db,
                )
            assert exc2.value.status_code == 400
            assert "不存在" in exc2.value.detail
        finally:
            await db.close()
            await engine.dispose()
            await cleanup_datasets([name])

    asyncio.run(scenario())


def test_create_label_accepts_real_chunk():
    async def scenario():
        engine, db = await make_db()
        name = f"QA单测标注OK-{uuid.uuid4().hex[:8]}"
        try:
            row = (
                await db.execute(
                    text(
                        "SELECT langchain_id FROM knowledge_documents "
                        "WHERE langchain_metadata ->> 'user_id' = :uid LIMIT 1"
                    ),
                    {"uid": UID},
                )
            ).first()

            if row is None:
                pytest.skip("知识库中没有可用的 chunk")

            real_chunk_id = str(row[0])
            ds = await create_dataset(
                EvaluationDatasetCreate(name=name, description=None), UID, db
            )
            q = await create_question(
                ds.id, EvaluationQuestionCreate(question="单测问题OK"), UID, db
            )

            label = await create_relevance_label(
                q.id,
                RelevanceLabelCreate(
                    chunk_id=real_chunk_id, document_id=None, relevance_grade=3
                ),
                UID,
                db,
            )
            assert label.chunk_id == real_chunk_id
        finally:
            await db.close()
            await engine.dispose()
            await cleanup_datasets([name])

    asyncio.run(scenario())


def test_import_skips_unknown_chunks_and_rejects_duplicate_name():
    async def scenario():
        engine, db = await make_db()
        name = f"QA单测导入-{uuid.uuid4().hex[:8]}"
        try:
            ghost = str(uuid.uuid4())
            request = DatasetImportRequest(
                name=name,
                description=None,
                questions=[
                    {
                        "question": "导入单测问题",
                        "labels": [
                            {
                                "chunk_id": ghost,
                                "document_id": None,
                                "relevance_grade": 2,
                            }
                        ],
                    }
                ],
            )
            result = await import_dataset(request, UID, db)
            assert result.label_count == 0
            assert result.warnings and "不存在" in result.warnings[0]

            with pytest.raises(HTTPException) as exc:
                await import_dataset(request, UID, db)
            assert exc.value.status_code == 409
        finally:
            await db.close()
            await engine.dispose()
            await cleanup_datasets([name])

    asyncio.run(scenario())
