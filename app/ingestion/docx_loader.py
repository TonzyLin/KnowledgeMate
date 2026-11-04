"""
DOCX 文本提取（零第三方依赖）。

.docx 本质是 ZIP + OOXML。这里只用标准库读取
``word/document.xml``，把段落/标题/表格还原为 Markdown 风格文本，
以便复用项目已有的结构感知切分器：

- Word 标题样式 → ``# ~ ######``，用于生成 section_path
- Word 表格     → Markdown 表格，切分器会将其整体保留
- 段落之间用空行分隔，与 paragraph_index 的计算口径一致

不引入 python-docx / docx2txt，避免新增依赖与解析行为差异。
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# 单个 document.xml 的解压上限，防止构造超大文档耗尽内存
_MAX_XML_BYTES = 32 * 1024 * 1024

_HEADING_STYLE_RE = re.compile(
    r"^(?:heading|标题)\s*([1-6])$",
    re.IGNORECASE,
)

_BUILTIN_STYLE_LEVELS = {
    "title": 1,
    "subtitle": 2,
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
}


def _attr(element: ET.Element, name: str) -> str:
    return (element.get(f"{_W}{name}") or "").strip()


def _paragraph_text(paragraph: ET.Element) -> str:
    """提取段落文字，保留制表符与软换行，忽略已删除的修订文本。"""

    parts: list[str] = []

    for node in paragraph.iter():
        if node.tag == f"{_W}t":
            parts.append(node.text or "")
        elif node.tag == f"{_W}tab":
            parts.append("\t")
        elif node.tag in (f"{_W}br", f"{_W}cr"):
            parts.append("\n")

    return "".join(parts).strip()


def _heading_level(paragraph: ET.Element) -> int | None:
    """从 pStyle / outlineLvl 推断标题层级（1-6）。"""

    properties = paragraph.find(f"{_W}pPr")

    if properties is None:
        return None

    style = properties.find(f"{_W}pStyle")

    if style is not None:
        value = _attr(style, "val").strip().lower()
        match = _HEADING_STYLE_RE.match(value)

        if match:
            return int(match.group(1))

        if value in _BUILTIN_STYLE_LEVELS:
            return _BUILTIN_STYLE_LEVELS[value]

    outline = properties.find(f"{_W}outlineLvl")

    if outline is not None:
        value = _attr(outline, "val")

        if value.isdigit():
            return min(6, int(value) + 1)

    return None


def _table_markdown(table: ET.Element) -> str:
    """把 Word 表格转成 Markdown 表格（首行视为表头）。"""

    rows: list[list[str]] = []

    for row in table.findall(f"{_W}tr"):
        cells: list[str] = []

        for cell in row.findall(f"{_W}tc"):
            texts = [
                _paragraph_text(paragraph)
                for paragraph in cell.findall(f"{_W}p")
            ]
            cells.append("<br>".join(text for text in texts if text))

        if cells:
            rows.append(cells)

    if not rows:
        return ""

    width = max(len(row) for row in rows)
    lines: list[str] = []

    for index, row in enumerate(rows):
        padded = row + [""] * (width - len(row))
        escaped = [cell.replace("|", "\\|") for cell in padded]

        lines.append("| " + " | ".join(escaped) + " |")

        if index == 0:
            lines.append("| " + " | ".join(["---"] * width) + " |")

    return "\n".join(lines)


def load_docx_text(file_path: str | Path) -> str:
    """读取 .docx 并返回 Markdown 风格纯文本。"""

    path = Path(file_path)

    try:
        with zipfile.ZipFile(path) as archive:
            try:
                info = archive.getinfo("word/document.xml")
            except KeyError as exc:
                raise ValueError(
                    "不是有效的 DOCX 文件：缺少 word/document.xml"
                ) from exc

            if info.file_size > _MAX_XML_BYTES:
                raise ValueError("DOCX 内容过大，拒绝解析")

            xml = archive.read(info)
    except zipfile.BadZipFile as exc:
        raise ValueError("不是有效的 DOCX 文件（不是 ZIP 容器）") from exc

    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("DOCX 正文 XML 解析失败") from exc

    body = root.find(f"{_W}body")

    if body is None:
        raise ValueError("DOCX 缺少正文内容")

    blocks: list[str] = []

    for child in body:
        if child.tag == f"{_W}p":
            text = _paragraph_text(child)

            if not text:
                continue

            level = _heading_level(child)

            blocks.append(
                f"{'#' * level} {text}" if level else text
            )

        elif child.tag == f"{_W}tbl":
            table = _table_markdown(child)

            if table:
                blocks.append(table)

    return "\n\n".join(blocks)
