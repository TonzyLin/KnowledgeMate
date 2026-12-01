import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.security.dependencies import get_current_user

from app.models.evaluation import (
    EvaluationDataset,
    EvaluationQuestion,
    EvaluationRelevanceLabel,
    EvaluationRun,
    EvaluationRunItem,
)

from app.schemas.evaluation_run import (
    EvaluationRunRequest,
    EvaluationRunResponse,
    EvaluationRunDetailResponse,
    EvaluationRunItemResponse,
)

from app.evaluation.metrics import calculate_all_metrics, METRIC_DEFINITIONS
from app.evaluation.diagnosis import (
    diagnose_question,
    summarize_diagnosis,
)
from app.rag.retriever import retrieve_documents
from app.rag.reranker import rerank_documents

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/evaluation",
    tags=["RAG Evaluation"],
)


def _extract_chunk_id(document: dict) -> str | None:
    chunk_id = document.get("id")

    if chunk_id is None:
        return None

    return str(chunk_id)


def _serialize_results(documents: list[dict]) -> list[dict]:
    results = []

    for document in documents:
        chunk_id = _extract_chunk_id(document)

        if chunk_id is None:
            continue

        results.append({
            "chunk_id": chunk_id,
            "metadata": document.get("metadata") or {},
            "similarity": document.get("similarity"),
            "keyword_score": document.get("keyword_score"),
            "hybrid_score": document.get("hybrid_score"),
            "rerank_score": document.get("rerank_score"),
            "original_rank": document.get("original_rank"),
            "rerank_rank": document.get("rerank_rank"),
        })

    return results


def _average_metrics(metric_list: list[dict]) -> dict:
    if not metric_list:
        return {}

    metric_names = metric_list[0].keys()
    count = len(metric_list)

    return {
        name: round(
            sum(item.get(name, 0.0) for item in metric_list) / count,
            6,
        )
        for name in metric_names
    }


async def _mark_run_failed(db: AsyncSession, run_id: str) -> None:
    """把一次运行标记为失败（尽力而为，失败不掩盖原始异常）。"""

    try:
        await db.rollback()
    except Exception:
        pass

    try:
        result = await db.execute(
            select(EvaluationRun).where(EvaluationRun.id == run_id)
        )
        run = result.scalar_one_or_none()

        if run is not None:
            run.status = "failed"
            await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("标记评估运行失败状态失败 | run_id=%s", run_id)


async def _get_owned_dataset(
    db: AsyncSession,
    dataset_id: str,
    user_id: str,
) -> EvaluationDataset:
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

    return dataset


async def _load_question_map(
    db: AsyncSession,
    question_ids: list[str],
) -> dict[str, str]:
    """批量获取 question_id -> 问题文本。"""

    unique_ids = [item for item in dict.fromkeys(question_ids) if item]

    if not unique_ids:
        return {}

    result = await db.execute(
        select(EvaluationQuestion.id, EvaluationQuestion.question).where(
            EvaluationQuestion.id.in_(unique_ids)
        )
    )

    return {row[0]: row[1] for row in result.all()}


async def _load_question_labels(
    db: AsyncSession,
    question_ids: list[str],
) -> dict[str, dict[str, int]]:
    """批量获取每个问题的 chunk_id -> 相关性等级。"""

    unique_ids = [item for item in dict.fromkeys(question_ids) if item]

    if not unique_ids:
        return {}

    result = await db.execute(
        select(
            EvaluationRelevanceLabel.question_id,
            EvaluationRelevanceLabel.chunk_id,
            EvaluationRelevanceLabel.relevance_grade,
        ).where(EvaluationRelevanceLabel.question_id.in_(unique_ids))
    )

    labels: dict[str, dict[str, int]] = {item: {} for item in unique_ids}

    for question_id, chunk_id, grade in result.all():
        labels.setdefault(question_id, {})[chunk_id] = grade

    return labels


