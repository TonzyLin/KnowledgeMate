"""
历史文档定位元数据回填。

背景：
- 新上传的文档在切分时会写入 char_start / char_end /
  paragraph_index / content_type / section_path。
- 早期入库的文档只有 content 与 chunk_index，缺少定位信息，
  导致「引用定位」对这些文档不可用。

做法：
1. 取出某文档某版本的全部 Chunk（按 chunk_index 升序）。
2. 通过相邻 Chunk 的前后缀重叠，重建一份连续文本。
3. 在该文本上推出每个 Chunk 的字符区间、段落序号、章节路径与内容类型。
4. 只补齐缺失字段，绝不覆盖已有值（幂等，可重复执行）。

准确性说明：
- 重建文本来自 Chunk 本身，不是原始文件，因此偏移是
  「重建文本中的位置」，会写入 position_accuracy=reconstructed 标记。
- 若原始文件仍然保留，重新上传/更新可得到与原文完全一致的偏移。
- page_number 无法从文本推断，保持为空，不伪造。
"""

import argparse
import asyncio
import json
import logging
import re
import uuid

from sqlalchemy import text

from app.database.engine import get_engine
from app.ingestion.document_file_service import STORAGE_ROOT
from app.ingestion.document_service import (
    get_document_by_id,
    get_document_version_chunks,
    list_document_versions,
    list_documents,
)
from app.ingestion.text_splitter import (
    _TABLE_LINE_RE,
    _build_heading_index,
    _heading_path,
)


logger = logging.getLogger(__name__)


# 单次回填最多处理的 Chunk 数，避免异常文档拖垮服务
MAX_CHUNKS_PER_DOCUMENT = 5000

# 重叠探测的最大长度（KMP 线性，限制上限只是防御超长 Chunk）
MAX_OVERLAP_PROBE = 4000

# 磁盘临时文件名形如 uuid4().hex + 扩展名（32 位十六进制）
_STORAGE_NAME_RE = re.compile(r"^[0-9a-f]{32}(\.[A-Za-z0-9]+)?$")


def looks_like_storage_name(name: str | None) -> bool:
    """判断文件名是否是磁盘随机名（说明原始文件名丢失）。"""

    if not name:
        return False

    return bool(_STORAGE_NAME_RE.match(name.strip()))


def _build_prefix_table(pattern: str) -> list[int]:
    """KMP 前缀表。"""

    table = [0] * len(pattern)

    length = 0

    for index in range(1, len(pattern)):
        while length and pattern[index] != pattern[length]:
            length = table[length - 1]

        if pattern[index] == pattern[length]:
            length += 1
            table[index] = length

    return table


def longest_prefix_suffix(content: str, merged_tail: str) -> int:
    """
    返回 content 的最长前缀长度 k，使该前缀等于 merged_tail 的后缀。

    用于识别相邻 Chunk 之间的重叠区，复杂度 O(n)。
    """

    if not content or not merged_tail:
        return 0

    probe = min(len(content), len(merged_tail), MAX_OVERLAP_PROBE)

    if probe <= 0:
        return 0

    pattern = content[:probe]
    table = _build_prefix_table(pattern)

    length = 0

    for char in merged_tail[-probe:]:
        while length and char != pattern[length]:
            length = table[length - 1]

        if char == pattern[length]:
            length += 1

            # 完整匹配即为最长前缀，直接返回
            if length == len(pattern):
                return len(pattern)

    return length


def rebuild_document_text(contents: list[str]) -> tuple[str, list[int]]:
    """
    由有序 Chunk 重建连续文本。

    返回 (重建文本, 每个 Chunk 的起始偏移)。
    """

    if not contents:
        return "", []

    merged = contents[0]
    starts = [0]

    for content in contents[1:]:
        overlap = longest_prefix_suffix(content, merged)

        if overlap == 0:
            # 无法识别重叠（例如跨页），插入段落分隔，保持可读
            if merged and content:
                merged += "\n\n"

            starts.append(len(merged))
            merged += content
        else:
            start = len(merged) - overlap
            merged += content[overlap:]
            starts.append(start)

    return merged, starts


