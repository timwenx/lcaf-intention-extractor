"""
节点：evaluate_confidence
职责：根据方案第 5 章加权公式计算综合置信度，并调用 LLM 辅助打分。
"""
import json
import re
from copy import deepcopy
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import IntentionExtractorState
from app.schemas.intent import (
    ConfidenceBreakdown, IntentState, ClarifyPhase, StandardizedIntent
)
from app.llm.factory import create_llm
from app.llm.utils import extract_text


CONFIDENCE_SYSTEM_PROMPT = """你是一个意图评估专家，负责评估用户意图的完整性。
根据当前收集到的意图草稿，对以下6个维度分别打分（0.0 到 1.0）：

1. goal_clarity（目标清晰度）：top_goal 是否具体、明确、无歧义
2. criteria_spec（标准明确性）：success_criteria 是否有可验证的条件，建议至少3条
3. constraint_def（约束完整性）：constraints 是否覆盖了执行边界。
   - 如果用户明确表示"没有限制""无特殊要求"，且 constraints 中已记录"无特殊约束"，应给高分（0.8~1.0）
   - 空列表≠低分：需区分"用户没说"和"用户说没有"
4. context_adequ（背景充分性）：context 是否足够支撑后续规划
5. pref_clear（偏好清晰度）：user_preferences 中格式和风格偏好是否已定义
6. confirm_signal（确认信号）：用户是否在本轮明确确认了理解摘要

返回 JSON：
{
  "goal_clarity": 0.0~1.0,
  "criteria_spec": 0.0~1.0,
  "constraint_def": 0.0~1.0,
  "context_adequ": 0.0~1.0,
  "pref_clear": 0.0~1.0,
  "confirm_signal": 0.0~1.0,
  "reasoning": "简要说明"
}
只返回 JSON。"""


async def evaluate_confidence_node(state: IntentionExtractorState) -> dict:
    """
    节点：计算置信度。
    结合 LLM 语义评分 + 规则校验，按加权公式得到最终置信度。
    """
    draft: StandardizedIntent = state.get("draft_intent", StandardizedIntent())
    llm_cfg = state.get("llm_config")
    llm = _get_llm(llm_cfg)

    # 构造草稿摘要供 LLM 评估
    draft_summary = _build_draft_summary(draft)

    # 本轮是否收到确认信号
    confirm_in_this_round = (
        state.get("current_state") == IntentState.CONFIRMED
    )

    messages = [
        SystemMessage(content=CONFIDENCE_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"意图草稿：\n{draft_summary}\n\n"
                f"本轮用户确认了摘要：{'是' if confirm_in_this_round else '否'}"
            )
        ),
    ]

    result = await llm.ainvoke(messages)
    scores = _parse_scores(extract_text(result.content))

    # 若用户本轮明确确认，强制 confirm_signal = 1.0
    if confirm_in_this_round:
        scores["confirm_signal"] = 1.0

    # 兜底：如果 LLM 打分失败，基于草稿内容做规则评分
    if not scores or not any(k in scores for k in ["goal_clarity", "criteria_spec"]):
        scores = _rule_based_scores(draft)

    breakdown = ConfidenceBreakdown(
        goal_clarity=scores.get("goal_clarity", 0.0),
        criteria_spec=scores.get("criteria_spec", 0.0),
        constraint_def=scores.get("constraint_def", 0.0),
        context_adequ=scores.get("context_adequ", 0.0),
        pref_clear=scores.get("pref_clear", 0.0),
        confirm_signal=scores.get("confirm_signal", 0.0),
    )

    # 动态权重计算：对多轮后仍为空的信息维度，假定用户不需要
    round_count = state.get("round_count", 0)
    confidence = breakdown.compute_total_dynamic(round_count=round_count)

    # 单调递增保护：用户提供了新信息（非修改），置信度不应下降
    prev_confidence = state.get("confidence", 0.0)
    is_modification = state.get("is_modification", False)
    if not is_modification and confidence < prev_confidence:
        confidence = prev_confidence
        # 不调整 breakdown（展示实际评分），只调整总置信度

    # 同步到草稿中
    draft_copy = deepcopy(draft)
    draft_copy.confidence = confidence
    draft_copy.confidence_breakdown = breakdown

    # 判断是否可以自动结束澄清
    from app.config import settings
    threshold = settings.CONFIDENCE_THRESHOLD
    if confidence >= threshold and not state.get("needs_confirmation", True):
        new_state = IntentState.CONFIRMED
    else:
        new_state = state.get("current_state", IntentState.CLARIFYING)

    # 推进阶段
    next_phase = _decide_next_phase(draft_copy, state.get("current_phase", ClarifyPhase.P1_GOAL))

    return {
        "confidence": confidence,
        "confidence_breakdown": breakdown,
        "draft_intent": draft_copy,
        "current_phase": next_phase,
        "current_state": new_state,
    }


