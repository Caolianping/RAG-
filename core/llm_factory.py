"""
多模型兼容工厂 - 统一管理本地离线模型与云端接口
支持：多个本地 GGUF 模型动态切换、多个在线 API 接口
"""
import os
import json
from dotenv import load_dotenv, set_key
from pathlib import Path

load_dotenv()


def detect_gpu():
    """检测 PyTorch 是否支持 CUDA"""
    try:
        import torch
        if torch.cuda.is_available():
            print(f"[GPU] 检测到 CUDA: {torch.cuda.get_device_name(0)}")
            return True
    except Exception:
        pass
    print("[GPU] CUDA 不可用，使用 CPU 模式")
    return False


HAS_GPU = detect_gpu()

# 配置文件路径
ENV_FILE = Path(__file__).parent.parent / ".env"


class ModelConfig:
    """模型配置数据类"""
    def __init__(self, model_id, name, model_type, desc="", **kwargs):
        self.id = model_id
        self.name = name
        self.type = model_type  # "local" 或 "online"
        self.desc = desc
        self.extra = kwargs

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "desc": self.desc,
            **self.extra
        }


class LLMFactory:
    """LLM 工厂类：管理多个模型并支持动态切换"""

    # 缓存已加载的本地模型
    _local_models_cache = {}

    @staticmethod
    def get_available_models():
        """获取所有可用模型列表"""
        models = []

        # 扫描本地模型配置
        for i in range(1, 10):
            name = os.getenv(f"LOCAL_MODEL_{i}_NAME")
            if not name:
                break
            file_path = os.getenv(f"LOCAL_MODEL_{i}_FILE", "")
            ctx = os.getenv(f"LOCAL_MODEL_{i}_CTX", "2048")
            desc = os.getenv(f"LOCAL_MODEL_{i}_DESC", "")
            exists = os.path.isfile(file_path) if file_path else False
            models.append(ModelConfig(
                model_id=f"local_{i}",
                name=name,
                model_type="local",
                desc=desc,
                file=file_path,
                ctx=int(ctx),
                available=exists
            ).to_dict())

        # 在线 API 模型（需要配置 API Key 才可用）
        api_key = os.getenv("ONLINE_API_KEY", "")
        base_url = os.getenv("ONLINE_BASE_URL", "https://api.openai.com/v1")
        model_name = os.getenv("ONLINE_MODEL_NAME", "gpt-3.5-turbo")
        if api_key:
            models.append(ModelConfig(
                model_id="online_1",
                name=model_name,
                model_type="online",
                desc=f"在线API: {base_url}",
                base_url=base_url,
                available=True
            ).to_dict())

        return models

    @staticmethod
    def get_current_model_id():
        """获取当前选中的模型ID"""
        llm_type = os.getenv("LLM_TYPE", "local_gguf")
        if llm_type == "online":
            return "online_1"
        current_idx = os.getenv("CURRENT_LOCAL_MODEL", "1")
        return f"local_{current_idx}"

    @staticmethod
    def create_llm(model_id=None):
        """
        创建指定模型的 LLM 实例
        model_id: local_1, local_2, ..., online_1, online_2, ...
        """
        if model_id is None:
            model_id = LLMFactory.get_current_model_id()

        if model_id.startswith("local_"):
            idx = model_id.split("_")[1]
            return LLMFactory._create_local_gguf(idx)
        elif model_id.startswith("online_"):
            idx = model_id.split("_")[1]
            return LLMFactory._create_online(idx)
        else:
            raise ValueError(f"未知的模型ID: {model_id}")

    @staticmethod
    def _create_local_gguf(model_idx="1"):
        """加载本地 GGUF 格式大模型"""
        model_file = os.getenv(f"LOCAL_MODEL_{model_idx}_FILE", "")
        model_name = os.getenv(f"LOCAL_MODEL_{model_idx}_NAME", f"本地模型{model_idx}")
        n_ctx = int(os.getenv(f"LOCAL_MODEL_{model_idx}_CTX", os.getenv("MODEL_N_CTX", "2048")))

        if not model_file or not os.path.isfile(model_file):
            raise FileNotFoundError(
                f"本地模型文件不存在: {model_file}\n"
                f"请在 .env 中设置 LOCAL_MODEL_{model_idx}_FILE"
            )

        # 检查缓存
        cache_key = model_file
        if cache_key in LLMFactory._local_models_cache:
            print(f"[LLM] 使用缓存的本地模型: {model_name}")
            return LLMFactory._local_models_cache[cache_key]

        n_threads = int(os.getenv("MODEL_N_THREADS", "4"))
        temperature = float(os.getenv("MODEL_TEMPERATURE", "0.7"))
        max_tokens = int(os.getenv("MODEL_MAX_TOKENS", "1024"))
        n_gpu_layers = int(os.getenv("N_GPU_LAYERS", "0"))

        try:
            from llama_cpp import Llama
        except ImportError:
            raise ImportError(
                "llama-cpp-python 未安装！请执行以下命令安装:\n"
                "  pip install llama-cpp-python"
            )

        # GPU 加速：如果有 CUDA 且未手动设置，自动启用
        if HAS_GPU and n_gpu_layers == 0:
            n_gpu_layers = -1  # -1 表示将所有层放到 GPU
            print(f"[LLM] 自动启用 GPU 加速 (n_gpu_layers=-1)")

        print(f"[LLM] 加载本地 GGUF 模型: {model_name} ({model_file})")
        print(f"[LLM] 参数: n_ctx={n_ctx}, n_threads={n_threads}, n_gpu_layers={n_gpu_layers}")

        try:
            llm = Llama(
                model_path=model_file,
                n_ctx=n_ctx,
                n_threads=n_threads,
                n_gpu_layers=n_gpu_layers,
                verbose=False,
            )
        except Exception as e:
            if n_gpu_layers != 0:
                print(f"[LLM] GPU 加载失败，回退到 CPU 模式: {e}")
                llm = Llama(
                    model_path=model_file,
                    n_ctx=n_ctx,
                    n_threads=n_threads,
                    n_gpu_layers=0,
                    verbose=False,
                )
            else:
                raise

        wrapper = _LocalGGUFWrapper(llm, name=model_name, temperature=temperature, max_tokens=max_tokens)

        # 缓存模型
        LLMFactory._local_models_cache[cache_key] = wrapper
        return wrapper

    @staticmethod
    def _create_online(idx="1"):
        """创建在线 API 的 LLM"""
        if idx == "1":
            api_key = os.getenv("ONLINE_API_KEY", "")
            base_url = os.getenv("ONLINE_BASE_URL", "https://api.openai.com/v1")
            model_name = os.getenv("ONLINE_MODEL_NAME", "gpt-3.5-turbo")
        else:
            api_key = os.getenv(f"ONLINE_API_KEY_{idx}", "")
            base_url = os.getenv(f"ONLINE_BASE_URL_{idx}", "")
            model_name = os.getenv(f"ONLINE_MODEL_{idx}_NAME", "")

        if not api_key:
            raise ValueError("在线 API Key 未配置，请在设置中填写 API Key")

        temperature = float(os.getenv("ONLINE_TEMPERATURE", os.getenv("MODEL_TEMPERATURE", "0.7")))

        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ImportError("langchain-openai 未安装，请执行: pip install langchain-openai")

        print(f"[LLM] 使用在线 API: {model_name} ({base_url})")
        return ChatOpenAI(
            model=model_name,
            api_key=api_key,
            base_url=base_url,
            temperature=temperature,
        )

    @staticmethod
    def update_online_config(api_key, base_url, model_name, api_key_2=None, base_url_2=None, model_name_2=None):
        """更新在线 API 配置并保存到 .env"""
        set_key(str(ENV_FILE), "ONLINE_API_KEY", api_key)
        set_key(str(ENV_FILE), "ONLINE_BASE_URL", base_url)
        set_key(str(ENV_FILE), "ONLINE_MODEL_NAME", model_name)

        if api_key_2:
            set_key(str(ENV_FILE), "ONLINE_API_KEY_2", api_key_2)
        if base_url_2:
            set_key(str(ENV_FILE), "ONLINE_BASE_URL_2", base_url_2)
        if model_name_2:
            set_key(str(ENV_FILE), "ONLINE_MODEL_2_NAME", model_name_2)

        # 重新加载环境变量
        load_dotenv(override=True)

    @staticmethod
    def switch_model(model_id):
        """切换当前使用的模型"""
        if model_id.startswith("local_"):
            idx = model_id.split("_")[1]
            set_key(str(ENV_FILE), "LLM_TYPE", "local_gguf")
            set_key(str(ENV_FILE), "CURRENT_LOCAL_MODEL", idx)
        elif model_id.startswith("online_"):
            set_key(str(ENV_FILE), "LLM_TYPE", "online")

        load_dotenv(override=True)
        return reload_llm()


