"""
节点：generate_summary
职责：生成当前理解摘要，以自然语言向用户展示当前意图理解状态。
对应方案第 4.3 章"理解摘要与确认机制"。
"""
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import IntentionExtractorState
from app.schemas.intent import IntentState, ClarifyPhase, StandardizedIntent, ConfidenceBreakdown
from app.llm.factory import create_llm
from app.llm.utils import extract_text


SUMMARY_SYSTEM_PROMPT = """你是一个意图澄清助手。请向用户展示当前对其任务的理解。

要求：
1. 先简要总结用户想要做什么（用自然语言，不要用列表格式开头）
2. 然后列出已收集到的关键信息，只列出已有内容的维度：
   - 🎯 目标：...（如果有）
   - ✅ 成功标准：...（如果有）
   - 🚫 约束条件：...（如果有）
   - 📋 背景信息：...（如果有）
   - 🎨 偏好：...（如果有）
3. 最后用自然的语气指出还缺什么，引导用户补充。语气友好、像对话，不要像填表
4. 绝对不要出现"（待补充）"这种冷漠的标签，而是用自然的语言引导

示例：
"听起来你想要深入了解 Agent 开发的各个方面！我已经了解到：
- 🎯 目标是深入学习 Agent 开发
- ✅ 成功标准包括：覆盖记忆管理、多Agent调度、Harness 等核心模块，每个模块需要对比不同来源的材料...

不过我还不太清楚：你有没有时间方面的要求？最终希望以什么形式输出（笔记？报告？博客文章？）

随便聊聊就好，想到什么说什么 😊"

只返回摘要文本，不要 JSON。"""


async def generate_summary_node(state: IntentionExtractorState) -> dict:
    """
    节点：生成自然语言理解摘要并构造展示给用户的消息。
    """
    draft: StandardizedIntent = state.get("draft_intent", StandardizedIntent())
    confidence: float = state.get("confidence", 0.0)
    breakdown: ConfidenceBreakdown = state.get("confidence_breakdown", ConfidenceBreakdown())
    current_state = state.get("current_state", IntentState.CLARIFYING)
    llm_cfg = state.get("llm_config")
    llm = _get_llm(llm_cfg)

    draft_desc = _build_draft_desc(draft)

    messages = [
        SystemMessage(content=SUMMARY_SYSTEM_PROMPT),
        HumanMessage(content=f"当前意图草稿：\n{draft_desc}"),
    ]

    result = await llm.ainvoke(messages)
    summary_text = extract_text(result.content).strip()

    # ── 兜底：如果 LLM 返回空，基于草稿字段生成基础摘要 ──────────
    if not summary_text:
        summary_text = _build_fallback_summary(draft)

    # 构造最终发给前端的完整消息
    confidence_pct = int(confidence * 100)
    agent_message = summary_text

    # 置信度信息作为轻量提示
    from app.config import settings
    if confidence >= settings.CONFIDENCE_THRESHOLD:
        agent_message += (
            f"\n\n> 📊 理解置信度 {confidence_pct}%，信息已足够充分。"
        )
    else:
        # 列出还缺失的维度
        missing = []
        if not draft.top_goal:
            missing.append("目标")
        if len(draft.success_criteria) < 2:
            missing.append(f"成功标准（当前{len(draft.success_criteria)}条）")
        if not draft.constraints:
            missing.append("约束条件")
        if not draft.context:
            missing.append("背景信息")
        if not draft.user_preferences.report_format:
            missing.append("输出偏好")
        if missing:
            agent_message += f"\n\n> 📊 置信度 {confidence_pct}%，还可以补充：{'、'.join(missing)}"

    return {
        "summary_text": summary_text,
        "agent_message": agent_message,
        "needs_confirmation": False,
        "current_state": IntentState.CLARIFYING,
    }


def _build_draft_desc(draft: StandardizedIntent) -> str:
    criteria_str = (
        "；".join([c.criterion for c in draft.success_criteria])
        if draft.success_criteria
        else "（待补充）"
    )
    return (
        f"顶层目标：{draft.top_goal or '（待补充）'}\n"
        f"成功标准：{criteria_str}\n"
        f"约束条件：{'、'.join(draft.constraints) if draft.constraints else '（待补充）'}\n"
        f"背景信息：{draft.context or '（待补充）'}\n"
        f"报告格式偏好：{draft.user_preferences.report_format or '（待补充）'}\n"
        f"风格偏好：{draft.user_preferences.tone or '（待补充）'}"
    )


def _build_fallback_summary(draft: StandardizedIntent) -> str:
    """当 LLM 调用失败或返回空时，基于草稿字段生成基础摘要"""
    parts = []
    if draft.top_goal:
        parts.append(f"🎯 目标：{draft.top_goal}")
    if draft.success_criteria:
        criteria = "、".join([c.criterion for c in draft.success_criteria])
        parts.append(f"✅ 成功标准：{criteria}")
    if draft.constraints:
        parts.append(f"🚫 约束条件：{'、'.join(draft.constraints)}")
    if draft.context:
        parts.append(f"📋 背景信息：{draft.context}")
    if draft.user_preferences.report_format or draft.user_preferences.tone:
        prefs = []
        if draft.user_preferences.report_format:
            prefs.append(f"格式：{draft.user_preferences.report_format}")
        if draft.user_preferences.tone:
            prefs.append(f"风格：{draft.user_preferences.tone}")
        parts.append(f"🎨 偏好：{'、'.join(prefs)}")
    if parts:
        return "我目前了解到：\n" + "\n".join(parts)
    return "我还在了解你的需求，请继续描述 😊"


def _get_phase_hint(phase: ClarifyPhase, draft: StandardizedIntent) -> str:
    hints = {
        ClarifyPhase.P1_GOAL: "明确顶层目标",
        ClarifyPhase.P2_CRITERIA: f"补充成功标准（当前 {len(draft.success_criteria)} 条，建议至少 2 条）",
        ClarifyPhase.P3_CONSTRAINTS: "列出硬性约束条件",
        ClarifyPhase.P4_CONTEXT: "提供任务背景信息",
        ClarifyPhase.P5_PREFERENCES: "确定输出格式偏好",
    }
    return hints.get(phase, "")


def _get_llm(llm_cfg):
    if llm_cfg:
        return create_llm(
            provider=llm_cfg.provider,
            model=llm_cfg.model,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.base_url,
            temperature=0.5,
        )
    from app.config import settings
    return create_llm(
        provider=settings.LLM_PROVIDER,
        model=settings.LLM_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        temperature=0.5,
    )
