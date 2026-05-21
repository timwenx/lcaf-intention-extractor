"""
节点：detect_intent_or_modification
职责：分析用户输入，判断是新信息输入还是意图修改，
      同时检测用户是否发出了"确认"信号。
对应方案第 4.4 章"任意时刻打断/修改支持"。
"""
import json
import re
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import IntentionExtractorState
from app.llm.factory import create_llm
from app.llm.utils import extract_text
from app.schemas.intent import IntentState, ClarifyPhase


DETECT_SYSTEM_PROMPT = """你是一个意图分析助手。
分析用户消息，判断以下三种情况之一：
1. "confirm" —— 用户明确表示确认当前理解摘要无误（含"确认"、"是的"、"对"、"没问题"、"confirmed"、"yes"、"correct"等）
2. "modify"  —— 用户在修改或补充之前已确认的意图内容（含"其实"、"改一下"、"补充"、"不对"等）
3. "new_info" —— 用户在提供新的信息/回答当前问题

返回 JSON：{"type": "confirm"|"modify"|"new_info", "reason": "<简要说明>"}
只返回 JSON，不要其他内容。"""


async def detect_intent_node(state: IntentionExtractorState) -> dict:
    """
    节点：检测用户输入类型（确认/修改/新信息）。
    无论当前处于哪个阶段，都先过此节点。
    """
    user_input = state.get("raw_user_input", "").strip()
    selected_card_id = state.get("selected_card_id")

    # 用户点击了卡片 → 直接视为 new_info，跳过 LLM 检测
    if selected_card_id:
        return {
            "is_modification": False,
            "current_state": _resolve_state_after_input(state),
        }

    # 用户发送了文字 → 调用 LLM 判断意图类型
    llm_cfg = state.get("llm_config")
    llm = _get_llm(llm_cfg)

    messages = [
        SystemMessage(content=DETECT_SYSTEM_PROMPT),
        HumanMessage(content=f"用户消息：{user_input}"),
    ]
    result = await llm.ainvoke(messages)
    try:
        data = json.loads(_extract_json(extract_text(result.content)))
    except Exception:
        data = {"type": "new_info", "reason": "解析失败，默认处理为新信息"}

    input_type = data.get("type", "new_info")

    if input_type == "confirm":
        return {
            "is_modification": False,
            "needs_confirmation": False,
            "current_state": IntentState.CONFIRMED
            if state.get("confidence", 0) >= 0.95
            else IntentState.CLARIFYING,
        }
    elif input_type == "modify":
        return {
            "is_modification": True,
            "current_state": IntentState.MODIFYING,
        }
    else:
        return {
            "is_modification": False,
            "current_state": _resolve_state_after_input(state),
        }


def _resolve_state_after_input(state: IntentionExtractorState) -> IntentState:
    """输入新信息时，保持 CLARIFYING 或 WAIT_CONFIRM 状态"""
    cur = state.get("current_state", IntentState.INIT)
    if cur in (IntentState.INIT, IntentState.CONFIRMED):
        return IntentState.CLARIFYING
    return cur


def _get_llm(llm_cfg):
    if llm_cfg:
        return create_llm(
            provider=llm_cfg.provider,
            model=llm_cfg.model,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.base_url,
            temperature=0.3,
        )
    from app.config import settings
    return create_llm(
        provider=settings.LLM_PROVIDER,
        model=settings.LLM_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        temperature=0.3,
    )


def _extract_json(text: str) -> str:
    """从 LLM 输出中提取 JSON 字符串"""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    return match.group(0) if match else text
