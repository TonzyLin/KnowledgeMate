#
# from pathlib import Path
#
# from app.ingestion.file_utils import calculate_file_hash
#
#
# PROJECT_ROOT = Path(__file__).resolve().parent
# TEST_FILE = PROJECT_ROOT / "data" / "test_document.txt"
#
#
# def main():
#     print("========== 文件指纹测试 ==========")
#
#     # 第一次计算
#     hash_1 = calculate_file_hash(str(TEST_FILE))
#
#     # 第二次计算
#     hash_2 = calculate_file_hash(str(TEST_FILE))
#
#     print(f"文件：{TEST_FILE.name}")
#     print(f"第一次 SHA-256：{hash_1}")
#     print(f"第二次 SHA-256：{hash_2}")
#
#     assert hash_1 == hash_2, "同一个文件的指纹应该一致！"
#
#     print("\n测试通过：相同文件生成了相同指纹。")
#
#
# if __name__ == "__main__":
#     main()




from pathlib import Path

from app.ingestion.file_utils import calculate_file_hash


PROJECT_ROOT = Path(__file__).resolve().parent
TEST_FILE = PROJECT_ROOT / "data" / "test_document.txt"


def main():
    print("========== 文件指纹变化测试 ==========")

    original_hash = calculate_file_hash(str(TEST_FILE))

    # 创建一个临时测试文件
    temp_file = PROJECT_ROOT / "data" / "hash_test_temp.txt"

    try:
        # 写入与原文件不同的内容
        temp_file.write_text(
            "这是一个用于测试 SHA-256 的临时文件。",
            encoding="utf-8",
        )

        modified_hash = calculate_file_hash(str(temp_file))

        print(f"原文件指纹：{original_hash}")
        print(f"新文件指纹：{modified_hash}")

        assert original_hash != modified_hash, (
            "不同内容的文件应该生成不同指纹！"
        )

        print("\n测试通过：不同内容生成了不同指纹。")

    finally:
        if temp_file.exists():
            temp_file.unlink()


if __name__ == "__main__":
    main()
