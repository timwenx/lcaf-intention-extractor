"""
Pydantic 数据模型 —— 对应《Intention Extractor Complete Scheme Plan》第 3 章输出规范。
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
import uuid


# ── 状态机枚举（第 6 章） ──────────────────────────────────────────
class IntentState(str, Enum):
    INIT = "INIT"
    CLARIFYING = "CLARIFYING"
    WAIT_CONFIRM = "WAIT_CONFIRM"
    MODIFYING = "MODIFYING"
    CONFIRMED = "CONFIRMED"
    FINALIZED = "FINALIZED"


# ── 澄清阶段枚举（第 4.1 章） ────────────────────────────────────
class ClarifyPhase(str, Enum):
    P1_GOAL = "P1"           # top_goal
    P2_CRITERIA = "P2"       # success_criteria
    P3_CONSTRAINTS = "P3"    # constraints
    P4_CONTEXT = "P4"        # context
    P5_PREFERENCES = "P5"    # user_preferences


# ── 卡片模型（第 4.2 章） ─────────────────────────────────────────
class IntentCard(BaseModel):
    id: str
    title: str
    desc: str
    match_fields: List[str]


# ── 澄清日志条目（第 3.2 章） ─────────────────────────────────────
class ClarificationEntry(BaseModel):
    round: int
    phase: ClarifyPhase
    type: str                # "card_select" | "custom_input" | "user_confirm" | "user_modify"
    value: Any
    confirmed: bool = False
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ── 成功标准条目 ──────────────────────────────────────────────────
class SuccessCriterion(BaseModel):
    criterion: str
    validation: str


# ── 用户偏好 ──────────────────────────────────────────────────────
class UserPreferences(BaseModel):
    report_format: Optional[str] = None
    tone: Optional[str] = None
    language: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


# ── 置信度维度得分（第 5.1 章） ──────────────────────────────────
class ConfidenceBreakdown(BaseModel):
    goal_clarity: float = 0.0        # 权重 30%
    criteria_spec: float = 0.0       # 权重 25%
    constraint_def: float = 0.0      # 权重 20%
    context_adequ: float = 0.0       # 权重 10%
    pref_clear: float = 0.0          # 权重 5%
    confirm_signal: float = 0.0      # 权重 10%

    def compute_total(self) -> float:
        """按方案第 5.1 章加权公式计算综合置信度"""
        return (
            self.goal_clarity * 0.30
            + self.criteria_spec * 0.25
            + self.constraint_def * 0.20
            + self.context_adequ * 0.10
            + self.pref_clear * 0.05
            + self.confirm_signal * 0.10
        )

    def compute_total_dynamic(self, round_count: int = 0) -> float:
        """
        动态权重置信度计算：
        - 已有数据的维度用实际分数 * 原始权重
        - 多轮后（>=3轮）仍为空的【信息维度】，假定用户不需要，按满分计入
        - confirm_signal 不参与动态调整（确认始终重要）
        - 权重归一化，确保最大值为 1.0

        设计原则：有些任务天然没有约束条件、没有输出偏好。
        不应因为这些维度为空而无限惩罚置信度。
        """
        dim_weights = {
            "goal_clarity": (0.30, self.goal_clarity),
            "criteria_spec": (0.25, self.criteria_spec),
            "constraint_def": (0.20, self.constraint_def),
            "context_adequ": (0.10, self.context_adequ),
            "pref_clear": (0.05, self.pref_clear),
        }

        total_score = 0.0
        total_weight = 0.0

        for dim, (weight, score) in dim_weights.items():
            if score > 0.05:
                # 有实际数据的维度：用实际分数
                total_score += score * weight
                total_weight += weight
            elif round_count >= 3:
                # 多轮后仍为空：假定不需要，按满分计入
                total_score += weight  # score = 1.0
                total_weight += weight
            # else: 早期轮次且为空 → 不计入 total_weight（权重被回收）

        # confirm_signal 始终参与计算，不参与动态调整
        total_score += self.confirm_signal * 0.10
        total_weight += 0.10

        if total_weight <= 0:
            return 0.0

        # 归一化：按实际参与的总权重缩放，确保满分仍为 1.0
        all_weights_sum = 1.0  # 0.30+0.25+0.20+0.10+0.05+0.10
        return total_score * (all_weights_sum / total_weight)


# ── 标准化意图对象（第 3.2 章，最终输出） ─────────────────────────
class StandardizedIntent(BaseModel):
    intent_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    top_goal: str = ""
    success_criteria: List[SuccessCriterion] = Field(default_factory=list)
    constraints: List[str] = Field(default_factory=list)
    context: str = ""
    user_preferences: UserPreferences = Field(default_factory=UserPreferences)
    clarification_log: List[ClarificationEntry] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    confidence: float = 0.0
    confidence_breakdown: ConfidenceBreakdown = Field(default_factory=ConfidenceBreakdown)
    state: IntentState = IntentState.INIT
    current_phase: ClarifyPhase = ClarifyPhase.P1_GOAL
    round_count: int = 0


# ── API 请求/响应模型 ─────────────────────────────────────────────
class UserMessageRequest(BaseModel):
    session_id: str
    message: str
    selected_card_id: Optional[str] = None  # 用户点击了某张卡片


class LLMConfig(BaseModel):
    provider: str = "openai"          # openai | anthropic
    model: str = "gpt-4o"
    api_key: Optional[str] = None
    base_url: Optional[str] = None


class StartSessionRequest(BaseModel):
    initial_message: str
    llm_config: Optional[LLMConfig] = None


class CardResponse(BaseModel):
    cards: List[IntentCard]
    question: str
    phase: ClarifyPhase


class SummaryResponse(BaseModel):
    summary_text: str
    confidence: float
    confidence_breakdown: ConfidenceBreakdown
    state: IntentState
    current_phase: Optional[ClarifyPhase]
    cards: Optional[List[IntentCard]] = None
    question: Optional[str] = None
    is_finalized: bool = False
    final_intent: Optional[StandardizedIntent] = None


class AgentResponse(BaseModel):
    session_id: str
    message: str                        # 自然语言回复
    summary: Optional[SummaryResponse] = None
    state: IntentState