def detect_content_type(content: str) -> str:
    """判断 Chunk 的内容类型：code / table / text。"""

    stripped = content.strip()

    if stripped.startswith("```") and stripped.endswith("```"):
        return "code"

    table_lines = [
        line
        for line in content.splitlines()
        if _TABLE_LINE_RE.match(line)
    ]

    if len(table_lines) >= 2:
        return "table"

    return "text"


def build_metadata_patch(
    *,
    metadata: dict,
    content: str,
    char_start: int,
    char_end: int,
    paragraph_index: int,
    section_path: str | None,
) -> dict:
    """
    生成只包含「缺失字段」的补丁。

    已有值一律保留，保证不会破坏新文档的精确元数据。
    """

    patch: dict = {}

    if metadata.get("char_start") is None:
        patch["char_start"] = char_start

    if metadata.get("char_end") is None:
        patch["char_end"] = char_end

    if metadata.get("paragraph_index") is None:
        patch["paragraph_index"] = paragraph_index

    if not metadata.get("content_type"):
        patch["content_type"] = detect_content_type(content)

    # 算不出章节（文档没有标题）时留空，避免每次都被判定为「需要更新」
    if section_path and not metadata.get("section_path"):
        patch["section_path"] = section_path

    if patch:
        patch["position_accuracy"] = "reconstructed"

    return patch


async def backfill_document_metadata(
    document_id: str,
    user_id: str,
    version: int | None = None,
    dry_run: bool = False,
) -> dict:
    """
    回填单个文档某个版本的定位元数据。

    返回统计信息；dry_run=True 时只计算不写入。
    """

    document = await get_document_by_id(
        document_id=document_id,
        user_id=user_id,
    )

    if not document:
        return {
            "document_id": document_id,
            "status": "not_found",
            "message": "文档不存在或不属于当前用户",
        }

    target_version = (
        version if version is not None else document.get("version") or 1
    )

    chunks = await get_document_version_chunks(
        document_id=document_id,
        user_id=user_id,
        version=target_version,
    )

    if not chunks:
        return {
            "document_id": document_id,
            "version": target_version,
            "status": "empty",
            "message": "该版本没有 Chunk",
        }

    if len(chunks) > MAX_CHUNKS_PER_DOCUMENT:
        return {
            "document_id": document_id,
            "version": target_version,
            "status": "too_large",
            "message": (
                f"Chunk 数量超过上限 {MAX_CHUNKS_PER_DOCUMENT}，"
                "请分批处理"
            ),
        }

    def sort_key(item: dict) -> int:
        metadata = item.get("langchain_metadata") or {}
        index = metadata.get("chunk_index")

        return index if isinstance(index, int) else 0

    chunks.sort(key=sort_key)

    contents = [item.get("content") or "" for item in chunks]

    merged_text, starts = rebuild_document_text(contents)

    heading_positions, heading_titles = _build_heading_index(merged_text)

    updates: list[tuple[str, dict]] = []

    for item, char_start in zip(chunks, starts):
        content = item.get("content") or ""
        metadata = item.get("langchain_metadata") or {}

        char_end = char_start + len(content)

        patch = build_metadata_patch(
            metadata=metadata,
            content=content,
            char_start=char_start,
            char_end=char_end,
            paragraph_index=merged_text[:char_start].count("\n\n"),
            section_path=_heading_path(
                heading_positions,
                heading_titles,
                char_start,
            ),
        )

        chunk_id = item.get("chunk_id")

        if patch and chunk_id:
            updates.append((str(chunk_id), patch))

    summary = {
        "document_id": document_id,
        "version": target_version,
        "status": "success",
        "dry_run": dry_run,
        "chunk_count": len(chunks),
        "updated_chunks": len(updates),
        "skipped_chunks": len(chunks) - len(updates),
        "reconstructed_length": len(merged_text),
        "samples": [
            {
                "chunk_id": chunk_id,
                "patch": patch,
            }
            for chunk_id, patch in updates[:3]
        ],
    }

    if dry_run or not updates:
        return summary

    engine = get_engine()

    async with engine.begin() as conn:
        for chunk_id, patch in updates:
            await conn.execute(
                text("""
                    UPDATE knowledge_documents
                    SET langchain_metadata = (
                        COALESCE(
                            langchain_metadata::jsonb,
                            '{}'::jsonb
                        )
                        || CAST(:patch AS jsonb)
                    )::json
                    WHERE langchain_id = CAST(:chunk_id AS uuid)
                      AND langchain_metadata ->> 'user_id' = :user_id
                      AND langchain_metadata ->> 'document_id' = :document_id
                """),
                {
                    "patch": json.dumps(patch, ensure_ascii=False),
                    "chunk_id": chunk_id,
                    "user_id": user_id,
                    "document_id": document_id,
                },
            )

    logger.info(
        "定位元数据回填完成 | document_id=%s | version=%s | updated=%s/%s",
        document_id,
        target_version,
        len(updates),
        len(chunks),
    )

    return summary


