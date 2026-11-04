"""DOCX 加载器与文件后缀兼容性测试（纯单元，不依赖数据库）。"""

import tempfile
import zipfile
from pathlib import Path

import pytest

from app.ingestion.docx_loader import load_docx_text
from app.ingestion.document_loader import load_document


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _paragraph(text: str, style: str | None = None) -> str:
    props = (
        f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
        if style
        else ""
    )
    return f"<w:p>{props}<w:r><w:t>{text}</w:t></w:r></w:p>"


def _table(rows: list[list[str]]) -> str:
    body = ""

    for row in rows:
        cells = "".join(
            f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"
            for text in row
        )
        body += f"<w:tr>{cells}</w:tr>"

    return f"<w:tbl>{body}</w:tbl>"


def _write_docx(path: Path, body: str) -> None:
    xml = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<w:document xmlns:w="{_W_NS}"><w:body>{body}</w:body></w:document>'
    )

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)


def test_headings_paragraphs_and_tables_become_markdown():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sample.docx"
        _write_docx(
            path,
            _paragraph("系统说明", "Heading1")
            + _paragraph("这是第一段正文。")
            + _paragraph("上传规范", "Heading2")
            + _table([["格式", "上限"], ["PDF", "20MB"]]),
        )

        documents = load_document(str(path))

        assert len(documents) == 1
        text = documents[0].page_content

        assert "# 系统说明" in text
        assert "## 上传规范" in text
        assert "| 格式 | 上限 |" in text
        assert "| --- | --- |" in text
        assert documents[0].metadata["source"] == "sample.docx"


def test_section_path_and_table_are_preserved_by_splitter():
    from app.ingestion.text_splitter import split_documents

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "structured.docx"
        _write_docx(
            path,
            _paragraph("用户手册", "Heading1")
            + _paragraph("本章介绍上传流程。")
            + _paragraph("格式清单", "Heading2")
            + _table([["格式", "上限"], ["DOCX", "20MB"]])
            + _paragraph("常见问题", "Heading2")
            + _paragraph("失败时请检查文件格式。"),
        )

        chunks = split_documents(load_document(str(path)))

        assert chunks
        sections = [c.metadata.get("section_path") for c in chunks]
        types = [c.metadata.get("content_type") for c in chunks]

        assert any(s and "用户手册" in s for s in sections)
        assert any(s and "格式清单" in s for s in sections)
        assert "table" in types
        assert all(
            isinstance(c.metadata.get("char_start"), int)
            for c in chunks
        )


def test_invalid_docx_raises_readable_error():
    with tempfile.TemporaryDirectory() as tmp:
        bad_zip = Path(tmp) / "bad.docx"
        bad_zip.write_bytes(b"not a zip file")

        with pytest.raises(ValueError, match="不是有效的 DOCX"):
            load_docx_text(bad_zip)

        missing_xml = Path(tmp) / "empty.docx"
        with zipfile.ZipFile(missing_xml, "w") as archive:
            archive.writestr("other.xml", "<x/>")

        with pytest.raises(ValueError, match="缺少"):
            load_docx_text(missing_xml)


def test_markdown_extension_is_supported():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "notes.markdown"
        path.write_text("# 标题\n\n正文内容。\n", encoding="utf-8")

        documents = load_document(str(path))

        assert len(documents) == 1
        assert "标题" in documents[0].page_content
