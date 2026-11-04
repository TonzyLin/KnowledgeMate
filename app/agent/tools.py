"""
首批只读 Agent 工具（§7.2）。

四个工具全部围绕项目已有能力实现，不新增数据表：
1. knowledge_search  —— 复用混合检索
2. document_lookup   —— 复用文档列表查询
3. chunk_lookup      —— 复用版本 Chunk 查询
4. knowledge_answer  —— 复用完整 RAG 问答

所有工具的用户身份都来自 ToolContext，不接受模型传入。
"""

import logging
from typing import Any

from pydantic import BaseModel, Field

from app.agent.registry import (
    AgentTool,
    ToolContext,
    ToolRegistry,
    ToolResult,
)
from app.config.settings import settings
from app.ingestion.document_service import (
    get_document_by_id,
    get_document_version_chunks,
    list_documents,
)
from app.rag.chain import generate_answer
from app.rag.retriever import retrieve_documents


logger = logging.getLogger(__name__)


# 单个片段写入模型上下文的长度上限
SNIPPET_CHARS = 400

# Chunk 详情返回的最大条数
MAX_CHUNK_ITEMS = 8


def _truncate(text: Any, limit: int = SNIPPET_CHARS) -> str:
    if not isinstance(text, str):
        return ""

    cleaned = text.strip()

    if len(cleaned) <= limit:
        return cleaned

    return cleaned[:limit] + "…"


def _compact_metadata(metadata: dict | None) -> dict:
    metadata = metadata or {}

    return {
        "document_id": metadata.get("document_id"),
        "version": metadata.get("version"),
        "file_name": metadata.get("file_name") or metadata.get("source"),
        "chunk_index": metadata.get("chunk_index"),
        "page_number": metadata.get("page_number"),
        "paragraph_index": metadata.get("paragraph_index"),
        "section_path": metadata.get("section_path"),
    }


# ============================================================
# 1. knowledge_search
# ============================================================


class KnowledgeSearchArgs(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        description="要在知识库中检索的问题或关键词",
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=10,
        description="返回的知识片段数量，默认 5",
    )


async def knowledge_search(
    args: KnowledgeSearchArgs,
    context: ToolContext,
) -> ToolResult:
    documents = await retrieve_documents(
        query=args.query,
        user_id=context.user_id,
        top_k=args.top_k,
        min_similarity=settings.retrieval_min_similarity,
    )

    if not documents:
        return ToolResult(
            ok=True,
            summary="知识库中没有检索到相关片段",
            data={"results": []},
        )

    results = []

    for index, document in enumerate(documents, start=1):
        metadata = _compact_metadata(document.get("metadata"))

        results.append({
            "rank": index,
            "chunk_id": document.get("id"),
            "document_id": metadata["document_id"],
            "file_name": metadata["file_name"],
            "version": metadata["version"],
            "page_number": metadata["page_number"],
            "section_path": metadata["section_path"],
            "similarity": document.get("similarity"),
            "hybrid_score": document.get("hybrid_score"),
            "snippet": _truncate(document.get("content")),
        })

    summary = (
        f"检索到 {len(results)} 个相关知识片段，"
        f"最高相似度 {results[0]['similarity']:.3f}"
        if isinstance(results[0]["similarity"], (int, float))
        else f"检索到 {len(results)} 个相关知识片段"
    )

    return ToolResult(
        ok=True,
        summary=summary,
        data={"results": results},
    )


# ============================================================
# 2. document_lookup
# ============================================================


class DocumentLookupArgs(BaseModel):
    name_contains: str | None = Field(
        default=None,
        max_length=200,
        description="按文件名模糊筛选，不传则返回最近的文档",
    )

    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="最多返回的文档数量，默认 10",
    )


async def document_lookup(
    args: DocumentLookupArgs,
    context: ToolContext,
) -> ToolResult:
    documents = await list_documents(user_id=context.user_id)

    keyword = (args.name_contains or "").strip().lower()

    if keyword:
        documents = [
            document
            for document in documents
            if keyword in (document.get("file_name") or "").lower()
        ]

    documents = documents[: args.limit]

    if not documents:
        return ToolResult(
            ok=True,
            summary="没有找到匹配的文档",
            data={"documents": []},
        )

    items = [
        {
            "document_id": document.get("document_id"),
            "file_name": document.get("file_name"),
            "version": document.get("version"),
            "chunk_count": document.get("chunk_count"),
        }
        for document in documents
    ]

    return ToolResult(
        ok=True,
        summary=f"找到 {len(items)} 份文档",
        data={"documents": items},
    )


# ============================================================
# 3. chunk_lookup
# ============================================================


class ChunkLookupArgs(BaseModel):
    document_id: str = Field(
        min_length=1,
        max_length=64,
        description="目标文档的 document_id",
    )

    chunk_index: int | None = Field(
        default=None,
        ge=0,
        description="指定要查看的 Chunk 序号（0 起），不传则返回开头若干条",
    )

    version: int | None = Field(
        default=None,
        ge=1,
        description="文档版本号，不传则使用最新版本",
    )