async def repair_source_names(
    user_id: str | None = None,
    dry_run: bool = False,
) -> dict:
    """
    修复历史文档的文件名。

    早期入库把磁盘随机名写进了 source，导致列表与引用来源
    显示 32 位十六进制文件名。这里用 document_tasks 中保存的
    原始文件名覆盖，只处理「确实像磁盘随机名」的记录。

    返回每条修复记录，便于核对。
    """

    engine = get_engine()

    conditions = [
        "langchain_metadata ->> 'source' ~ '^[0-9a-f]{32}(\\.[A-Za-z0-9]+)?$'"
    ]

    params: dict = {}

    if user_id:
        conditions.append("langchain_metadata ->> 'user_id' = :user_id")
        params["user_id"] = user_id

    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(f"""
                    SELECT DISTINCT
                        langchain_metadata ->> 'document_id' AS document_id,
                        langchain_metadata ->> 'user_id' AS user_id,
                        langchain_metadata ->> 'source' AS source
                    FROM knowledge_documents
                    WHERE {" AND ".join(conditions)}
                      AND langchain_metadata ->> 'document_id' IS NOT NULL
                """),
                params,
            )
        ).mappings().all()

        repairs = []

        for row in rows:
            original_name = (
                await conn.execute(
                    text("""
                        SELECT file_name
                        FROM document_tasks
                        WHERE document_id = :document_id
                          AND user_id = :user_id
                          AND file_name IS NOT NULL
                        ORDER BY created_at DESC
                        LIMIT 1
                    """),
                    {
                        "document_id": row["document_id"],
                        "user_id": row["user_id"],
                    },
                )
            ).scalar()

            if not original_name:
                continue

            if looks_like_storage_name(original_name):
                # 任务表里也是随机名，说明无法恢复，保持原样
                continue

            repairs.append(
                {
                    "document_id": row["document_id"],
                    "user_id": row["user_id"],
                    "current_source": row["source"],
                    "file_name": original_name,
                }
            )

    if dry_run or not repairs:
        return {
            "status": "success",
            "dry_run": dry_run,
            "repaired": 0,
            "candidates": repairs,
        }

    async with engine.begin() as conn:
        for item in repairs:
            await conn.execute(
                text("""
                    UPDATE knowledge_documents
                    SET langchain_metadata = (
                        langchain_metadata::jsonb
                        || jsonb_build_object(
                            'source',
                            CAST(:file_name AS text)
                        )
                    )::json
                    WHERE langchain_metadata ->> 'document_id' = :document_id
                      AND langchain_metadata ->> 'user_id' = :user_id
                      AND langchain_metadata ->> 'source' = :current_source
                """),
                {
                    "file_name": item["file_name"],
                    "document_id": item["document_id"],
                    "user_id": item["user_id"],
                    "current_source": item["current_source"],
                },
            )

    logger.info("文件名修复完成 | 修复文档数=%s", len(repairs))

    return {
        "status": "success",
        "dry_run": False,
        "repaired": len(repairs),
        "candidates": repairs,
    }