def _build_draft_summary(draft: StandardizedIntent) -> str:
    lines = [
        f"top_goal: {draft.top_goal or '（未填写）'}",
        f"success_criteria: {[c.criterion for c in draft.success_criteria] or '（未填写）'}",
        f"constraints: {draft.constraints or '（未填写）'}",
        f"context: {draft.context or '（未填写）'}",
        f"user_preferences: format={draft.user_preferences.report_format}, tone={draft.user_preferences.tone}",
    ]
    return "\n".join(lines)


def _parse_scores(text: str) -> dict:
    """从 LLM 输出中解析评分 JSON，多策略鲁棒解析"""
    if not text or not text.strip():
        return {}
    # 策略1：直接解析
    try:
        result = json.loads(text.strip())
        if isinstance(result, dict):
            return result
    except (json.JSONDecodeError, ValueError):
        pass
    # 策略2：去掉代码块
    cleaned = text.strip()
    cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
    cleaned = re.sub(r'\s*```$', '', cleaned)
    try:
        result = json.loads(cleaned.strip())
        if isinstance(result, dict):
            return result
    except (json.JSONDecodeError, ValueError):
        pass
    # 策略3：括号匹配
    start = cleaned.find("{")
    if start >= 0:
        depth = 0
        for i in range(start, len(cleaned)):
            if cleaned[i] == "{":
                depth += 1
            elif cleaned[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(cleaned[start:i+1])
                    except (json.JSONDecodeError, ValueError):
                        break
    return {}


def _rule_based_scores(draft: StandardizedIntent) -> dict:
    """当 LLM 打分失败时，基于草稿内容做规则评分兜底"""
    scores = {
        "goal_clarity": 0.0,
        "criteria_spec": 0.0,
        "constraint_def": 0.0,
        "context_adequ": 0.0,
        "pref_clear": 0.0,
        "confirm_signal": 0.0,
    }
    if draft.top_goal:
        # 目标越长越具体，分数越高
        scores["goal_clarity"] = min(1.0, 0.3 + len(draft.top_goal) / 50)
    if draft.success_criteria:
        scores["criteria_spec"] = min(1.0, len(draft.success_criteria) * 0.3)
    if draft.constraints:
        # 检查是否包含"无特殊约束"标记（用户明确说没有限制）
        has_no_constraint = any(
            "无" in c or "没有" in c or "不限" in c or "不限" in c
            for c in draft.constraints
        )
        if has_no_constraint:
            scores["constraint_def"] = 0.9  # 用户明确说无约束，视为充分定义
        else:
            scores["constraint_def"] = min(1.0, len(draft.constraints) * 0.3)
    if draft.context:
        scores["context_adequ"] = min(1.0, 0.3 + len(draft.context) / 100)
    if draft.user_preferences.report_format or draft.user_preferences.tone:
        scores["pref_clear"] = 0.7
    return scores


def _decide_next_phase(draft: StandardizedIntent, current_phase: ClarifyPhase) -> ClarifyPhase:
    """
    根据草稿完整性决定下一个需要澄清的阶段。
    优先推进尚未完成的最早阶段。
    """
    if not draft.top_goal:
        return ClarifyPhase.P1_GOAL
    if len(draft.success_criteria) < 2:
        return ClarifyPhase.P2_CRITERIA
    if not draft.constraints:
        return ClarifyPhase.P3_CONSTRAINTS
    if not draft.context:
        return ClarifyPhase.P4_CONTEXT
    if not draft.user_preferences.report_format:
        return ClarifyPhase.P5_PREFERENCES
    # 所有阶段已完成，保持当前阶段
    return current_phase


def _get_llm(llm_cfg):
    if llm_cfg:
        return create_llm(
            provider=llm_cfg.provider,
            model=llm_cfg.model,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.base_url,
            temperature=0.2,
        )
    from app.config import settings
    return create_llm(
        provider=settings.LLM_PROVIDER,
        model=settings.LLM_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        temperature=0.2,
    )
