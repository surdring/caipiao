"""AI 模型配置 API 路由"""

import os
from fastapi import APIRouter

router = APIRouter(prefix="/api/ai", tags=["AI 配置"])


# 内置常用提供商预设（当用户未配置 PROVIDER_* 环境变量时显示）
BUILTIN_PROVIDER_PRESETS: list[dict] = [
    {
        "id": "openai",
        "name": "OpenAI",
        "baseUrl": "https://api.openai.com/v1",
        "needsApiKey": True,
        "defaultApiKey": None,
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "baseUrl": "https://api.deepseek.com/v1",
        "needsApiKey": True,
        "defaultApiKey": None,
    },
    {
        "id": "ollama",
        "name": "Ollama 本地",
        "baseUrl": "http://localhost:11434/v1",
        "needsApiKey": False,
        "defaultApiKey": None,
    },
]


@router.get("/models")
def get_ai_models():
    """获取 AI 模型配置信息（提供商列表、默认模型等）"""
    default_model = os.getenv("AI_DEFAULT_MODEL", "gpt-4o-mini")
    default_base_url = os.getenv("AI_BASE_URL", "https://api.openai.com/v1")
    has_api_key = bool(os.getenv("OPENAI_API_KEY"))

    ai_models_str = os.getenv("AI_MODELS", "")
    models = ai_models_str.split(",") if ai_models_str else [default_model]
    models = [m.strip() for m in models if m.strip()]

    # 从环境变量加载提供商预设（与 server.ts loadProviderPresets 逻辑一致）
    provider_presets = _load_provider_presets()

    return {
        "default": default_model,
        "models": models,
        "baseUrl": default_base_url,
        "hasApiKey": has_api_key,
        "providerPresets": provider_presets,
    }


def _load_provider_presets() -> list[dict]:
    """从环境变量加载提供商预设列表

    环境变量格式：
      PROVIDER_OPENAI_NAME=OpenAI
      PROVIDER_OPENAI_BASE_URL=https://api.openai.com/v1
      PROVIDER_OPENAI_API_KEY=sk-xxx
      PROVIDER_OLLAMA_NAME=Ollama 本地
      PROVIDER_OLLAMA_BASE_URL=http://localhost:11434/v1

    如果未配置任何 PROVIDER_* 环境变量，返回内置默认提供商列表。
    """
    presets: list[dict] = []
    prefix = "PROVIDER_"
    provider_ids: set[str] = set()

    for key, value in os.environ.items():
        if key.startswith(prefix) and key.endswith("_NAME") and value:
            provider_id = key[len(prefix):-5].lower()
            if provider_id and provider_id != "custom":
                provider_ids.add(provider_id)

    custom_id = "custom" if os.getenv("PROVIDER_CUSTOM_NAME") else None

    all_ids = sorted(provider_ids) + ([custom_id] if custom_id else [])

    for pid in all_ids:
        upper_id = pid.upper()
        name = os.getenv(f"PROVIDER_{upper_id}_NAME") or pid
        base_url = os.getenv(f"PROVIDER_{upper_id}_BASE_URL", "")
        api_key = os.getenv(f"PROVIDER_{upper_id}_API_KEY", "")

        if not name:
            continue

        presets.append({
            "id": pid,
            "name": name,
            "baseUrl": base_url,
            "needsApiKey": bool(base_url) and "localhost" not in base_url and "127.0.0.1" not in base_url,
            "defaultApiKey": api_key or None,
        })

    presets.sort(key=lambda p: (p["id"] == "custom", p["name"]))

    # 如果没有配置任何自定义提供商，返回内置默认列表
    if not presets:
        return BUILTIN_PROVIDER_PRESETS

    return presets
