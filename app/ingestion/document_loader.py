from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader

from app.ingestion.docx_loader import load_docx_text


def _load_pdf(path: Path) -> list[Document]:
    """用 pypdf 直接读取 PDF，每页一个 Document。

    元数据 page 为 0 起始页号，由 text_splitter 转换为 1 起始页码。
    """

    reader = PdfReader(str(path))

    documents = []

    for page_index, page in enumerate(reader.pages):
        text = page.extract_text() or ""

        documents.append(
            Document(
                page_content=text,
                metadata={
                    "source": str(path),
                    "page": page_index,
                },
            )
        )

    return documents


def _read_text(path: Path) -> str:
    """读取文本文件，兼容 UTF-8（含 BOM）与中文 GB 系列编码。"""

    raw = path.read_bytes()

    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue

    return raw.decode("utf-8", errors="replace")


def _load_text(path: Path) -> list[Document]:
    return [
        Document(
            page_content=_read_text(path),
            metadata={"source": str(path)},
        )
    ]


def load_document(file_path: str) -> list[Document]:
    """
    根据文件类型加载文档。

    支持：
    - PDF
    - DOCX（转为 Markdown 风格文本，保留标题层级与表格）
    - TXT / Markdown
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")

    suffix = path.suffix.lower()

    if suffix == ".pdf":
        documents = _load_pdf(path)

    elif suffix in {".txt", ".md", ".markdown"}:
        documents = _load_text(path)

    elif suffix == ".docx":
        text = load_docx_text(path)

        if not text.strip():
            raise ValueError("DOCX 文档没有可提取的文本内容")

        documents = [Document(page_content=text)]

    else:
        raise ValueError(f"暂不支持的文件格式：{suffix}")

    # 统一补充来源信息
    for document in documents:
        document.metadata["source"] = path.name

    return documents
