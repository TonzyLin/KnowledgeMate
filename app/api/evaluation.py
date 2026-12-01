import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func, text as sql_text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.security.dependencies import get_current_user
from app.evaluation.metrics import METRIC_DEFINITIONS
from app.models.evaluation import (
    EvaluationDataset,
    EvaluationQuestion,
    EvaluationRelevanceLabel,
    EvaluationRun,
)
from app.schemas.evaluation import (
    EvaluationDatasetCreate,
    EvaluationDatasetUpdate,
    EvaluationDatasetResponse,
    EvaluationDatasetDetailResponse,
    EvaluationQuestionCreate,
    EvaluationQuestionUpdate,
    EvaluationQuestionResponse,
    EvaluationQuestionDetailResponse,
    RelevanceLabelCreate,
    RelevanceLabelUpdate,
    RelevanceLabelResponse,
    DatasetImportRequest,
    DatasetImportResponse,
    DatasetExportResponse,
    DatasetExportQuestion,
    DatasetImportLabel,
    EvaluationMetricDefinition,
    EvaluationMetricDefinitionsResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/evaluation",
    tags=["RAG Evaluation"],
)


async def _get_dataset(
    db: AsyncSession,
    dataset_id: str,
    user_id: str,
) -> EvaluationDataset:
    result = await db.execute(
        select(EvaluationDataset).where(
            EvaluationDataset.id == dataset_id,
            EvaluationDataset.user_id == user_id,
        )
    )

    dataset = result.scalar_one_or_none()

    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="评估数据集不存在。",
        )

    return dataset


async def _get_question(
    db: AsyncSession,
    question_id: str,
    user_id: str,
) -> EvaluationQuestion:
    result = await db.execute(
        select(EvaluationQuestion)
        .join(
            EvaluationDataset,
            EvaluationQuestion.dataset_id == EvaluationDataset.id,
        )
        .where(
            EvaluationQuestion.id == question_id,
            EvaluationDataset.user_id == user_id,
        )
    )

    question = result.scalar_one_or_none()

    if question is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="评估问题不存在。",
        )

    return question


