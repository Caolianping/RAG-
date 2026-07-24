"""
RAG 问答链路
用户提问 -> 向量检索 -> 构建 Prompt -> 大模型生成带引用答案
支持多轮对话历史
"""
from typing import List, Generator, Dict
from langchain_core.documents import Document
from core.vector_store import search
from core.llm_factory import get_llm


# RAG 系统提示词模板（基于文档回答）
RAG_PROMPT_TEMPLATE = """你是一个知识库文档检索助手。你的唯一任务是从提供的文档中查找并呈现信息。

【核心规则 - 违反即失败】
1. 你没有任何自己的知识，你只能使用下方提供的参考文档内容
2. 严禁使用你的训练知识、常识、推测来补充或扩展文档内容
3. 如果文档中没有直接回答用户问题的内容，你必须只回复：根据现有知识库，未找到与该问题相关的信息。
4. 不要尝试猜测、推理或联想文档中没有明确写明的信息
5. 回答时必须标注来源，格式：[文档X]

{history_section}参考文档内容：
{context}

用户问题：{question}

回答："""

# 带历史的 Prompt 模板
HISTORY_HEADER = "【对话历史】\n以下是之前的对话记录，请参考上下文理解用户的追问：\n"


# ==================== 对话历史管理 ====================
class ChatHistory:
    """内存中的对话历史管理器（按 session 隔离）"""

    def __init__(self, max_turns: int = 10):
        self.max_turns = max_turns
        self._sessions: Dict[str, List[dict]] = {}

    def add(self, session_id: str, question: str, answer: str):
        """添加一轮对话"""
        if session_id not in self._sessions:
            self._sessions[session_id] = []
        self._sessions[session_id].append({
            "question": question,
            "answer": answer,
        })
        # 超出最大轮数时移除最早的
        if len(self._sessions[session_id]) > self.max_turns:
            self._sessions[session_id] = self._sessions[session_id][-self.max_turns:]

    def get(self, session_id: str) -> List[dict]:
        """获取指定 session 的对话历史"""
        return self._sessions.get(session_id, [])

    def clear(self, session_id: str):
        """清空指定 session 的对话历史"""
        self._sessions.pop(session_id, None)

    def format_history(self, session_id: str) -> str:
        """格式化对话历史为 Prompt 文本"""
        history = self.get(session_id)
        if not history:
            return ""
        lines = [HISTORY_HEADER]
        for i, turn in enumerate(history, 1):
            lines.append(f"用户{i}: {turn['question']}")
            lines.append(f"助手{i}: {turn['answer']}")
            lines.append("")
        return "\n".join(lines)


# 全局对话历史实例
chat_history = ChatHistory(max_turns=10)


def build_context(docs: List[Document]) -> str:
    """将检索到的文档块拼接为上下文字符串"""
    context_parts = []
    for i, doc in enumerate(docs, 1):
        source = doc.metadata.get("source", "未知来源")
        page = doc.metadata.get("page", "")
        page_info = f" (第{page}页)" if page else ""
        context_parts.append(f"[文档{i}] 来源: {source}{page_info}\n{doc.page_content}")
    return "\n\n---\n\n".join(context_parts)


def _build_prompt(question: str, context: str, session_id: str = None) -> str:
    """构建 RAG Prompt（含对话历史）"""
    history_section = ""
    if session_id:
        history_section = chat_history.format_history(session_id)
    return RAG_PROMPT_TEMPLATE.format(
        history_section=history_section,
        context=context,
        question=question,
    )


def _extract_sources(docs: List[Document]) -> list:
    """从文档列表提取来源信息"""
    sources = []
    for doc in docs:
        source_info = {
            "filename": doc.metadata.get("source", "未知").split("/")[-1].split("\\")[-1],
            "page": doc.metadata.get("page", ""),
            "preview": doc.page_content[:150] + "..." if len(doc.page_content) > 150 else doc.page_content,
        }
        if source_info not in sources:
            sources.append(source_info)
    return sources


def rag_query(question: str, k: int = 3, session_id: str = None) -> dict:
    """
    RAG 问答（非流式）
    返回: {"answer": str, "sources": list}
    """
    # 1. 向量检索（带相似度阈值过滤）
    docs = search(question, k=k)
    if not docs:
        return {
            "answer": "根据现有知识库，未找到与该问题相关的信息。",
            "sources": [],
        }

    # 2. 构建上下文和 Prompt
    context = build_context(docs)
    prompt = _build_prompt(question, context, session_id)

    # 3. 调用 LLM
    llm = get_llm()
    response = llm.invoke(prompt)
    answer = response.content if hasattr(response, 'content') else str(response)

    # 4. 保存对话历史
    if session_id:
        chat_history.add(session_id, question, answer)

    # 5. 提取来源信息
    sources = _extract_sources(docs)

    return {"answer": answer, "sources": sources}


def rag_query_stream(question: str, k: int = 3, session_id: str = None) -> Generator[dict, None, None]:
    """
    RAG 问答（流式输出）
    yield: {"type": "source", "data": {...}} 或 {"type": "token", "data": str}
    """
    # 1. 向量检索（带相似度阈值过滤）
    docs = search(question, k=k)
    if not docs:
        yield {"type": "token", "data": "根据现有知识库，未找到与该问题相关的信息。"}
        return

    # 2. 返回检索来源
    sources = _extract_sources(docs)
    yield {"type": "source", "data": sources}

    # 3. 构建上下文和 Prompt
    context = build_context(docs)
    prompt = _build_prompt(question, context, session_id)

    # 4. 流式调用 LLM，收集完整回答
    llm = get_llm()
    full_answer = ""
    if hasattr(llm, 'stream'):
        for chunk in llm.stream(prompt):
            content = chunk.content if hasattr(chunk, 'content') else str(chunk)
            if content:
                full_answer += content
                yield {"type": "token", "data": content}
    else:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, 'content') else str(response)
        full_answer = content
        yield {"type": "token", "data": content}

    # 5. 保存对话历史
    if session_id and full_answer:
        chat_history.add(session_id, question, full_answer)
