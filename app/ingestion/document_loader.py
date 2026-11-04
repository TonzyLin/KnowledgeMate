
from pathlib import Path

from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
)
from langchain_core.documents import Document


def load_document(file_path: str) -> list[Document]:
    """
    根据文件类型加载文档。

    支持：
    - PDF
    - TXT
    - Markdown
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")

    suffix = path.suffix.lower()

    if suffix == ".pdf":
        loader = PyPDFLoader(str(path))

    elif suffix in {".txt", ".md"}:
        loader = TextLoader(
            str(path),
            encoding="utf-8",
            autodetect_encoding=True,
        )

    else:
        raise ValueError(f"暂不支持的文件格式：{suffix}")

    documents = loader.load()

    # 统一补充来源信息
    for document in documents:
        document.metadata["source"] = path.name

    return documents
