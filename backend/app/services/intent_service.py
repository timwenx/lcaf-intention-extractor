"""
Intent 意图提取服务 —— 封装 LangGraph 调用，支持 SSE 流式输出。
"""
import json
from typing import Optional, AsyncGenerator
from app.graph.intention_graph import intention_extractor_graph
from app.services.session_service import session_store
from app.schemas.intent import (
    AgentResponse, SummaryResponse, LLMConfig,
    IntentState, ClarifyPhase
)


def _make_agent_response(session_id: str, state: dict) -> AgentResponse:
    """从 LangGraph state 构造 AgentResponse"""
    draft = state.get("draft_intent")
    breakdown = state.get("confidence_breakdown")
    summary = SummaryResponse(
        summary_text=state.get("summary_text", ""),
        confidence=state.get("confidence", 0.0),
        confidence_breakdown=breakdown,
        state=state.get("current_state", IntentState.CLARIFYING),
        current_phase=state.get("current_phase"),
        cards=state.get("current_cards", []) or None,
        question=state.get("current_question") or None,
        is_finalized=state.get("finalized", False),
        final_intent=draft if state.get("finalized") else None,
    )
    return AgentResponse(
        session_id=session_id,
        message=state.get("agent_message", ""),
        summary=summary,
        state=state.get("current_state", IntentState.CLARIFYING),
    )


def _serialize_node_output(node_name: str, output: dict) -> dict:
    """将节点输出序列化为可 JSON 化的 dict"""
    result = {}
    for k, v in output.items():
        try:
            # 先尝试 Pydantic model_dump，再尝试 json.dumps
            if hasattr(v, '__iter__') and not isinstance(v, str):
                items = []
                for item in v:
                    if hasattr(item, 'model_dump'):
                        items.append(item.model_dump())
                    elif hasattr(item, 'dict'):
                        items.append(item.dict())
                    else:
                        items.append(item)
                json.dumps(items)
                result[k] = items
            elif hasattr(v, 'model_dump'):
                result[k] = v.model_dump()
            elif hasattr(v, 'dict'):
                result[k] = v.dict()
            else:
                json.dumps(v)
                result[k] = v
        except (TypeError, ValueError):
            result[k] = str(v)
    return result


async def _run_graph_stream(
    session_id: str,
    state: dict,
) -> AsyncGenerator[str, None]:
    """
    执行 LangGraph 并以 SSE 格式逐步推送事件。
    每个 LangGraph 节点执行完后推送一个 SSE event。
    最后推送完整的 AgentResponse 和 done 信号。
    """
    try:
        # 推送开始信号
        yield json.dumps({"type": "start", "session_id": session_id})

        current_state = dict(state)

        # 使用 LangGraph astream 逐步获取每个节点的输出
        async for event in intention_extractor_graph.astream(state):
            # event 是一个 dict，key 为节点名，value 为该节点的输出 dict
            for node_name, node_output in event.items():
                # 合并节点输出到当前状态
                current_state.update(node_output)

                # 推送节点完成事件
                yield json.dumps({
                    "type": "node_complete",
                    "node": node_name,
                    "data": _serialize_node_output(node_name, node_output),
                })

        # 持久化最终状态
        session_store.update(session_id, current_state)

        # 构造并推送最终 AgentResponse
        response = _make_agent_response(session_id, current_state)
        yield json.dumps({
            "type": "complete",
            "response": response.dict(),
        })

    except Exception as e:
        yield json.dumps({
            "type": "error",
            "message": str(e),
        })


async def start_session_stream(
    session_id: str,
    initial_message: str,
    llm_config: Optional[LLMConfig] = None,
) -> AsyncGenerator[str, None]:
    """创建新会话并以 SSE 流式返回"""
    session_store.create(session_id, llm_config=llm_config)
    state = session_store.get(session_id)
    state["raw_user_input"] = initial_message
    state["selected_card_id"] = None
    async for chunk in _run_graph_stream(session_id, state):
        yield chunk


async def process_user_message_stream(
    session_id: str,
    user_message: str,
    selected_card_id: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """在已有会话中以 SSE 流式返回"""
    state = session_store.get(session_id)
    if state is None:
        yield json.dumps({"type": "error", "message": f"会话 {session_id} 不存在"})
        return

    state["raw_user_input"] = user_message
    state["selected_card_id"] = selected_card_id
    async for chunk in _run_graph_stream(session_id, state):
        yield chunk
