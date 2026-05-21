"""
LLM 工厂 —— 根据配置动态返回 LangChain BaseChatModel 实例。
支持 OpenAI 和 Anthropic (Claude) 双后端，前端可实时切换。
"""
from typing import Optional
from langchain_core.language_models import BaseChatModel


def create_llm(
    provider: str = "openai",
    model: str = "gpt-4o",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    temperature: float = 0.7,
) -> BaseChatModel:
    """
    工厂函数：根据 provider 返回对应的 LangChain Chat 模型实例。
    
    Args:
        provider: "openai" 或 "anthropic"
        model: 具体模型名称，如 "gpt-4o"、"claude-3-5-sonnet-20241022"
        api_key: API 密钥（优先使用传入值，否则从环境变量读取）
        base_url: OpenAI 兼容端点的自定义 URL
        temperature: 采样温度
    """
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        kwargs = dict(
            model=model,
            temperature=temperature,
        )
        if api_key:
            kwargs["api_key"] = api_key
        if base_url:
            kwargs["base_url"] = base_url
        return ChatOpenAI(**kwargs)

    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        kwargs = dict(
            model=model,
            temperature=temperature,
        )
        if api_key:
            kwargs["api_key"] = api_key
        if base_url:
            kwargs["anthropic_api_url"] = base_url
        return ChatAnthropic(**kwargs)

    else:
        raise ValueError(f"不支持的 LLM provider: {provider}，请使用 'openai' 或 'anthropic'")
