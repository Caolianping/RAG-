"""
FastAPI 服务入口
本地离线中文 RAG 知识库问答系统
"""
import os
import sys
from contextlib import asynccontextmanager
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse


@asynccontextmanager
async def lifespan(app):
    """服务启动和关闭时的生命周期管理"""
    print("=" * 50)
    print("  本地离线中文 RAG 知识库系统 v2.0")
    print("  支持多模型切换 + 在线API接入")
    print("=" * 50)

    # 检查关键目录
    for d in ["models/embedding", "models/llm", "chroma_db", "tmp_upload"]:
        os.makedirs(d, exist_ok=True)

    # 预加载 Embedding 模型（不加载 LLM，避免启动慢）
    try:
        from core.vector_store import get_embedding_model
        get_embedding_model()
        print("[启动] Embedding 模型加载成功")
    except Exception as e:
        print(f"[启动] Embedding 模型加载失败: {e}")
        print("[启动] 请确保已下载 BGE-small-zh-v1.5 模型")

    # 显示可用模型信息
    try:
        from core.llm_factory import LLMFactory
        models = LLMFactory.get_available_models()
        local_count = sum(1 for m in models if m["type"] == "local")
        online_count = sum(1 for m in models if m["type"] == "online")
        print(f"[启动] 可用模型: {local_count} 个本地 + {online_count} 个在线")
    except Exception as e:
        print(f"[启动] 模型配置加载: {e}")

    print(f"[启动] 服务地址: http://{os.getenv('HOST', '127.0.0.1')}:{os.getenv('PORT', '8000')}")
    print("=" * 50)

    yield  # 服务运行期间

    print("[关闭] 服务已停止")


# 创建 FastAPI 应用
app = FastAPI(
    title="本地离线 RAG 知识库",
    description="全离线中文 RAG 问答系统 - FastAPI + LangChain + Chroma",
    version="1.0.0",
    lifespan=lifespan,
)

# 挂载静态文件
app.mount("/static", StaticFiles(directory="static"), name="static")

# 注册 API 路由
from api.doc_api import router as doc_router
from api.chat_api import router as chat_router
from api.model_api import router as model_router

app.include_router(doc_router)
app.include_router(chat_router)
app.include_router(model_router)


@app.get("/")
async def index():
    """返回前端页面"""
    return FileResponse("static/index.html")


@app.get("/api/health")
async def health():
    """健康检查接口"""
    return {
        "status": "ok",
        "message": "本地离线 RAG 知识库服务运行中",
    }


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))

    print(f"\n启动服务: http://{host}:{port}")
    print("按 Ctrl+C 停止服务\n")

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=False,
        log_level="info",
    )
