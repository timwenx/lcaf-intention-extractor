"""
LangGraph 主图构建 —— Intention Extractor State Graph
实现方案第 6 章状态机：INIT → CLARIFYING → WAIT_CONFIRM → CONFIRMED/MODIFYING → FINALIZED

图结构：
  入口
    ↓
  detect_intent        （判断用户输入类型：确认/修改/新信息）
    ↓
  [条件分支]
    ├─ "confirm"   → evaluate_confidence → [>=95% → finalize] [<95% → generate_cards → generate_summary]
    ├─ "modify"    → update_draft → evaluate_confidence → generate_cards → generate_summary
    └─ "new_info"  → update_draft → evaluate_confidence → generate_cards → generate_summary
"""
from langgraph.graph import StateGraph, END
from app.graph.state import IntentionExtractorState
from app.nodes.detect_intent import detect_intent_node
from app.nodes.update_draft import update_draft_node
from app.nodes.evaluate_confidence import evaluate_confidence_node
from app.nodes.generate_cards import generate_cards_node
from app.nodes.generate_summary import generate_summary_node
from app.nodes.finalize_intent import finalize_intent_node
from app.schemas.intent import IntentState


def _route_after_detect(state: IntentionExtractorState) -> str:
    """detect_intent 后的路由：确认 → 评估置信度；否则 → 更新草稿"""
    cur = state.get("current_state", IntentState.CLARIFYING)
    if cur == IntentState.CONFIRMED:
        return "evaluate_confidence"
    return "update_draft"


def _route_after_confidence(state: IntentionExtractorState) -> str:
    """evaluate_confidence 后的路由：达标 → 最终化；未达标 → 生成卡片继续澄清"""
    from app.config import settings
    confidence = state.get("confidence", 0.0)
    cur_state = state.get("current_state", IntentState.CLARIFYING)

    if cur_state == IntentState.CONFIRMED or confidence >= settings.CONFIDENCE_THRESHOLD:
        # 用户明确确认 → 直接最终化
        return "finalize_intent"
    return "generate_cards"


def build_intention_extractor_graph() -> StateGraph:
    """构建并编译 Intention Extractor 的 LangGraph StateGraph"""
    builder = StateGraph(IntentionExtractorState)

    # ── 注册节点 ──────────────────────────────────────────────────
    builder.add_node("detect_intent", detect_intent_node)
    builder.add_node("update_draft", update_draft_node)
    builder.add_node("evaluate_confidence", evaluate_confidence_node)
    builder.add_node("generate_cards", generate_cards_node)
    builder.add_node("generate_summary", generate_summary_node)
    builder.add_node("finalize_intent", finalize_intent_node)

    # ── 设置入口 ──────────────────────────────────────────────────
    builder.set_entry_point("detect_intent")

    # ── 注册边 ───────────────────────────────────────────────────
    builder.add_conditional_edges(
        "detect_intent",
        _route_after_detect,
        {
            "evaluate_confidence": "evaluate_confidence",
            "update_draft": "update_draft",
        },
    )

    # update_draft 后 → 评估置信度
    builder.add_edge("update_draft", "evaluate_confidence")

    # evaluate_confidence 后 → 条件分支
    builder.add_conditional_edges(
        "evaluate_confidence",
        _route_after_confidence,
        {
            "finalize_intent": "finalize_intent",
            "generate_cards": "generate_cards",
        },
    )

    # generate_cards → generate_summary
    builder.add_edge("generate_cards", "generate_summary")

    # generate_summary → END（等待用户下一轮输入）
    builder.add_edge("generate_summary", END)

    # finalize_intent → END
    builder.add_edge("finalize_intent", END)

    return builder.compile()


# 全局编译好的图实例（避免重复编译）
intention_extractor_graph = build_intention_extractor_graph()