@router.post(
    "/datasets",
    response_model=EvaluationDatasetResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_dataset(
    request: EvaluationDatasetCreate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # 同名数据集校验：同一用户下数据集名称必须唯一，
    # 否则列表中会出现多个无法区分的同名条目。
    duplicate = await db.execute(
        select(EvaluationDataset).where(
            EvaluationDataset.user_id == user_id,
            EvaluationDataset.name == request.name,
        )
    )

    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"已存在同名数据集「{request.name}」，请更换名称。",
        )

    dataset = EvaluationDataset(
        id=str(uuid.uuid4()),
        user_id=user_id,
        name=request.name,
        description=request.description,
    )

    db.add(dataset)

    try:
        await db.commit()
        await db.refresh(dataset)
    except Exception:
        await db.rollback()
        logger.exception("创建评估数据集失败")
        raise HTTPException(
            status_code=500,
            detail="创建评估数据集失败。",
        )

    return EvaluationDatasetResponse(
        id=dataset.id,
        name=dataset.name,
        description=dataset.description,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        question_count=0,
    )


@router.get(
    "/datasets",
    response_model=list[EvaluationDatasetResponse],
)
async def list_datasets(
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = 20,
    offset: int = 0,
):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(
            status_code=400,
            detail="分页参数不合法。",
        )

    result = await db.execute(
        select(
            EvaluationDataset,
            func.count(EvaluationQuestion.id).label("question_count"),
        )
        .outerjoin(
            EvaluationQuestion,
            EvaluationQuestion.dataset_id == EvaluationDataset.id,
        )
        .where(EvaluationDataset.user_id == user_id)
        .group_by(EvaluationDataset.id)
        .order_by(EvaluationDataset.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    rows = result.all()

    return [
        EvaluationDatasetResponse(
            id=row[0].id,
            name=row[0].name,
            description=row[0].description,
            created_at=row[0].created_at,
            updated_at=row[0].updated_at,
            question_count=row[1],
        )
        for row in rows
    ]


@router.get(
    "/datasets/{dataset_id}",
    response_model=EvaluationDatasetDetailResponse,
)
async def get_dataset(
    dataset_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(EvaluationDataset)
        .options(
            selectinload(EvaluationDataset.questions)
            .selectinload(EvaluationQuestion.relevance_labels)
        )
        .where(
            EvaluationDataset.id == dataset_id,
            EvaluationDataset.user_id == user_id,
        )
    )

    dataset = result.scalar_one_or_none()

    if dataset is None:
        raise HTTPException(
            status_code=404,
            detail="评估数据集不存在。",
        )

    return dataset


@router.patch(
    "/datasets/{dataset_id}",
    response_model=EvaluationDatasetResponse,
)
async def update_dataset(
    dataset_id: str,
    request: EvaluationDatasetUpdate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    dataset = await _get_dataset(db, dataset_id, user_id)

    update_data = request.model_dump(exclude_unset=True)

    # 重命名时同样不允许与用户其他数据集重名
    if "name" in update_data and update_data["name"] != dataset.name:
        duplicate = await db.execute(
            select(EvaluationDataset).where(
                EvaluationDataset.user_id == user_id,
                EvaluationDataset.name == update_data["name"],
                EvaluationDataset.id != dataset_id,
            )
        )

        if duplicate.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"已存在同名数据集「{update_data['name']}」，请更换名称。",
            )

    for key, value in update_data.items():
        setattr(dataset, key, value)

    try:
        await db.commit()
        await db.refresh(dataset)
    except Exception:
        await db.rollback()
        logger.exception("更新评估数据集失败")
        raise HTTPException(
            status_code=500,
            detail="更新评估数据集失败。",
        )

    question_count = await db.scalar(
        select(func.count(EvaluationQuestion.id)).where(
            EvaluationQuestion.dataset_id == dataset.id,
        )
    )

    return EvaluationDatasetResponse(
        id=dataset.id,
        name=dataset.name,
        description=dataset.description,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        question_count=question_count or 0,
    )


@router.delete(
    "/datasets/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_dataset(
    dataset_id: str,
    force: bool = False,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    删除评估数据集。

    默认会先检查是否存在历史评估运行记录：
    - 存在运行记录且未指定 force=True 时返回 409，避免误删历史结果。
    - force=True 时连同运行记录一起删除（数据库层 ON DELETE CASCADE）。
    """

    dataset = await _get_dataset(db, dataset_id, user_id)

    run_count = await db.scalar(
        select(func.count(EvaluationRun.id)).where(
            EvaluationRun.dataset_id == dataset_id,
        )
    )

    if run_count and not force:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"该数据集存在 {run_count} 条历史评估记录，"
                "删除后不可恢复。如确认删除，请使用 force=true。"
            ),
        )

    await db.delete(dataset)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("删除评估数据集失败")
        raise HTTPException(
            status_code=500,
            detail="删除评估数据集失败。",
        )


@router.post(
    "/datasets/{dataset_id}/questions",
    response_model=EvaluationQuestionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_question(
    dataset_id: str,
    request: EvaluationQuestionCreate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_dataset(db, dataset_id, user_id)

    question = EvaluationQuestion(
        id=str(uuid.uuid4()),
        dataset_id=dataset_id,
        question=request.question,
    )

    db.add(question)

    try:
        await db.commit()
        await db.refresh(question)
    except Exception:
        await db.rollback()
        logger.exception("创建评估问题失败")
        raise HTTPException(
            status_code=500,
            detail="创建评估问题失败。",
        )

    return question


@router.get(
    "/datasets/{dataset_id}/questions",
    response_model=list[EvaluationQuestionDetailResponse],
)
async def list_questions(
    dataset_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_dataset(db, dataset_id, user_id)

    result = await db.execute(
        select(EvaluationQuestion)
        .options(selectinload(EvaluationQuestion.relevance_labels))
        .where(EvaluationQuestion.dataset_id == dataset_id)
        .order_by(EvaluationQuestion.created_at.asc())
    )

    return result.scalars().all()


@router.patch(
    "/questions/{question_id}",
    response_model=EvaluationQuestionResponse,
)
async def update_question(
    question_id: str,
    request: EvaluationQuestionUpdate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """修改测试问题文本。已有标注与历史运行记录不受影响。"""

    question = await _get_question(db, question_id, user_id)

    question.question = request.question

    try:
        await db.commit()
        await db.refresh(question)
    except Exception:
        await db.rollback()
        logger.exception("更新评估问题失败")
        raise HTTPException(
            status_code=500,
            detail="更新评估问题失败。",
        )

    return question


@router.delete(
    "/questions/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_question(
    question_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    question = await _get_question(db, question_id, user_id)

    await db.delete(question)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("删除评估问题失败")
        raise HTTPException(
            status_code=500,
            detail="删除评估问题失败。",
        )


async def _get_label(
    db: AsyncSession,
    label_id: str,
    user_id: str,
) -> EvaluationRelevanceLabel:
    """按 ID 获取标注，并校验其所属数据集归当前用户所有。"""

    result = await db.execute(
        select(EvaluationRelevanceLabel)
        .join(
            EvaluationQuestion,
            EvaluationRelevanceLabel.question_id == EvaluationQuestion.id,
        )
        .join(
            EvaluationDataset,
            EvaluationQuestion.dataset_id == EvaluationDataset.id,
        )
        .where(
            EvaluationRelevanceLabel.id == label_id,
            EvaluationDataset.user_id == user_id,
        )
    )

    label = result.scalar_one_or_none()

    if label is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="相关性标注不存在。",
        )

    return label


@router.post(
    "/questions/{question_id}/labels",
    response_model=RelevanceLabelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_relevance_label(
    question_id: str,
    request: RelevanceLabelCreate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_question(db, question_id, user_id)

    # Chunk 存在性校验：标注必须指向当前用户知识库中真实存在的 Chunk，
    # 否则评估时该标注永远无法命中，指标被无声拉低。
    # langchain_id 是 UUID 列，先做格式校验，避免非 UUID 字符串触发数据库类型错误。
    try:
        chunk_uuid = uuid.UUID(request.chunk_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Chunk ID 格式无效，应为 UUID，请从知识库文档详情页复制。",
        )

    chunk_row = await db.execute(
        sql_text(
            "SELECT 1 FROM knowledge_documents "
            "WHERE langchain_id = :chunk_id "
            "AND langchain_metadata ->> 'user_id' = :user_id "
            "LIMIT 1"
        ),
        {"chunk_id": str(chunk_uuid), "user_id": user_id},
    )

    if chunk_row.first() is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Chunk ID 在你的知识库中不存在，"
                "请从知识库文档详情页复制有效的 Chunk ID。"
            ),
        )

    label = EvaluationRelevanceLabel(
        id=str(uuid.uuid4()),
        question_id=question_id,
        chunk_id=request.chunk_id,
        document_id=request.document_id,
        relevance_grade=request.relevance_grade,
    )

    db.add(label)

    try:
        await db.commit()
        await db.refresh(label)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="该问题已经标注过这个 Chunk。",
        )
    except Exception:
        await db.rollback()
        logger.exception("创建相关性标注失败")
        raise HTTPException(
            status_code=500,
            detail="创建相关性标注失败。",
        )

    return label


@router.patch(
    "/labels/{label_id}",
    response_model=RelevanceLabelResponse,
)
async def update_relevance_label(
    label_id: str,
    request: RelevanceLabelUpdate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """修改已有标注的相关性等级（0–3）。"""

    label = await _get_label(db, label_id, user_id)

    label.relevance_grade = request.relevance_grade

    try:
        await db.commit()
        await db.refresh(label)
    except Exception:
        await db.rollback()
        logger.exception("更新相关性标注失败")
        raise HTTPException(
            status_code=500,
            detail="更新相关性标注失败。",
        )

    return label


@router.delete(
    "/labels/{label_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_relevance_label(
    label_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    label = await _get_label(db, label_id, user_id)

    await db.delete(label)

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("删除相关性标注失败")
        raise HTTPException(
            status_code=500,
            detail="删除相关性标注失败。",
        )


# ============================================================
# 指标口径说明
# ============================================================


@router.get(
    "/metrics",
    response_model=EvaluationMetricDefinitionsResponse,
)
async def get_metric_definitions(
    user_id: str = Depends(get_current_user),
):
    """
    返回后端实际实现的检索指标及其计算口径。

    前端只应展示这里列出的指标，避免出现后端未计算的名词。
    """

    return EvaluationMetricDefinitionsResponse(
        k_note=(
            "所有指标均在前 K 个检索结果上计算，"
            "K 由评估运行参数 metric_k 决定，"
            "指标键名形如 precision@5。"
        ),
        metrics=[
            EvaluationMetricDefinition(**definition)
            for definition in METRIC_DEFINITIONS
        ],
    )


# ============================================================
# 数据集导入 / 导出
# ============================================================


@router.get(
    "/datasets/{dataset_id}/export",
    response_model=DatasetExportResponse,
)
async def export_dataset(
    dataset_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出数据集为可再次导入的 JSON 结构。"""

    result = await db.execute(
        select(EvaluationDataset)
        .options(
            selectinload(EvaluationDataset.questions)
            .selectinload(EvaluationQuestion.relevance_labels)
        )
        .where(
            EvaluationDataset.id == dataset_id,
            EvaluationDataset.user_id == user_id,
        )
    )

    dataset = result.scalar_one_or_none()

    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="评估数据集不存在。",
        )

    questions = []

    for question in dataset.questions:
        questions.append(
            DatasetExportQuestion(
                question=question.question,
                labels=[
                    DatasetImportLabel(
                        chunk_id=label.chunk_id,
                        document_id=label.document_id,
                        relevance_grade=label.relevance_grade,
                    )
                    for label in question.relevance_labels
                ],
            )
        )

    return DatasetExportResponse(
        version=1,
        name=dataset.name,
        description=dataset.description,
        exported_at=dataset.updated_at,
        questions=questions,
    )


@router.post(
    "/datasets/import",
    response_model=DatasetImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_dataset(
    request: DatasetImportRequest,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    从 JSON 结构导入数据集。

    校验规则：
    1. 至少包含 1 个问题。
    2. 每个问题的文本不能为空（由 Schema 校验）。
    3. 同一问题内重复的 chunk_id 只保留相关性等级最高的一条，并给出提示。
    4. 完全重复的问题文本会被跳过，并给出提示。
    """

    if not request.questions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="导入内容至少要包含 1 个测试问题。",
        )

    # 导入同样不允许与已有数据集重名
    duplicate = await db.execute(
        select(EvaluationDataset).where(
            EvaluationDataset.user_id == user_id,
            EvaluationDataset.name == request.name,
        )
    )

    if duplicate.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"已存在同名数据集「{request.name}」，请更换导入文件中的名称。",
        )

    dataset = EvaluationDataset(
        id=str(uuid.uuid4()),
        user_id=user_id,
        name=request.name,
        description=request.description,
    )

    db.add(dataset)

    warnings: list[str] = []
    seen_questions: set[str] = set()
    question_count = 0
    label_count = 0

    try:
        await db.flush()

        # 预先批量查询所有候选 Chunk 是否存在于当前用户知识库，消除循环内的 N+1 查询
        candidate_uuids: set[str] = set()

        for item in request.questions:
            for label in item.labels:
                try:
                    candidate_uuids.add(str(uuid.UUID(label.chunk_id)))
                except ValueError:
                    continue

        existing_chunks: set[str] = set()

        if candidate_uuids:
            chunk_rows = await db.execute(
                sql_text(
                    "SELECT langchain_id::text FROM knowledge_documents "
                    "WHERE langchain_id = ANY(CAST(:chunk_ids AS uuid[])) "
                    "AND langchain_metadata ->> 'user_id' = :user_id"
                ),
                {
                    "chunk_ids": list(candidate_uuids),
                    "user_id": user_id,
                },
            )
            existing_chunks = {row[0] for row in chunk_rows.all()}

        for index, item in enumerate(request.questions, start=1):
            text = item.question.strip()

            if text in seen_questions:
                warnings.append(
                    f"第 {index} 个问题与前面的问题重复，已跳过：{text[:30]}"
                )
                continue

            seen_questions.add(text)

            question = EvaluationQuestion(
                id=str(uuid.uuid4()),
                dataset_id=dataset.id,
                question=text,
            )

            db.add(question)
            await db.flush()

            question_count += 1

            best_grades: dict[str, DatasetImportLabel] = {}
            duplicates = 0

            for label in item.labels:
                existing = best_grades.get(label.chunk_id)

                if existing is None:
                    best_grades[label.chunk_id] = label
                    continue

                duplicates += 1

                if label.relevance_grade > existing.relevance_grade:
                    best_grades[label.chunk_id] = label

            if duplicates:
                warnings.append(
                    f"第 {index} 个问题存在 {duplicates} 条重复 Chunk 标注，"
                    "已保留相关性等级最高的一条。"
                )

            # Chunk 存在性校验：导入的标注若指向当前知识库不存在的 Chunk，
            # 跳过并在警告中说明，避免评估指标被无声拉低。
            # langchain_id 是 UUID 列，格式非法的 Chunk ID 同样跳过。
            valid_labels: dict[str, DatasetImportLabel] = {}

            for label in best_grades.values():
                try:
                    chunk_uuid = str(uuid.UUID(label.chunk_id))
                except ValueError:
                    warnings.append(
                        f"第 {index} 个问题的标注 Chunk ID "
                        f"「{label.chunk_id[:24]}」格式无效，已跳过。"
                    )
                    continue

                if chunk_uuid not in existing_chunks:
                    warnings.append(
                        f"第 {index} 个问题的标注 Chunk ID "
                        f"「{label.chunk_id[:24]}」在当前知识库中不存在，已跳过。"
                    )
                    continue

                valid_labels[label.chunk_id] = label

            for label in valid_labels.values():
                db.add(
                    EvaluationRelevanceLabel(
                        id=str(uuid.uuid4()),
                        question_id=question.id,
                        chunk_id=label.chunk_id,
                        document_id=label.document_id,
                        relevance_grade=label.relevance_grade,
                    )
                )

                label_count += 1

        await db.commit()

    except HTTPException:
        await db.rollback()
        raise

    except Exception:
        await db.rollback()
        logger.exception("导入评估数据集失败")
        raise HTTPException(
            status_code=500,
            detail="导入评估数据集失败，请检查文件格式后重试。",
        )

    return DatasetImportResponse(
        dataset_id=dataset.id,
        name=dataset.name,
        question_count=question_count,
        label_count=label_count,
        warnings=warnings,
    )
