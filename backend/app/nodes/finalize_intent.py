"""
节点：finalize_intent
职责：在用户确认或置信度达标后，生成最终标准化意图对象，标记状态为 FINALIZED。
对应方案第 3.2 章"标准化意图对象"和第 6.1 章 FINALIZED 状态。
"""
from copy import deepcopy
from datetime import datetime
from app.graph.state import IntentionExtractorState
from app.schemas.intent import IntentState, StandardizedIntent


async def finalize_intent_node(state: IntentionExtractorState) -> dict:
    """
    节点：锁定并输出最终意图对象。
    此操作不可逆（FINALIZED 状态）。
    """
    draft: StandardizedIntent = deepcopy(state.get("draft_intent", StandardizedIntent()))

    # 标记为已完成
    draft.state = IntentState.FINALIZED
    draft.created_at = datetime.utcnow()
    draft.confidence = state.get("confidence", draft.confidence)
    draft.confidence_breakdown = state.get("confidence_breakdown", draft.confidence_breakdown)

    # 最后一条澄清日志标记为已确认
    if draft.clarification_log:
        draft.clarification_log[-1].confirmed = True

    agent_message = (
        "✅ **意图确认完成！**\n\n"
        "我已完整理解您的任务意图，正在将标准化意图数据移交给规划器（Planner）。\n\n"
        f"**任务 ID**: `{draft.intent_id}`\n"
        f"**顶层目标**: {draft.top_goal}\n"
        f"**成功标准**: {len(draft.success_criteria)} 条\n"
        f"**约束条件**: {len(draft.constraints)} 条\n"
        f"**置信度**: {int(draft.confidence * 100)}%\n\n"
        "Planner 将基于此意图开始生成任务 DAG，请稍候……"
    )

    return {
        "draft_intent": draft,
        "current_state": IntentState.FINALIZED,
        "finalized": True,
        "agent_message": agent_message,
        "needs_confirmation": False,
    }
