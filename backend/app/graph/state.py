"""
LangGraph 状态定义 —— IntentionExtractorState
封装整个澄清流程中需要在各节点间传递的所有状态数据。
"""
from typing import TypedDict, Optional, List, Dict, Any
from app.schemas.intent import (
    IntentState, ClarifyPhase, StandardizedIntent,
    IntentCard, ClarificationEntry, ConfidenceBreakdown, LLMConfig
)


class IntentionExtractorState(TypedDict):
    """LangGraph 图的主状态对象，对应方案第 6.1 章状态定义"""
    # ── 基础会话信息 ──────────────────────────────────────────────
    session_id: str
    round_count: int
    current_state: IntentState          # 状态当前状态
    current_phase: ClarifyPhase         # 当前澄清阶段 P1~P5
    llm_config: Optional[LLMConfig]     # 当前会话使用的 LLM 配置

    # ── 用户输入 ──────────────────────────────────────────────────
    raw_user_input: str                 # 本轮用户原始输入
    selected_card_id: Optional[str]     # 本轮用户选择的卡片 ID（若有）

    # ── 意图草稿（渐进填充） ──────────────────────────────────────
    draft_intent: StandardizedIntent    # 当前意图草稿

    # ── 当前轮次输出 ──────────────────────────────────────────────
    current_cards: List[IntentCard]     # 本轮生成的 3 张卡片
    current_question: str               # 本轮提问
    summary_text: str                   # 本轮理解摘要（展示给用户）
    agent_message: str                  # 发给前端的自然语言消息

    # ── 置信度 ───────────────────────────────────────────────────
    confidence: float
    confidence_breakdown: ConfidenceBreakdown

    # ── 历史记录 ────────────────────────────────────────────────
    shown_card_titles: List[str]         # 历史已展示过的卡片标题（用于去重）

    # ── 流程控制 ──────────────────────────────────────────────────
    needs_confirmation: bool            # 是否需要等待用户确认
    is_modification: bool               # 本轮是否检测到用户在修改意图
    finalized: bool                     # 是否已生成最终输出
    error_message: Optional[str]        # 异常信息