async def adopt_existing_uploads(
    dry_run: bool = False,
    limit: int = 500,
) -> dict:
    """
    把磁盘上仍然存在的历史上传文件重新关联到文档版本。

    判定依据：文件 SHA-256 与 Chunk 元数据中的 file_hash 完全一致。
    只登记尚未登记的 (document_id, version)，不会覆盖已有记录。

    用途：功能上线前上传的文档，文件还在磁盘但没有映射记录，
    「打开原文」会误报未保留。
    """

    from app.ingestion.file_utils import calculate_file_hash

    upload_dir = STORAGE_ROOT / "uploads"

    if not upload_dir.is_dir():
        return {
            "status": "empty",
            "message": "storage/uploads 目录不存在",
            "adopted": 0,
            "candidates": [],
        }

    files = sorted(
        path
        for path in upload_dir.iterdir()
        if path.is_file()
    )[:limit]

    engine = get_engine()
    candidates: list[dict] = []

    async with engine.connect() as conn:
        for path in files:
            try:
                file_hash = calculate_file_hash(str(path))
            except OSError:
                logger.exception("计算文件哈希失败：%s", path)
                continue

            row = (
                await conn.execute(
                    text("""
                        SELECT
                            langchain_metadata ->> 'document_id' AS document_id,
                            langchain_metadata ->> 'user_id' AS user_id,
                            langchain_metadata ->> 'source' AS source,
                            COALESCE(
                                CASE
                                    WHEN (langchain_metadata ->> 'version')
                                        ~ '^[0-9]+$'
                                    THEN (langchain_metadata ->> 'version')::INTEGER
                                    ELSE NULL
                                END,
                                1
                            ) AS version
                        FROM knowledge_documents
                        WHERE langchain_metadata ->> 'file_hash' = :file_hash
                        ORDER BY version DESC
                        LIMIT 1
                    """),
                    {"file_hash": file_hash},
                )
            ).mappings().first()

            if not row:
                continue

            exists = (
                await conn.execute(
                    text("""
                        SELECT 1 FROM document_files
                        WHERE document_id = :document_id
                          AND version = :version
                        LIMIT 1
                    """),
                    {
                        "document_id": row["document_id"],
                        "version": row["version"],
                    },
                )
            ).first()

            if exists:
                continue

            task_file_name = None

            # 元数据里的文件名可能仍是磁盘随机名，优先用任务表里的原始名
            if not row["source"] or looks_like_storage_name(row["source"]):
                task_file_name = (
                    await conn.execute(
                        text("""
                            SELECT file_name
                            FROM document_tasks
                            WHERE document_id = :document_id
                              AND user_id = :user_id
                              AND file_name IS NOT NULL
                            ORDER BY created_at DESC
                            LIMIT 1
                        """),
                        {
                            "document_id": row["document_id"],
                            "user_id": row["user_id"],
                        },
                    )
                ).scalar()

            display_name = (
                task_file_name
                or row["source"]
                or path.name
            )

            candidates.append(
                {
                    "document_id": row["document_id"],
                    "user_id": row["user_id"],
                    "version": row["version"],
                    "file_name": display_name,
                    "storage_path": str(path.resolve()),
                    "file_size": path.stat().st_size,
                }
            )

    if dry_run or not candidates:
        return {
            "status": "success",
            "dry_run": dry_run,
            "adopted": 0,
            "candidates": candidates,
        }

    async with engine.begin() as conn:
        for item in candidates:
            # 并发安全：唯一约束保证同一版本不会重复登记
            await conn.execute(
                text("""
                    INSERT INTO document_files (
                        id, document_id, user_id, version,
                        file_name, file_size, storage_path, created_at
                    )
                    VALUES (
                        :id, :document_id, :user_id, :version,
                        :file_name, :file_size, :storage_path, NOW()
                    )
                    ON CONFLICT (document_id, version) DO NOTHING
                """),
                {
                    "id": str(uuid.uuid4()),
                    **item,
                },
            )

    logger.info("历史原始文件关联完成 | 数量=%s", len(candidates))

    return {
        "status": "success",
        "dry_run": False,
        "adopted": len(candidates),
        "candidates": candidates,
    }


