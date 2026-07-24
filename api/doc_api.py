"""
文档管理 API
提供文档上传、列表查询、删除、统计、预览接口
"""
import os
from fastapi import APIRouter, UploadFile, File, HTTPException
from dotenv import load_dotenv

load_dotenv()

router = APIRouter(prefix="/api/docs", tags=["文档管理"])

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./tmp_upload")
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB


@router.post("/upload")
async def upload_document(file: UploadFile = File(...), overwrite: bool = False):
    """
    上传文档 -> 加载 -> 切分 -> 向量化入库
    overwrite=true 时覆盖同名文档
    """
    # 校验文件类型
    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式: {ext}，支持: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    # 读取文件内容
    content = await file.read()

    # 校验文件大小
    if len(content) > MAX_FILE_SIZE:
        size_mb = len(content) / (1024 * 1024)
        raise HTTPException(
            status_code=400,
            detail=f"文件过大: {size_mb:.1f}MB，最大支持 50MB"
        )

    # 保存文件到临时目录
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, filename)

    try:
        with open(file_path, "wb") as f:
            f.write(content)

        # 计算文件内容哈希
        from core.vector_store import get_file_content_hash
        content_hash = get_file_content_hash(file_path)

        # 检查是否已存在同名文档
        from core.vector_store import get_doc_filenames
        existing_files = get_doc_filenames()
        if filename in existing_files and not overwrite:
            return {
                "success": False,
                "duplicate": True,
                "message": f"文档 '{filename}' 已存在，是否覆盖？",
                "filename": filename,
            }

        # 检查内容是否完全相同（即使文件名不同）
        from core.vector_store import is_content_duplicate
        if not overwrite and is_content_duplicate(file_path):
            return {
                "success": False,
                "duplicate": True,
                "message": f"该文件内容已存在于知识库中（不同文件名），是否仍要上传？",
                "filename": filename,
            }

        # 如果覆盖模式，先删除旧文档
        if overwrite and filename in existing_files:
            from core.vector_store import delete_by_source
            delete_by_source(filename)

        # 加载并切分文档
        from core.document_loader import load_and_split
        chunks = load_and_split(file_path)

        if not chunks:
            raise HTTPException(status_code=400, detail="文档内容为空，无法处理")

        # 向量化入库（带内容哈希）
        from core.vector_store import add_documents
        count = add_documents(chunks, content_hash=content_hash)

        return {
            "success": True,
            "message": f"文档 '{filename}' 上传成功",
            "filename": filename,
            "chunks": count,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文档处理失败: {str(e)}")
    finally:
        # 清理临时文件
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass


@router.get("/list")
async def list_documents(page: int = 1, page_size: int = 10):
    """分页列出已入库的文档"""
    try:
        from core.vector_store import list_documents as _list_docs
        result = _list_docs(page=page, page_size=page_size)
        return {"success": True, **result}
    except Exception as e:
        return {"success": False, "message": str(e), "items": [], "total_files": 0}


@router.get("/stats")
async def get_stats():
    """获取向量库统计信息"""
    try:
        from core.vector_store import get_doc_count, get_doc_filenames
        total_chunks = get_doc_count()
        filenames = get_doc_filenames()
        return {
            "success": True,
            "total_files": len(filenames),
            "total_chunks": total_chunks,
        }
    except Exception as e:
        return {"success": False, "message": str(e), "total_files": 0, "total_chunks": 0}


@router.get("/preview/{filename}")
async def preview_document(filename: str):
    """预览文档内容（返回向量库中的文本块）"""
    try:
        from core.vector_store import get_vector_store
        vs = get_vector_store()
        collection = vs._collection
        all_data = collection.get(include=["metadatas", "documents"])

        doc_chunks = []
        for i, meta in enumerate(all_data["metadatas"]):
            source = meta.get("source", "")
            if os.path.basename(source) == filename:
                doc_chunks.append({
                    "index": len(doc_chunks) + 1,
                    "content": all_data["documents"][i],
                    "page": meta.get("page", ""),
                })

        if not doc_chunks:
            return {"success": False, "message": f"未找到文档: {filename}"}

        return {
            "success": True,
            "filename": filename,
            "total_chunks": len(doc_chunks),
            "chunks": doc_chunks,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"预览失败: {str(e)}")


@router.delete("/{filename}")
async def delete_document(filename: str):
    """根据文件名删除向量库中对应的文档"""
    try:
        from core.vector_store import delete_by_source, rebuild_vector_store
        count = delete_by_source(filename)
        if count == 0:
            return {"success": False, "message": f"未找到文档: {filename}"}

        # 删除后重建索引
        remaining = rebuild_vector_store()

        return {
            "success": True,
            "message": f"已删除文档 '{filename}' 的 {count} 个文本块，索引已重建",
            "deleted_chunks": count,
            "remaining_chunks": remaining,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")


@router.post("/reset")
async def reset_vector_store():
    """重置向量库（清空所有数据）"""
    try:
        from core.vector_store import reset_vector_store
        reset_vector_store()
        return {"success": True, "message": "向量库已重置"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"重置失败: {str(e)}")
