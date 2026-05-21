"""
全局配置管理，使用 pydantic-settings 从环境变量或 .env 文件加载。
通过 API 动态更新 LLM 配置时，也写入此对象的运行时状态。
"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    # ── 服务器配置 ──────────────────────────────────────────────
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = True
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ]

    # ── LLM 默认配置（通过前端配置页面动态写入，不依赖 .env） ───────
    LLM_PROVIDER: str = Field(default="openai", description="openai | anthropic")
    LLM_MODEL: str = Field(default="gpt-4o", description="模型名称")
    OPENAI_API_KEY: Optional[str] = Field(default=None)
    OPENAI_BASE_URL: Optional[str] = Field(default=None, description="自定义 OpenAI 兼容端点")
    ANTHROPIC_API_KEY: Optional[str] = Field(default=None)

    # ── 置信度阈值 ────────────────────────────────────────────
    CONFIDENCE_THRESHOLD: float = 0.95  # 超过此值可自动结束澄清

    class Config:
        # 不读取 .env 文件，API Key 完全由前端页面通过 /api/intent/config/llm 接口写入
        extra = "ignore"


settings = Settings()
