
from pathlib import Path

from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
)
from langchain_core.documents import Document

from app.ingestion.docx_loader import load_docx_text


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
        documents = PyPDFLoader(str(path)).load()

    elif suffix in {".txt", ".md", ".markdown"}:
        documents = TextLoader(
            str(path),
            encoding="utf-8",
            autodetect_encoding=True,
        ).load()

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
