# 本地离线中文 RAG 知识库系统

全离线、无网络依赖的 RAG 问答系统。使用本地 Embedding（BGE-small-zh）+ 本地开源大模型（ChatGLM3/Qwen/Llama3），无需任何 API Key。

## 功能特性

- **全离线运行**：断网也能用，数据不出本机
- **多格式文档支持**：.txt / .md / .pdf / .docx
- **智能问答**：基于上传文档的 RAG 问答，带引用来源
- **流式输出**：打字机效果实时显示回答
- **多轮对话**：支持追问，自动维护上下文
- **文档管理**：拖拽上传、搜索过滤、预览、删除
- **多模型切换**：ChatGLM3-6B / Llama-3.1-8B
- **暗色/亮色主题**：一键切换
- **移动端适配**：手机也能用

## 技术栈

- **后端**：FastAPI + LangChain + Chroma
- **Embedding**：BGE-small-zh-v1.5（本地）
- **LLM**：ChatGLM3-6B / Llama-3.1-8B（GGUF 格式，本地）
- **前端**：原生 HTML + CSS + JavaScript

## 项目结构

```
lixianchat/
├── main.py                     # FastAPI 服务入口
├── requirements.txt            # Python 依赖
├── .env                        # 配置文件（模型路径等）
├── core/
│   ├── llm_factory.py          # LLM 工厂（本地 GGUF / OpenAI）
│   ├── document_loader.py      # 文档加载与文本分割
│   ├── vector_store.py         # Chroma 向量库封装
│   └── rag_chain.py            # RAG 问答链路
├── api/
│   ├── doc_api.py              # 文档管理 API
│   ├── chat_api.py             # 对话问答 API
│   └── model_api.py            # 模型切换 API
├── static/
│   ├── index.html              # 前端页面
│   ├── css/dark-theme.css      # 样式
│   └── js/main.js              # 交互逻辑
├── models/                     # 模型目录（需手动下载模型）
├── chroma_db/                  # Chroma 持久化数据
└── tmp_upload/                 # 临时上传目录
```

## 安装步骤

### 1. 安装 Python 3.11

推荐 Python 3.11（兼容性最好），安装时勾选 **Add to PATH**。

### 2. 创建虚拟环境

```bash
cd lixianchat
python -m venv myvenv
myvenv\Scripts\activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --timeout 240
```

### 4. 安装 llama-cpp-python（本地模型必需）

由于直接 pip 安装可能缺少 C++ 编译环境，推荐使用 whl 文件安装：

```bash
# 根据你的 Python 版本选择对应的 whl 文件
pip install llama_cpp_python-0.2.90-cp311-cp311-win_amd64.whl
```

> 如果没有 whl 文件，可从 https://github.com/abetlen/llama-cpp-python/releases 下载对应版本。

### 5. 下载模型（必需，约 8.5GB）

本项目需要 **3 个模型文件**，请自行下载后放入任意目录。

#### Embedding 模型（必需，约 90MB）

| 模型 | 下载地址 | 说明 |
|------|----------|------|
| BGE-small-zh-v1.5 | [HuggingFace](https://huggingface.co/BAAI/bge-small-zh-v1.5) | 下载全部文件，保持文件夹结构 |

#### LLM 大模型（任选一个，约 4GB）

| 模型 | 下载地址 | 特点 |
|------|----------|------|
| ChatGLM3-6B Q4_K_M | [HuggingFace](https://huggingface.co/TheBloke/ChatGLM3-6B-GGUF) | 中文能力强 |
| Llama-3.1-8B Q4_K_M | [HuggingFace](https://huggingface.co/bartowski/Llama-3.1-8B-Instruct-GGUF) | 英文/代码强 |

> 下载 `.gguf` 格式的量化文件，推荐 `Q4_K_M` 版本（大小和效果平衡）。

### 6. 配置 .env（必需）

编辑 `.env` 文件，将模型路径改为你电脑上的实际路径：

```env
# Embedding 模型路径（文件夹路径）
EMBEDDING_MODEL_PATH=D:/你的路径/bge-small-zh-v1.5

# LLM 模型路径（文件路径）
LOCAL_MODEL_1_FILE=D:/你的路径/chatglm3-6b-Q4_K_M.gguf
LOCAL_MODEL_2_FILE=D:/你的路径/Llama-3.1-8B-Instruct-Q4_K_M.gguf
```

> 路径使用正斜杠 `/` 或双反斜杠 `\\`，不要用单反斜杠 `\`。

## 运行

```bash
cd lixianchat
myvenv\Scripts\activate
python main.py
```

浏览器访问 http://127.0.0.1:8000

## 使用流程

1. 打开页面后，点击左侧「文档管理」
2. 上传文档（支持 .txt / .md / .pdf / .docx）
3. 切换到「对话查询」
4. 输入问题，系统会检索知识库并生成回答

## 常见问题

**Q: 启动报错 "Embedding 模型目录不存在"**
A: 请检查 `.env` 中 `EMBEDDING_MODEL_PATH` 路径是否正确，目录下需包含模型文件。

**Q: 模型列表显示"需下载"**
A: 请检查 `.env` 中 `LOCAL_MODEL_x_FILE` 路径是否正确，文件是否存在。

**Q: 回答都是"未找到相关信息"**
A: 请先在文档管理中上传知识文档，然后提问与文档内容相关的问题。

**Q: 没有 GPU 能用吗？**
A: 可以，纯 CPU 运行，只是速度稍慢。有 NVIDIA GPU 会自动加速。

**Q: 上传 PDF 提取文字不全**
A: 建议安装 `pdfplumber`（`pip install pdfplumber`），对中文 PDF 支持更好。
