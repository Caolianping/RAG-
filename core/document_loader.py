"""
文档加载与文本分割模块
支持格式：.txt / .md / .pdf / .docx
"""
import os
from typing import List
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


# 文本分割参数
CHUNK_SIZE = 300       # 每个文本块的最大字符数（更小更精准）
CHUNK_OVERLAP = 80     # 相邻块的重叠字符数（更多重叠避免语义断裂）


def load_document(file_path: str) -> List[Document]:
    """
    加载单个文档，返回 Document 列表
    自动根据文件扩展名选择加载器
    """
    ext = os.path.splitext(file_path)[1].lower()

    if ext in (".txt", ".md"):
        return _load_text(file_path, ext)
    elif ext == ".pdf":
        return _load_pdf(file_path)
    elif ext == ".docx":
        return _load_docx(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {ext}，支持: .txt / .md / .pdf / .docx")


def split_documents(docs: List[Document]) -> List[Document]:
    """将文档列表切分为小块"""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""],
    )
    return splitter.split_documents(docs)


def load_and_split(file_path: str) -> List[Document]:
    """加载文档并切分（一步到位）"""
    docs = load_document(file_path)
    chunks = split_documents(docs)
    print(f"[文档] {os.path.basename(file_path)}: {len(docs)} 页 -> {len(chunks)} 个文本块")
    return chunks


def _load_text(file_path: str, ext: str) -> List[Document]:
    """加载 .txt / .md 文件"""
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
    metadata = {"source": file_path, "file_type": ext.lstrip(".")}
    return [Document(page_content=content, metadata=metadata)]


def _load_pdf(file_path: str) -> List[Document]:
    """
    加载 PDF 文件
    优先使用 pdfplumber（中文和表格支持好），不可用时回退到 pypdf
    """
    # 优先尝试 pdfplumber
    try:
        import pdfplumber
        return _load_pdf_with_pdfplumber(file_path)
    except ImportError:
        pass

    # 回退到 pypdf
    try:
        from pypdf import PdfReader
        return _load_pdf_with_pypdf(file_path)
    except ImportError:
        raise ImportError(
            "PDF 解析库未安装，请执行以下命令安装：\n"
            "  pip install pdfplumber  (推荐，中文支持好)\n"
            "  或 pip install pypdf    (基础功能)"
        )


def _load_pdf_with_pdfplumber(file_path: str) -> List[Document]:
    """使用 pdfplumber 加载 PDF（中文支持好，可提取表格）"""
    import pdfplumber

    docs = []
    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            # 提取文本
            text = page.extract_text()
            # 如果有表格，也提取表格内容
            tables = page.extract_tables()
            table_text = ""
            if tables:
                for table in tables:
                    for row in table:
                        row_text = " | ".join(str(cell or "") for cell in row)
                        table_text += row_text + "\n"

            combined = (text or "").strip()
            if table_text.strip():
                combined += "\n\n[表格内容]\n" + table_text.strip()

            if combined:
                metadata = {"source": file_path, "page": i + 1, "file_type": "pdf"}
                docs.append(Document(page_content=combined, metadata=metadata))

    return docs


def _load_pdf_with_pypdf(file_path: str) -> List[Document]:
    """使用 pypdf 加载 PDF（基础功能）"""
    from pypdf import PdfReader

    reader = PdfReader(file_path)
    docs = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if text and text.strip():
            metadata = {"source": file_path, "page": i + 1, "file_type": "pdf"}
            docs.append(Document(page_content=text, metadata=metadata))
    return docs


def _load_docx(file_path: str) -> List[Document]:
    """加载 Word 文档"""
    try:
        from docx import Document as DocxDocument
    except ImportError:
        raise ImportError("python-docx 未安装，请执行: pip install python-docx")

    doc = DocxDocument(file_path)
    content = "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
    metadata = {"source": file_path, "file_type": "docx"}
    return [Document(page_content=content, metadata=metadata)]
