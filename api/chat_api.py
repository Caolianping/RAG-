"""
对话问答 API
提供 RAG 问答接口（支持流式和非流式）+ 对话历史管理
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional
import json

router = APIRouter(prefix="/api/chat", tags=["对话问答"])


class ChatRequest(BaseModel):
    """对话请求体"""
    question: str
    k: int = Field(default=3, ge=1, le=10, description="检索文档数量，范围 1-10")
    stream: bool = False
    session_id: Optional[str] = Field(default=None, description="会话ID，用于多轮对话")


@router.post("")
async def chat(request: ChatRequest):
    """
    RAG 问答接口
    - stream=false: 返回完整回答
    - stream=true: SSE 流式返回
    - session_id: 可选，传入后支持多轮对话上下文
    """
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="问题不能为空")

    if request.stream:
        return StreamingResponse(
            _stream_response(question, request.k, request.session_id),
            media_type="text/event-stream",
        )
    else:
        try:
            from core.rag_chain import rag_query
            result = rag_query(question, k=request.k, session_id=request.session_id)
            return {"success": True, **result}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"问答失败: {str(e)}")


async def _stream_response(question: str, k: int, session_id: str = None):
    """SSE 流式响应生成器"""
    try:
        from core.rag_chain import rag_query_stream

        for item in rag_query_stream(question, k=k, session_id=session_id):
            event_data = json.dumps(item, ensure_ascii=False)
            yield f"data: {event_data}\n\n"
    except Exception as e:
        error_data = json.dumps({"type": "error", "data": str(e)}, ensure_ascii=False)
        yield f"data: {error_data}\n\n"
    finally:
        yield "data: [DONE]\n\n"


@router.get("/history")
async def get_history(session_id: str):
    """获取指定会话的对话历史"""
    try:
        from core.rag_chain import chat_history
        history = chat_history.get(session_id)
        return {"success": True, "history": history, "count": len(history)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/clear-history")
async def clear_history(session_id: str = None):
    """清空指定会话的对话历史（不传 session_id 则清空全部）"""
    try:
        from core.rag_chain import chat_history
        if session_id:
            chat_history.clear(session_id)
        return {"success": True, "message": "对话历史已清空"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
