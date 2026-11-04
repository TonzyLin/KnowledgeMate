
from app.config.settings import settings
from app.database.connection import (
    check_database,
    check_pgvector,
)


def main():
    print("========== 配置检查 ==========")

    print("Chat Model:", settings.chat_model)
    print("Embedding Model:", settings.embedding_model)
    print("Chunk Size:", settings.chunk_size)

    print("\n========== PostgreSQL 检查 ==========")

    database_info = check_database()

    print("数据库名称:", database_info[0])
    print("数据库用户:", database_info[1])
    print("数据库连接成功！")

    print("\n========== pgvector 检查 ==========")

    vector_info = check_pgvector()

    if vector_info:
        print("扩展名称:", vector_info[0])
        print("扩展版本:", vector_info[1])
        print("pgvector 已启用！")
    else:
        print("pgvector 尚未启用！")

    print("\n所有基础环境检查完成！")


if __name__ == "__main__":
    main()