# 供 adopt_existing_uploads 使用


async def backfill_document_all_versions(
    document_id: str,
    user_id: str,
    dry_run: bool = False,
) -> dict:
    """
    回填某文档所有历史版本。

    历史版本在回滚后仍可被查看，因此同样需要定位信息。
    """

    versions = await list_document_versions(
        document_id=document_id,
        user_id=user_id,
    )

    if not versions:
        return {
            "document_id": document_id,
            "status": "not_found",
            "message": "文档不存在或没有可用版本",
        }

    results = []
    updated_chunks = 0

    for item in versions:
        version = item.get("version")

        if not isinstance(version, int):
            continue

        result = await backfill_document_metadata(
            document_id=document_id,
            user_id=user_id,
            version=version,
            dry_run=dry_run,
        )

        updated_chunks += result.get("updated_chunks") or 0
        results.append(result)

    return {
        "document_id": document_id,
        "status": "success",
        "dry_run": dry_run,
        "version_count": len(results),
        "updated_chunks": updated_chunks,
        "versions": results,
    }


async def backfill_user_documents(
    user_id: str,
    dry_run: bool = False,
) -> dict:
    """回填某个用户全部文档的当前版本。"""

    documents = await list_documents(user_id=user_id)

    results = []
    updated_chunks = 0

    for document in documents:
        document_id = document.get("document_id")

        if not document_id:
            continue

        result = await backfill_document_metadata(
            document_id=document_id,
            user_id=user_id,
            dry_run=dry_run,
        )

        results.append(result)
        updated_chunks += result.get("updated_chunks") or 0

    return {
        "user_id": user_id,
        "document_count": len(results),
        "updated_chunks": updated_chunks,
        "documents": results,
    }


def _mask_secret(value: str | None) -> str:
    if not value:
        return "<empty>"

    return f"<set len={len(value)}>"


async def _main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "回填历史文档的定位元数据"
            "（char_start / char_end / paragraph_index / content_type / section_path）"
        ),
    )

    parser.add_argument("--user-id", help="只处理该用户")
    parser.add_argument("--document-id", help="只处理该文档")
    parser.add_argument("--version", type=int, help="指定文档版本")
    parser.add_argument(
        "--all-versions",
        action="store_true",
        help="回填该文档的全部历史版本（需配合 --document-id）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只输出将要写入的内容，不修改数据库",
    )
    parser.add_argument(
        "--repair-source-names",
        action="store_true",
        help="修复历史数据显示为磁盘随机文件名的问题（可与 --dry-run 组合）",
    )

    parser.add_argument(
        "--adopt-uploads",
        action="store_true",
        help="把磁盘上仍存在的历史文件按哈希重新关联到文档版本（支持 --dry-run）",
    )

    args = parser.parse_args()

    if args.adopt_uploads:
        result = await adopt_existing_uploads(dry_run=args.dry_run)

        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.repair_source_names:
        result = await repair_source_names(
            user_id=args.user_id,
            dry_run=args.dry_run,
        )

        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.document_id and not args.user_id:
        parser.error("使用 --document-id 时必须同时提供 --user-id")

    if args.document_id:
        if args.all_versions:
            result = await backfill_document_all_versions(
                document_id=args.document_id,
                user_id=args.user_id,
                dry_run=args.dry_run,
            )
        else:
            result = await backfill_document_metadata(
                document_id=args.document_id,
                user_id=args.user_id,
                version=args.version,
                dry_run=args.dry_run,
            )

        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if not args.user_id:
        parser.error("必须提供 --user-id 或 --document-id")

    result = await backfill_user_documents(
        user_id=args.user_id,
        dry_run=args.dry_run,
    )

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    asyncio.run(_main())
