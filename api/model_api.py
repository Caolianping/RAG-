"""
模型管理 API
提供模型列表、切换、在线API配置等接口
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/models", tags=["模型管理"])


class SwitchModelRequest(BaseModel):
    """切换模型请求"""
    model_id: str  # local_1, local_2, online_1, online_2


class OnlineConfigRequest(BaseModel):
    """在线API配置请求"""
    api_key: str
    base_url: str = "https://api.openai.com/v1"
    model_name: str = "gpt-3.5-turbo"
    # 备用配置（可选）
    api_key_2: Optional[str] = None
    base_url_2: Optional[str] = None
    model_name_2: Optional[str] = None


@router.get("/list")
async def list_models():
    """获取所有可用模型列表"""
    try:
        from core.llm_factory import LLMFactory
        models = LLMFactory.get_available_models()
        current_id = LLMFactory.get_current_model_id()
        return {
            "success": True,
            "models": models,
            "current_model_id": current_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取模型列表失败: {str(e)}")


@router.post("/switch")
async def switch_model(request: SwitchModelRequest):
    """切换当前使用的模型"""
    try:
        from core.llm_factory import LLMFactory

        # 验证模型是否存在
        models = LLMFactory.get_available_models()
        model_ids = [m["id"] for m in models]

        if request.model_id not in model_ids:
            raise HTTPException(status_code=400, detail=f"模型 {request.model_id} 不存在")

        # 检查本地模型文件是否可用
        target_model = next(m for m in models if m["id"] == request.model_id)
        if target_model["type"] == "local" and not target_model.get("available", False):
            raise HTTPException(status_code=400, detail=f"模型文件不存在: {target_model.get('file', '')}")

        # 切换模型
        llm = LLMFactory.switch_model(request.model_id)
        return {
            "success": True,
            "message": f"已切换到模型: {target_model['name']}",
            "current_model_id": request.model_id
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"切换模型失败: {str(e)}")


@router.post("/online-config")
async def update_online_config(request: OnlineConfigRequest):
    """更新在线 API 配置"""
    try:
        from core.llm_factory import LLMFactory

        # 保存配置
        LLMFactory.update_online_config(
            api_key=request.api_key,
            base_url=request.base_url,
            model_name=request.model_name,
            api_key_2=request.api_key_2,
            base_url_2=request.base_url_2,
            model_name_2=request.model_name_2
        )

        return {
            "success": True,
            "message": "在线API配置已保存",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存配置失败: {str(e)}")


@router.get("/status")
async def model_status():
    """获取当前模型状态"""
    try:
        from core.llm_factory import LLMFactory, get_llm
        current_id = LLMFactory.get_current_model_id()
        models = LLMFactory.get_available_models()
        current_model = next((m for m in models if m["id"] == current_id), None)

        return {
            "success": True,
            "current_model_id": current_id,
            "current_model": current_model,
            "total_models": len(models)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取状态失败: {str(e)}")