class _LocalGGUFWrapper:
    """
    将 llama-cpp-python 的 Llama 对象包装为 LangChain 兼容的 LLM 接口
    """

    def __init__(self, llm, name="Local GGUF", temperature=0.7, max_tokens=1024):
        self.llm = llm
        self.name = name
        self.temperature = temperature
        self.max_tokens = max_tokens

    def invoke(self, prompt, **kwargs):
        """统一调用接口，兼容 LangChain"""
        if isinstance(prompt, dict):
            text = self._extract_text(prompt)
        elif hasattr(prompt, 'content'):
            text = prompt.content
        else:
            text = str(prompt)

        response = self.llm.create_chat_completion(
            messages=[{"role": "user", "content": text}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        content = response["choices"][0]["message"]["content"]
        return _LLMResponse(content)

    def stream(self, prompt, **kwargs):
        """流式输出接口"""
        if isinstance(prompt, dict):
            text = self._extract_text(prompt)
        elif hasattr(prompt, 'content'):
            text = prompt.content
        else:
            text = str(prompt)

        response = self.llm.create_chat_completion(
            messages=[{"role": "user", "content": text}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            stream=True,
        )
        for chunk in response:
            delta = chunk["choices"][0].get("delta", {})
            content = delta.get("content", "")
            if content:
                yield _LLMResponse(content)

    def _extract_text(self, prompt):
        """从 LangChain 消息格式中提取文本"""
        if isinstance(prompt, dict):
            if "question" in prompt:
                return prompt["question"]
            if "input" in prompt:
                return prompt["input"]
            return str(prompt)
        return str(prompt)


class _LLMResponse:
    """统一的 LLM 响应对象"""

    def __init__(self, content):
        self.content = content
        self.text = content

    def __str__(self):
        return self.content


# 全局单例
_llm_instance = None
_current_model_id = None


def get_llm(model_id=None):
    """获取全局 LLM 单例（首次调用时创建）"""
    global _llm_instance, _current_model_id

    if model_id and model_id != _current_model_id:
        # 需要切换模型
        _llm_instance = LLMFactory.create_llm(model_id)
        _current_model_id = model_id
    elif _llm_instance is None:
        _llm_instance = LLMFactory.create_llm()
        _current_model_id = LLMFactory.get_current_model_id()

    return _llm_instance


def reload_llm():
    """重新加载 LLM（切换模型后调用）"""
    global _llm_instance, _current_model_id
    _llm_instance = None
    _current_model_id = None
    return get_llm()
