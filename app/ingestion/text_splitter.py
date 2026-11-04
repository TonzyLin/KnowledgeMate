
import bisect
import re

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config.settings import settings


# 围栏代码块（``` ... ```），整体保留不拆分
_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```")

# Markdown 标题
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$", re.M)

# Markdown 表格行
_TABLE_LINE_RE = re.compile(r"^[ \t]*\|.*\|[ \t]*$")

# 代码块/表格允许的最大长度系数（相对 chunk_size）
_ATOMIC_SIZE_FACTOR = 2

# 相邻文本块合并的最小长度（低于 chunk_size 的这个比例时尝试合并）
_MERGE_RATIO = 0.6


def _build_splitter() -> RecursiveCharacterTextSplitter:
    """构造递归字符切分器。

    分隔符优先按标题切分，其次按段落、句子，
    以便切分结果尽量落在章节边界上。
    """

    return RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=[
            "\n## ",
            "\n### ",
            "\n#### ",
            "\n\n",
            "\n",
            "。",
            "！",
            "？",
            "；",
            "，",
            " ",
            "",
        ],
        add_start_index=True,
    )


def _split_text_region(
    text: str,
    start: int,
    end: int,
) -> list[tuple[int, int, str]]:
    """
    把一段纯文本区域按行划分为「普通文本」与「表格」块。

    连续以 | 开头并结尾的行视为一个表格块，整体保留。
    """

    region = text[start:end]

    if not region:
        return []

    blocks: list[tuple[int, int, str]] = []

    position = start
    buffer_start: int | None = None
    buffer_kind: str | None = None

    for line in region.splitlines(keepends=True):
        kind = "table" if _TABLE_LINE_RE.match(line) else "text"
        line_end = position + len(line)

        if buffer_kind is None:
            buffer_start = position
            buffer_kind = kind
        elif kind != buffer_kind:
            if buffer_start is not None:
                blocks.append((buffer_start, position, buffer_kind))

            buffer_start = position
            buffer_kind = kind

        position = line_end

    if buffer_start is not None and buffer_kind is not None:
        blocks.append((buffer_start, position, buffer_kind))

    return blocks


def _iter_blocks(text: str) -> list[tuple[int, int, str]]:
    """
    将文本切分为不可再分的块序列，返回 (start, end, kind)。

    kind 取值：code / table / text
    """

    blocks: list[tuple[int, int, str]] = []
    cursor = 0

    for match in _CODE_FENCE_RE.finditer(text):
        if match.start() > cursor:
            blocks.extend(
                _split_text_region(text, cursor, match.start())
            )

        blocks.append((match.start(), match.end(), "code"))
        cursor = match.end()

    if cursor < len(text):
        blocks.extend(_split_text_region(text, cursor, len(text)))

    return blocks


def _make_chunk(
    content: str,
    char_start: int,
    char_end: int,
    content_type: str,
) -> Document:
    """构造一个带定位信息的 Chunk。"""

    return Document(
        page_content=content,
        metadata={
            "char_start": char_start,
            "char_end": char_end,
            "content_type": content_type,
        },
    )


def _split_blocks(
    text: str,
    blocks: list[tuple[int, int, str]],
    splitter: RecursiveCharacterTextSplitter,
) -> list[Document]:
    """按块切分，代码块与表格尽量保持完整。"""

    chunk_size = settings.chunk_size
    atomic_limit = chunk_size * _ATOMIC_SIZE_FACTOR

    chunks: list[Document] = []

    for start, end, kind in blocks:
        block_text = text[start:end]

        if not block_text.strip():
            continue

        # 代码块与表格：长度可接受时整体保留，避免结构被拆散
        if kind in ("code", "table") and len(block_text) <= atomic_limit:
            chunks.append(
                _make_chunk(
                    block_text,
                    start,
                    start + len(block_text),
                    kind,
                )
            )
            continue

        documents = splitter.create_documents([block_text])

        for document in documents:
            relative_start = document.metadata.get("start_index", 0)

            if not isinstance(relative_start, int) or relative_start < 0:
                relative_start = 0

            absolute_start = start + relative_start
            absolute_end = absolute_start + len(document.page_content)

            chunks.append(
                _make_chunk(
                    document.page_content,
                    absolute_start,
                    absolute_end,
                    kind,
                )
            )

    return chunks


def _build_heading_index(text: str) -> tuple[list[int], list[str]]:
    """提取标题位置与标题层级信息，用于计算章节路径。"""

    positions: list[int] = []
    titles: list[tuple[int, str]] = []

    for match in _HEADING_RE.finditer(text):
        positions.append(match.start())
        titles.append((len(match.group(1)), match.group(2).strip()))

    return positions, [f"{level}:{title}" for level, title in titles]


def _heading_path(
    positions: list[int],
    titles: list[str],
    offset: int,
) -> str | None:
    """根据偏移量计算所属章节路径，例如「第二章 > 2.1 概述」。"""

    if not positions:
        return None

    index = bisect.bisect_right(positions, offset)

    if index == 0:
        return None

    stack: list[tuple[int, str]] = []

    for raw in titles[:index]:
        level_text, _, title = raw.partition(":")
        level = int(level_text)

        while stack and stack[-1][0] >= level:
            stack.pop()

        stack.append((level, title))

    if not stack:
        return None

    return " > ".join(title for _, title in stack)


def _section_id(
    positions: list[int],
    offset: int,
) -> int:
    """返回偏移量所处的章节序号，用于避免跨章节合并。"""

    if not positions:
        return 0

    return bisect.bisect_right(positions, offset)


def _merge_small_chunks(
    chunks: list[Document],
    text: str,
    heading_positions: list[int],
) -> list[Document]:
    """
    合并同一章节内过短的相邻文本 Chunk。

    合并时按原文重新切片，避免重叠区被重复拼接。
    """

    if not chunks:
        return []

    chunk_size = settings.chunk_size
    merge_limit = int(chunk_size * _MERGE_RATIO)

    merged: list[Document] = [chunks[0]]

    for chunk in chunks[1:]:
        previous = merged[-1]

        prev_meta = previous.metadata
        curr_meta = chunk.metadata

        same_type = (
            prev_meta.get("content_type") == "text"
            and curr_meta.get("content_type") == "text"
        )

        same_section = _section_id(
            heading_positions,
            prev_meta["char_start"],
        ) == _section_id(heading_positions, curr_meta["char_start"])

        prev_length = len(previous.page_content)
        combined_end = curr_meta["char_end"]
        combined_length = combined_end - prev_meta["char_start"]

        if (
            same_type
            and same_section
            and prev_length < merge_limit
            and combined_length <= chunk_size
        ):
            prev_meta["char_end"] = combined_end
            previous.page_content = text[
                prev_meta["char_start"]:combined_end
            ]
            continue

        merged.append(chunk)

    return merged


def split_documents(
    documents: list[Document],
) -> list[Document]:
    """
    将加载后的文档切分成多个 Chunk。

    每个 Chunk：
    - 最大长度：settings.chunk_size，重叠 settings.chunk_overlap
    - 代码块、Markdown 表格尽量整体保留
    - 保留原始文档元数据
    - 附加定位信息：char_start、char_end、paragraph_index、page_number
    - 附加结构信息：section_path、content_type
    - 附加全局顺序号：chunk_index
    """

    if not documents:
        return []

    splitter = _build_splitter()

    chunks: list[Document] = []

    # 逐份来源文档切分，以便按该文档自身的文本计算字符偏移与段落序号。
    for document in documents:
        source_text = document.page_content or ""

        blocks = _iter_blocks(source_text)
        document_chunks = _split_blocks(source_text, blocks, splitter)

        heading_positions, heading_titles = _build_heading_index(
            source_text
        )

        document_chunks = _merge_small_chunks(
            document_chunks,
            source_text,
            heading_positions,
        )

        for chunk in document_chunks:
            metadata = chunk.metadata

            char_start = metadata["char_start"]
            char_end = metadata["char_end"]

            metadata["paragraph_index"] = source_text[
                :char_start
            ].count("\n\n")

            metadata["section_path"] = _heading_path(
                heading_positions,
                heading_titles,
                char_start,
            )

            page = document.metadata.get("page")

            if isinstance(page, int) and not isinstance(page, bool):
                metadata["page_number"] = page + 1
            else:
                metadata["page_number"] = None

            # 继承来源文档的元数据（source、document_id、user_id 等）
            merged_metadata = dict(document.metadata)
            merged_metadata.update(metadata)

            chunk.metadata = merged_metadata
            chunk.metadata["chunk_index"] = len(chunks)

            chunks.append(chunk)

    return chunks