async def chunk_lookup(
    args: ChunkLookupArgs,
    context: ToolContext,
) -> ToolResult:
    document = await get_document_by_id(
        document_id=args.document_id,
        user_id=context.user_id,
    )

    if document is None:
        return ToolResult(
            ok=False,
            summary="文档不存在或没有访问权限",
            error="DOCUMENT_NOT_FOUND",
        )

    target_version = args.version or document.get("version") or 1

    chunks = await get_document_version_chunks(
        document_id=args.document_id,
        user_id=context.user_id,
        version=int(target_version),
    )

    if not chunks:
        return ToolResult(
            ok=True,
            summary=f"文档 v{target_version} 没有可用的 Chunk",
            data={"document_id": args.document_id, "chunks": []},
        )

    start = 0

    if args.chunk_index is not None:
        # 返回命中的 Chunk 及其前后各一条，便于查看上下文
        start = max(0, args.chunk_index - 1)
    else:
        start = 0

    window = chunks[start:start + MAX_CHUNK_ITEMS]

    items = []

    for index in range(start, start + len(window)):
        chunk = window[index - start]
        metadata = chunk.get("langchain_metadata") or {}

        items.append({
            "chunk_id": chunk.get("chunk_id"),
            "chunk_index": metadata.get("chunk_index"),
            "page_number": metadata.get("page_number"),
            "section_path": metadata.get("section_path"),
            "char_start": metadata.get("char_start"),
            "char_end": metadata.get("char_end"),
            "is_match": args.chunk_index is not None
            and metadata.get("chunk_index") == args.chunk_index,
            "content": _truncate(chunk.get("content"), 600),
        })

    return ToolResult(
        ok=True,
        summary=(
            f"文档《{document.get('file_name')}》v{target_version} "
            f"共 {len(chunks)} 个 Chunk，返回第 {start + 1}–"
            f"{start + len(items)} 条"
        ),
        data={
            "document_id": args.document_id,
            "file_name": document.get("file_name"),
            "version": target_version,
            "total": len(chunks),
            "chunks": items,
        },
    )


# ============================================================
# 4. knowledge_answer
# ============================================================


class KnowledgeAnswerArgs(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        description="需要基于知识库回答的问题",
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=10,
        description="参与回答的知识片段数量，默认 5",
    )


async def knowledge_answer(
    args: KnowledgeAnswerArgs,
    context: ToolContext,
) -> ToolResult:
    result = await generate_answer(
        query=args.query,
        user_id=context.user_id,
        top_k=args.top_k,
    )

    if result.get("status") != "success":
        error = result.get("error") or {}

        return ToolResult(
            ok=False,
            summary=error.get("message") or "基于知识库回答失败",
            error=error.get("code") or "RAG_ERROR",
        )

    sources = [
        {
            "citation": source.get("citation"),
            "chunk_id": source.get("chunk_id"),
            "document_id": source.get("document_id"),
            "file_name": source.get("file_name"),
            "page_number": source.get("page_number"),
            "section_path": source.get("section_path"),
        }
        for source in result.get("sources") or []
    ]

    return ToolResult(
        ok=True,
        summary=(
            f"已基于 {len(sources)} 个知识片段生成回答"
            if sources
            else "知识库中没有找到依据，已返回拒答说明"
        ),
        data={
            "answer": result.get("answer"),
            "grounded": result.get("grounded"),
            "no_evidence": result.get("no_evidence"),
            "sources": sources,
        },
    )


# ============================================================
# 注册
# ============================================================


def build_registry() -> ToolRegistry:
    """构建默认工具注册表。"""

    registry = ToolRegistry()

    registry.register(
        AgentTool(
            name="knowledge_search",
            description=(
                "在用户自己的知识库中做混合检索（向量 + 关键词），"
                "返回相关知识片段及其文档、页码、相似度。"
                "适合先了解有哪些资料，再决定是否深入。"
            ),
            args_model=KnowledgeSearchArgs,
            handler=knowledge_search,
        )
    )

    registry.register(
        AgentTool(
            name="document_lookup",
            description=(
                "查询当前用户有权限访问的文档列表，"
                "可按文件名模糊筛选，返回 document_id、版本和 Chunk 数量。"
            ),
            args_model=DocumentLookupArgs,
            handler=document_lookup,
        )
    )

    registry.register(
        AgentTool(
            name="chunk_lookup",
            description=(
                "查看指定文档某个版本的具体 Chunk 内容，"
                "可指定 chunk_index 获取命中片段及其前后上下文。"
                "需要先通过 document_lookup 或检索结果拿到 document_id。"
            ),
            args_model=ChunkLookupArgs,
            handler=chunk_lookup,
        )
    )

    registry.register(
        AgentTool(
            name="knowledge_answer",
            description=(
                "基于知识库直接生成带引用编号的回答。"
                "适合用户问题明确、只需一次检索即可回答的场景；"
                "该工具内部会调用大模型，成本较高。"
            ),
            args_model=KnowledgeAnswerArgs,
            handler=knowledge_answer,
        )
    )

    return registry
