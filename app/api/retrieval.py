
import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.security.dependencies import get_current_user
from app.schemas.retrieval import (
    RetrievalDebugRequest,
    RetrievalDebugResponse,
    RetrievalResult,
)
from app.rag.retriever import retrieve_documents
from app.rag.reranker import rerank_documents


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/retrieval",
    tags=["Retrieval"],
)


@router.post(
    "/debug",
    response_model=RetrievalDebugResponse,
)
async def debug_retrieval(
    request: RetrievalDebugRequest,
    user_id: str = Depends(get_current_user),
):
    """
    检索调试接口。

    执行流程：
    1. 向量检索与关键词检索。
    2. RRF 混合排序。
    3. Reranker 重排序。
    4. 返回检索评分和排序信息。

    仅检索当前登录用户自己的知识库。
    """

    try:
        # 第一步：执行混合检索
        retrieved_documents = await retrieve_documents(
            query=request.query,
            user_id=user_id,
            top_k=request.top_k,
            min_similarity=request.min_similarity,
        )

        # 保存原始检索顺序
        for index, document in enumerate(retrieved_documents, start=1):
            document["original_rank"] = index

        # 第二步：执行 Reranker
        if retrieved_documents:
            reranked_documents = await rerank_documents(
                query=request.query,
                documents=retrieved_documents,
                top_n=request.rerank_top_n,
            )
        else:
            reranked_documents = []

        # 第三步：组装响应
        results = []

        for document in reranked_documents:
            results.append(
                RetrievalResult(
                    id=str(document["id"]) if document.get("id") is not None else None,
                    content=document.get("content", ""),
                    metadata=document.get("metadata") or {},
                    distance=document.get("distance"),
                    similarity=document.get("similarity"),
                    keyword_score=document.get("keyword_score"),
                    hybrid_score=document.get("hybrid_score"),
                    rerank_score=document.get("rerank_score"),
                    rerank_rank=document.get("rerank_rank"),
                    original_rank=document.get("original_rank"),
                )
            )

        return RetrievalDebugResponse(
            query=request.query,
            retrieved_count=len(retrieved_documents),
            reranked_count=len(reranked_documents),
            results=results,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    except RuntimeError as exc:
        logger.exception("检索调试执行失败")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )

    except Exception as exc:
        logger.exception("检索调试发生未知异常")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="检索调试失败，请查看后端日志。",
        )
