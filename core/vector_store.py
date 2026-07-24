"""
Chroma 向量库封装
使用本地 BGE-small-zh-v1.5 模型生成 Embedding，Chroma 持久化存储
"""
import os
from typing import List, Optional
from dotenv import load_dotenv
from langchain_core.documents import Document

load_dotenv()


# 全局单例
_vector_store = None
_embedding_model = None


def get_embedding_model():
    """获取本地 Embedding 模型（单例）"""
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model

    model_path = os.getenv("EMBEDDING_MODEL_PATH", "./models/embedding/bge-small-zh-v1.5")
    if not os.path.isdir(model_path):
        raise FileNotFoundError(
            f"Embedding 模型目录不存在: {model_path}\n"
            f"请下载 BGE-small-zh-v1.5 模型并放入该目录\n"
            f"下载地址: https://huggingface.co/BAAI/bge-small-zh-v1.5"
        )

    # 检测 PyTorch 是否支持 CUDA
    device = "cpu"
    try:
        import torch
        if torch.cuda.is_available():
            device = "cuda"
            print(f"[Embedding] 检测到 CUDA: {torch.cuda.get_device_name(0)}")
    except Exception:
        pass

    print(f"[Embedding] 加载本地模型: {model_path} (device={device})")
    from langchain_huggingface import HuggingFaceEmbeddings

    _embedding_model = HuggingFaceEmbeddings(
        model_name=model_path,
        model_kwargs={"device": device},
        encode_kwargs={"normalize_embeddings": True},
    )
    return _embedding_model


def get_vector_store():
    """获取 Chroma 向量库实例（单例）"""
    global _vector_store
    if _vector_store is not None:
        return _vector_store

    persist_dir = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
    os.makedirs(persist_dir, exist_ok=True)

    embedding = get_embedding_model()

    from langchain_chroma import Chroma

    _vector_store = Chroma(
        persist_directory=persist_dir,
        embedding_function=embedding,
        collection_name="rag_docs",
    )
    print(f"[向量库] Chroma 已加载，持久化目录: {persist_dir}")
    return _vector_store


def add_documents(chunks: List[Document], content_hash: str = None) -> int:
    """将文本块添加到向量库，返回添加的数量"""
    # 如果提供了 content_hash，写入每个 chunk 的 metadata
    if content_hash:
        for chunk in chunks:
            chunk.metadata["content_hash"] = content_hash
    vs = get_vector_store()
    ids = vs.add_documents(chunks)
    print(f"[向量库] 已添加 {len(ids)} 个文本块")
    return len(ids)


def search(query: str, k: int = 3, score_threshold: float = 1.5) -> List[Document]:
    """
    相似度检索（带分数阈值过滤）
    Chroma 使用 L2 距离（归一化向量）:
      0.0 = 完全相同, 0.5 = 非常相似, 1.0 = 相似, 1.5 = 一般相关
    """
    vs = get_vector_store()
    results_with_scores = vs.similarity_search_with_score(query, k=k)
    # Chroma 使用 L2 距离，分数越小越相似
    filtered = [doc for doc, score in results_with_scores if score <= score_threshold]
    print(f"[检索] 查询: {query[:30]}... | 候选: {len(results_with_scores)} | 通过阈值: {len(filtered)} (阈值={score_threshold})")
    for doc, score in results_with_scores:
        print(f"  -> 分数: {score:.4f} | {'✓ 通过' if score <= score_threshold else '✗ 过滤'} | {doc.page_content[:50]}...")
    return filtered


def get_doc_count() -> int:
    """获取向量库中的文档块总数"""
    vs = get_vector_store()
    collection = vs._collection
    return collection.count()


def get_doc_filenames() -> list:
    """获取向量库中所有不重复的文件名列表"""
    vs = get_vector_store()
    collection = vs._collection
    all_data = collection.get(include=["metadatas"])
    filenames = set()
    for meta in all_data["metadatas"]:
        source = meta.get("source", "")
        if source:
            filenames.add(os.path.basename(source))
    return list(filenames)


def list_documents(page: int = 1, page_size: int = 10) -> dict:
    """
    分页列出向量库中的文档
    返回: {"total": int, "page": int, "page_size": int, "items": [...]}
    """
    vs = get_vector_store()
    collection = vs._collection

    # 获取所有数据
    all_data = collection.get(include=["metadatas", "documents"])
    total = len(all_data["ids"])

    # 按来源文件分组
    file_groups = {}
    for i, meta in enumerate(all_data["metadatas"]):
        source = meta.get("source", "unknown")
        filename = os.path.basename(source)
        if filename not in file_groups:
            file_groups[filename] = {
                "filename": filename,
                "source": source,
                "chunk_count": 0,
                "preview": "",
            }
        file_groups[filename]["chunk_count"] += 1
        if not file_groups[filename]["preview"]:
            doc_text = all_data["documents"][i]
            file_groups[filename]["preview"] = doc_text[:100] + "..." if len(doc_text) > 100 else doc_text

    items = list(file_groups.values())
    total_files = len(items)

    # 分页
    start = (page - 1) * page_size
    end = start + page_size
    page_items = items[start:end]

    return {
        "total_files": total_files,
        "total_chunks": total,
        "page": page,
        "page_size": page_size,
        "items": page_items,
    }


def delete_by_source(source_filename: str) -> int:
    """根据文件名删除向量库中对应的文档块"""
    vs = get_vector_store()
    collection = vs._collection

    # 查找匹配的文档
    all_data = collection.get(include=["metadatas"])
    ids_to_delete = []
    for i, meta in enumerate(all_data["metadatas"]):
        source = meta.get("source", "")
        if os.path.basename(source) == source_filename:
            ids_to_delete.append(all_data["ids"][i])

    if ids_to_delete:
        collection.delete(ids=ids_to_delete)
        print(f"[向量库] 已删除 {len(ids_to_delete)} 个文本块 (文件: {source_filename})")

    return len(ids_to_delete)


def reset_vector_store():
    """重置向量库（清空所有数据）"""
    global _vector_store
    vs = get_vector_store()
    collection = vs._collection
    all_data = collection.get()
    if all_data["ids"]:
        collection.delete(ids=all_data["ids"])
    print("[向量库] 已清空所有数据")
    return True


def rebuild_vector_store():
    """重建向量库索引（清理残留数据，重新持久化）"""
    global _vector_store
    # 重置单例，强制重新加载
    _vector_store = None
    vs = get_vector_store()
    count = vs._collection.count()
    print(f"[向量库] 索引重建完成，当前 {count} 个文本块")
    return count


def get_file_content_hash(file_path: str) -> str:
    """计算文件内容的 MD5 哈希"""
    import hashlib
    h = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def is_content_duplicate(file_path: str) -> bool:
    """检查文件内容是否已存在于向量库中（基于 MD5）"""
    file_hash = get_file_content_hash(file_path)
    vs = get_vector_store()
    collection = vs._collection
    all_data = collection.get(include=["metadatas"])
    for meta in all_data["metadatas"]:
        if meta.get("content_hash") == file_hash:
            return True
    return False
