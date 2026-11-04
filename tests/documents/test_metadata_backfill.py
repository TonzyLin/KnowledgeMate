"""
历史文档定位元数据回填的单元测试。

覆盖：
1. 相邻 Chunk 重叠识别与文本重建。
2. 无法识别重叠时的分隔处理。
3. 内容类型判定。
4. 补丁只补齐缺失字段，保证幂等。
5. 原始文件路径必须位于 storage 目录内。
"""

from pathlib import Path

import pytest

from app.ingestion.document_file_service import resolve_storage_path
from app.ingestion.metadata_backfill import (
    build_metadata_patch,
    detect_content_type,
    longest_prefix_suffix,
    rebuild_document_text,
)


def test_longest_prefix_suffix_finds_overlap():
    assert longest_prefix_suffix("GHIJKLMN", "ABCDEFGHIJ") == 4
    assert longest_prefix_suffix("XYZ", "ABCDEFGHIJ") == 0


def test_longest_prefix_suffix_full_containment():
    # 新 Chunk 完全包含在已有文本尾部
    assert longest_prefix_suffix("cdef", "abcdef") == 4


def test_rebuild_document_text_merges_overlap():
    merged, starts = rebuild_document_text([
        "0123456789ABCDEFGHIJ",
        "GHIJKLMNOPQRSTUVWXYZ",
    ])

    assert merged == "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    assert starts == [0, 16]


def test_rebuild_document_text_inserts_separator_without_overlap():
    merged, starts = rebuild_document_text(["第一页内容。", "第二页内容。"])

    assert merged == "第一页内容。\n\n第二页内容。"
    assert starts == [0, 8]


def test_rebuild_document_text_offsets_point_to_content():
    contents = [
        "第一章 概述\n\n这是第一章的正文内容，用于验证偏移。",
        "用于验证偏移。后续内容继续。",
        "以及最后一段。",
    ]

    merged, starts = rebuild_document_text(contents)

    for content, start in zip(contents, starts):
        assert merged[start:start + len(content)] == content


def test_detect_content_type():
    assert detect_content_type("```py\nprint(1)\n```") == "code"
    assert detect_content_type("| a | b |\n| --- | --- |\n| 1 | 2 |") == "table"
    assert detect_content_type("普通的一段文字") == "text"


def test_build_metadata_patch_only_fills_missing():
    patch = build_metadata_patch(
        metadata={"char_start": 10, "char_end": 20, "content_type": "text"},
        content="内容",
        char_start=99,
        char_end=100,
        paragraph_index=3,
        section_path="第一章",
    )

    assert "char_start" not in patch
    assert "char_end" not in patch
    assert "content_type" not in patch
    assert patch["paragraph_index"] == 3
    assert patch["section_path"] == "第一章"
    assert patch["position_accuracy"] == "reconstructed"


def test_build_metadata_patch_is_empty_when_complete():
    metadata = {
        "char_start": 0,
        "char_end": 10,
        "paragraph_index": 0,
        "content_type": "text",
        "section_path": "第一章",
    }

    patch = build_metadata_patch(
        metadata=metadata,
        content="内容",
        char_start=0,
        char_end=10,
        paragraph_index=0,
        section_path="第一章",
    )

    assert patch == {}


def test_build_metadata_patch_skips_unknown_section():
    # 没有标题时不要写入 section_path，否则每次回填都会被判定为需要更新
    patch = build_metadata_patch(
        metadata={
            "char_start": 0,
            "char_end": 10,
            "paragraph_index": 0,
            "content_type": "text",
        },
        content="内容",
        char_start=0,
        char_end=10,
        paragraph_index=0,
        section_path=None,
    )

    assert patch == {}


def test_resolve_storage_path_rejects_outside_storage():
    assert resolve_storage_path("") is None
    assert resolve_storage_path(str(Path("C:/Windows/win.ini"))) is None
    assert resolve_storage_path("/etc/passwd") is None


def test_resolve_storage_path_accepts_upload_dir():
    project_root = Path(__file__).resolve().parents[2]
    target = project_root / "storage" / "uploads" / "demo.md"

    resolved = resolve_storage_path(str(target))

    assert resolved is not None
    assert resolved.name == "demo.md"


def test_resolve_storage_path_normalizes_traversal():
    project_root = Path(__file__).resolve().parents[2]
    escaped = project_root / "storage" / "uploads" / ".." / ".." / "main.py"

    assert resolve_storage_path(str(escaped)) is None
