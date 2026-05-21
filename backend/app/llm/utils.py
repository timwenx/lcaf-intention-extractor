"""
LLM 响应工具函数 —— 统一处理 AIMessage.content 可能是 str 或 list 的情况。
LangChain 新版本中部分模型返回 content blocks 列表而非纯字符串。
"""
from typing import Any


def extract_text(content: Any) -> str:
    """
    从 AIMessage.content 中提取纯文本字符串。
    - 若已是 str，直接返回
    - 若是 list（content blocks），提取所有 type=text 的 text 字段拼接
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(content)
