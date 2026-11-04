
from app.ingestion.document_loader import load_document
from app.ingestion.text_splitter import split_documents


def main():
    file_path = "data/test_document.txt"

    print("========== 第一步：加载文档 ==========")

    documents = load_document(file_path)

    print(f"文档加载成功，共 {len(documents)} 个 Document")

    for doc in documents:
        print("来源:", doc.metadata.get("source"))
        print("内容长度:", len(doc.page_content))

    print("\n========== 第二步：文本分块 ==========")

    chunks = split_documents(documents)

    print(f"分块成功，共 {len(chunks)} 个 Chunk")

    for chunk in chunks:
        print("\n--------------------")
        print("Chunk 序号:", chunk.metadata.get("chunk_index"))
        print("起始位置:", chunk.metadata.get("start_index"))
        print("内容长度:", len(chunk.page_content))
        print("来源:", chunk.metadata.get("source"))
        print("内容:", chunk.page_content)

    print("\n========== 文档处理测试完成 ==========")


if __name__ == "__main__":
    main()