@router.post(
    "/datasets/{dataset_id}/runs",
    response_model=EvaluationRunResponse,
    status_code=status.HTTP_201_CREATED,
)
async def execute_evaluation(
    dataset_id: str,
    request: EvaluationRunRequest,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    执行一个评估数据集。

    对每道题：
    1. 执行当前混合检索。
    2. 保存原始检索排序。
    3. 执行 Reranker。
    4. 分别计算重排前后的指标。
    5. 保存逐题结果。
    """

    dataset = await _get_owned_dataset(
        db=db,
        dataset_id=dataset_id,
        user_id=user_id,
    )

    questions = list(dataset.questions)

    if not questions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="评估数据集没有测试问题。",
        )

    if any(not question.relevance_labels for question in questions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="数据集中存在尚未添加相关性标注的问题，请先完成标注。",
        )

    parameters = {
        "top_k": request.top_k,
        "min_similarity": request.min_similarity,
        "rerank_top_n": request.rerank_top_n,
        "metric_k": request.metric_k,
    }

    run = EvaluationRun(
        id=str(uuid.uuid4()),
        dataset_id=dataset_id,
        user_id=user_id,
        status="running",
        parameters=parameters,
        summary={},
        question_count=len(questions),
    )

    db.add(run)

    # 先提交「running」状态并释放连接，随后逐题短事务提交，
    # 避免串行检索/重排期间长期占用数据库连接。
    await db.commit()
    run_id = str(run.id)

    try:
        retrieval_metric_list = []
        reranked_metric_list = []

        for question in questions:
            relevance_grades = {
                label.chunk_id: label.relevance_grade
                for label in question.relevance_labels
            }

            # 第一步：执行混合检索
            retrieved_documents = await retrieve_documents(
                query=question.question,
                user_id=user_id,
                top_k=request.top_k,
                min_similarity=request.min_similarity,
            )

            # 记录原始排序
            for rank, document in enumerate(
                retrieved_documents,
                start=1,
            ):
                document["original_rank"] = rank

            # 第二步：执行 Reranker
            if retrieved_documents:
                reranked_documents = await rerank_documents(
                    query=question.question,
                    documents=retrieved_documents,
                    top_n=request.rerank_top_n,
                )
            else:
                reranked_documents = []

            # 第三步：取得 Chunk ID
            retrieved_ids = [
                chunk_id
                for document in retrieved_documents
                if (chunk_id := _extract_chunk_id(document)) is not None
            ]

            reranked_ids = [
                chunk_id
                for document in reranked_documents
                if (chunk_id := _extract_chunk_id(document)) is not None
            ]

            # 第四步：计算原始检索指标
            retrieval_metrics = calculate_all_metrics(
                retrieved_ids=retrieved_ids,
                relevance_grades=relevance_grades,
                k=request.metric_k,
            )

            # 第五步：计算重排后指标
            reranked_metrics = calculate_all_metrics(
                retrieved_ids=reranked_ids,
                relevance_grades=relevance_grades,
                k=request.metric_k,
            )

            retrieval_metric_list.append(retrieval_metrics)
            reranked_metric_list.append(reranked_metrics)

            # 第六步：保存逐题评估结果
            item = EvaluationRunItem(
                id=str(uuid.uuid4()),
                run_id=run.id,
                question_id=question.id,
                retrieval_metrics=retrieval_metrics,
                reranked_metrics=reranked_metrics,
                retrieved_results=_serialize_results(
                    retrieved_documents
                ),
                reranked_results=_serialize_results(
                    reranked_documents
                ),
            )

            db.add(item)

            # 逐题短事务提交，释放连接供其他请求使用
            await db.commit()

        # 第七步：计算整个数据集的平均指标
        summary = {
            "retrieval": _average_metrics(retrieval_metric_list),
            "reranked": _average_metrics(reranked_metric_list),
        }

        run.summary = summary
        run.status = "completed"

        await db.commit()
        await db.refresh(run)

        return EvaluationRunResponse(
            id=run.id,
            dataset_id=run.dataset_id,
            status=run.status,
            parameters=run.parameters,
            summary=run.summary,
            question_count=run.question_count,
            created_at=run.created_at,
        )

    except HTTPException:
        await _mark_run_failed(db, run_id)
        raise

    except ValueError as exc:
        await _mark_run_failed(db, run_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    except Exception:
        await _mark_run_failed(db, run_id)
        logger.exception("执行 RAG 评估失败")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="评估执行失败，请查看后端日志。",
        )


@router.get(
    "/datasets/{dataset_id}/runs",
    response_model=list[EvaluationRunResponse],
)
async def list_evaluation_runs(
    dataset_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_dataset(
        db=db,
        dataset_id=dataset_id,
        user_id=user_id,
    )

    result = await db.execute(
        select(EvaluationRun)
        .where(
            EvaluationRun.dataset_id == dataset_id,
            EvaluationRun.user_id == user_id,
        )
        .order_by(EvaluationRun.created_at.desc())
    )

    runs = result.scalars().all()

    return [
        EvaluationRunResponse(
            id=run.id,
            dataset_id=run.dataset_id,
            status=run.status,
            parameters=run.parameters,
            summary=run.summary,
            question_count=run.question_count,
            created_at=run.created_at,
        )
        for run in runs
    ]


@router.get(
    "/runs/{run_id}",
    response_model=EvaluationRunDetailResponse,
)
async def get_evaluation_run(
    run_id: str,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.items))
        .where(
            EvaluationRun.id == run_id,
            EvaluationRun.user_id == user_id,
        )
    )

    run = result.scalar_one_or_none()

    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="评估记录不存在。",
        )

    question_map = await _load_question_map(
        db,
        [item.question_id for item in run.items],
    )

    return EvaluationRunDetailResponse(
        id=run.id,
        dataset_id=run.dataset_id,
        status=run.status,
        parameters=run.parameters,
        summary=run.summary,
        question_count=run.question_count,
        created_at=run.created_at,
        items=[
            EvaluationRunItemResponse.model_validate(item)
            for item in run.items
        ],
        question_map=question_map,
    )

def _build_markdown_report(report: dict) -> str:
    """把报告结构渲染成 Markdown，便于人工阅读与归档。"""

    parameters = report.get("parameters") or {}
    summary = report.get("summary") or {}

    lines = [
        f"# 评估报告：{report.get('dataset_name') or '未命名数据集'}",
        "",
        f"- 运行 ID：`{report.get('run_id')}`",
        f"- 数据集 ID：`{report.get('dataset_id')}`",
        f"- 状态：{report.get('status')}",
        f"- 问题数量：{report.get('question_count')}",
        f"- 运行时间：{report.get('created_at')}",
        f"- 报告生成时间：{report.get('generated_at')}",
        "",
        "## 运行参数",
        "",
        "| 参数 | 取值 |",
        "| --- | --- |",
    ]

    for key, value in parameters.items():
        lines.append(f"| {key} | {value} |")

    if not parameters:
        lines.append("| - | - |")

    lines.extend([
        "",
        "## 指标口径",
        "",
        "| 指标 | 说明 | 计算方式 |",
        "| --- | --- | --- |",
    ])

    for definition in report.get("metric_definitions") or []:
        lines.append(
            f"| {definition.get('name')} | "
            f"{definition.get('description')} | "
            f"{definition.get('formula')} |"
        )

    lines.extend([
        "",
        "## 汇总指标",
        "",
        "| 阶段 | 指标 | 数值 |",
        "| --- | --- | --- |",
    ])

    for stage, label in (("retrieval", "检索"), ("reranked", "重排")):
        stage_metrics = summary.get(stage) or {}

        if not stage_metrics:
            lines.append(f"| {label} | - | - |")
            continue

        for key, value in stage_metrics.items():
            lines.append(f"| {label} | {key} | {value} |")

    diagnosis_summary = report.get("diagnosis_summary") or {}

    lines.extend([
        "",
        "## 诊断汇总",
        "",
        f"- 问题总数：{diagnosis_summary.get('question_count', 0)}",
        f"- 存在问题的问题数："
        f"{diagnosis_summary.get('affected_question_count', 0)}",
        "",
        "| 问题类型 | 数量 |",
        "| --- | --- |",
    ])

    issue_counts = diagnosis_summary.get("issue_counts") or {}

    if issue_counts:
        for issue, count in issue_counts.items():
            lines.append(f"| {issue} | {count} |")
    else:
        lines.append("| - | - |")

    lines.extend(["", "## 逐题明细", ""])

    for index, question in enumerate(report.get("questions") or [], start=1):
        lines.append(f"### {index}. {question.get('question') or '(问题已删除)'}")
        lines.append("")

        retrieval_metrics = question.get("retrieval_metrics") or {}
        reranked_metrics = question.get("reranked_metrics") or {}

        if retrieval_metrics:
            lines.append(
                "- 检索指标："
                + "，".join(
                    f"{key}={value}" for key, value in retrieval_metrics.items()
                )
            )

        if reranked_metrics:
            lines.append(
                "- 重排指标："
                + "，".join(
                    f"{key}={value}" for key, value in reranked_metrics.items()
                )
            )

        diagnosis = question.get("diagnosis") or {}

        lines.append(
            "- 问题类型："
            + ("、".join(diagnosis.get("issues") or []) or "无")
        )

        for suggestion in diagnosis.get("suggestions") or []:
            lines.append(f"- 建议：{suggestion}")

        missed = diagnosis.get("missed") or []

        if missed:
            lines.append(
                "- 未召回："
                + "、".join(
                    f"{item.get('chunk_id')}(等级{item.get('relevance_grade')})"
                    for item in missed
                )
            )

        dropped = diagnosis.get("rerank_dropped") or []

        if dropped:
            lines.append(
                "- 重排排除："
                + "、".join(
                    f"{item.get('chunk_id')}(原排名{item.get('original_rank')})"
                    for item in dropped
                )
            )

        lines.append("")

    return "\n".join(lines)


@router.get("/runs/{run_id}/report")
async def export_evaluation_report(
    run_id: str,
    format: str = "json",
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    导出评估报告。

    - format=json：结构化报告，便于二次处理。
    - format=markdown：可直接归档阅读的文本报告。

    报告包含运行参数、指标口径、汇总指标、诊断结论与逐题明细。
    """

    result = await db.execute(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.items))
        .where(
            EvaluationRun.id == run_id,
            EvaluationRun.user_id == user_id,
        )
    )

    run = result.scalar_one_or_none()

    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="评估记录不存在。",
        )

    dataset_name = await db.scalar(
        select(EvaluationDataset.name).where(
            EvaluationDataset.id == run.dataset_id,
        )
    )

    question_ids = [item.question_id for item in run.items]

    question_map = await _load_question_map(db, question_ids)
    label_map = await _load_question_labels(db, question_ids)

    questions = []
    diagnoses = []

    for item in run.items:
        diagnosis = diagnose_question(
            retrieved_results=item.retrieved_results,
            reranked_results=item.reranked_results,
            relevance_grades=label_map.get(item.question_id, {}),
        )

        diagnoses.append(diagnosis)

        questions.append({
            "question_id": item.question_id,
            "question": question_map.get(item.question_id),
            "retrieval_metrics": item.retrieval_metrics,
            "reranked_metrics": item.reranked_metrics,
            "diagnosis": diagnosis,
            "retrieved_results": item.retrieved_results,
            "reranked_results": item.reranked_results,
        })

    report = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_id": run.id,
        "dataset_id": run.dataset_id,
        "dataset_name": dataset_name,
        "status": run.status,
        "parameters": run.parameters,
        "summary": run.summary,
        "question_count": run.question_count,
        "created_at": run.created_at.isoformat(),
        "metric_definitions": METRIC_DEFINITIONS,
        "questions": questions,
        "diagnosis_summary": summarize_diagnosis(diagnoses),
    }

    normalized_format = (format or "json").strip().lower()

    if normalized_format in ("markdown", "md"):
        markdown = _build_markdown_report(report)

        return Response(
            content=markdown,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="evaluation-{run.id}.md"'
                ),
            },
        )

    if normalized_format != "json":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="format 仅支持 json 或 markdown。",
        )

    return report
