
import hashlib
from pathlib import Path


def calculate_file_hash(file_path: str) -> str:
    """
    计算文件的 SHA-256 指纹。

    使用分块读取，避免一次性将大文件全部加载到内存。
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{file_path}")

    sha256 = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)

    return sha256.hexdigest()
