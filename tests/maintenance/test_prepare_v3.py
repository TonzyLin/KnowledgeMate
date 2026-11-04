from pathlib import Path

from app.ingestion.file_utils import calculate_file_hash


def main():
    file_path = Path("data/test_document_v3.txt")

    if not file_path.exists():
        raise FileNotFoundError(
            f"测试文件不存在：{file_path}"
        )

    print("文件路径：", file_path.resolve())
    print("文件大小：", file_path.stat().st_size, "bytes")

    print("\n文件内容：")
    print(file_path.read_text(encoding="utf-8"))

    print("\nSHA256：")
    print(calculate_file_hash(str(file_path)))

    print("\nV3 测试文件检查通过！")


if __name__ == "__main__":
    main()