"""
会话管理服务 —— 维护所有活跃会话的状态。
每个 session_id 对应一个完整的 IntentionExtractorState，
在用户多轮对话中持久化存储（内存版，可替换为 Redis/DB）。
"""
from typing import Dict, Optional
from copy import deepcopy
from app.graph.state import IntentionExtractorState
from app.schemas.intent import (
    IntentState, ClarifyPhase, StandardizedIntent,
    ConfidenceBreakdown, LLMConfig
)


class SessionStore:
    """内存会话存储，生产环境可替换为 Redis"""

    def __init__(self):
        self._sessions: Dict[str, IntentionExtractorState] = {}

    def create(self, session_id: str, llm_config: Optional[LLMConfig] = None) -> IntentionExtractorState:
        """创建新会话，返回初始化状态"""
        initial_state: IntentionExtractorState = {
            "session_id": session_id,
            "round_count": 0,
            "current_state": IntentState.INIT,
            "current_phase": ClarifyPhase.P1_GOAL,
            "llm_config": llm_config,
            "raw_user_input": "",
            "selected_card_id": None,
            "draft_intent": StandardizedIntent(state=IntentState.INIT),
            "current_cards": [],
            "current_question": "",
            "summary_text": "",
            "agent_message": "",
            "confidence": 0.0,
            "confidence_breakdown": ConfidenceBreakdown(),
            "needs_confirmation": False,
            "is_modification": False,
            "finalized": False,
            "error_message": None,
            "shown_card_titles": [],
        }
        self._sessions[session_id] = initial_state
        return initial_state

    def get(self, session_id: str) -> Optional[IntentionExtractorState]:
        return self._sessions.get(session_id)

    def update(self, session_id: str, new_state: IntentionExtractorState) -> None:
        self._sessions[session_id] = new_state

    def delete(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def exists(self, session_id: str) -> bool:
        return session_id in self._sessions

    def list_sessions(self) -> list[str]:
        return list(self._sessions.keys())


# 全局单例
session_store = SessionStore()
