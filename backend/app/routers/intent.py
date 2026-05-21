"""
API 路由 —— /api/intent/*
提供意图提取相关的 REST API 端点，支持 SSE 流式输出。
"""
import json
import uuid
from fastapi import APIRouter, HTTPException, Body
from sse_starlette.sse import EventSourceResponse
from app.schemas.intent import (
    StartSessionRequest, UserMessageRequest, AgentResponse,
    StandardizedIntent, LLMConfig
)
from app.services.intent_service import start_session_stream, process_user_message_stream
from app.services.session_service import session_store
from app.services import db_service

router = APIRouter(prefix="/api/intent", tags=["Intention Extractor"])


@router.post("/sessions", summary="创建新会话（SSE 流式返回）")
async def create_session(request: StartSessionRequest):
    """
    创建新的澄清会话，处理用户的初始任务描述。
    以 SSE 流式返回每个节点的执行结果。
    """
    session_id = str(uuid.uuid4())
    try:
        return EventSourceResponse(
            start_session_stream(
                session_id=session_id,
                initial_message=request.initial_message,
                llm_config=request.llm_config,
            ),
            media_type="text/event-stream",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions/{session_id}/messages", summary="发送消息继续澄清（SSE 流式返回）")
async def send_message(session_id: str, request: UserMessageRequest):
    """
    在现有会话中发送用户消息（文本输入或卡片选择）。
    以 SSE 流式返回每个节点的执行结果。
    """
    if not session_store.exists(session_id):
        raise HTTPException(status_code=404, detail=f"会话 {session_id} 不存在")

    try:
        return EventSourceResponse(
            process_user_message_stream(
                session_id=session_id,
                user_message=request.message,
                selected_card_id=request.selected_card_id,
            ),
            media_type="text/event-stream",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/intent", response_model=StandardizedIntent, summary="获取当前意图草稿")
async def get_intent(session_id: str):
    """
    获取指定会话当前的标准化意图草稿（调试 / Planner 接入用）。
    """
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"会话 {session_id} 不存在")
    return state.get("draft_intent", StandardizedIntent())


@router.get("/sessions/{session_id}/status", summary="获取会话状态")
async def get_session_status(session_id: str):
    """
    获取会话的当前状态、置信度和阶段信息。
    """
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"会话 {session_id} 不存在")
    return {
        "session_id": session_id,
        "current_state": state.get("current_state"),
        "current_phase": state.get("current_phase"),
        "confidence": state.get("confidence", 0.0),
        "round_count": state.get("round_count", 0),
        "finalized": state.get("finalized", False),
    }


@router.delete("/sessions/{session_id}", summary="删除会话")
async def delete_session(session_id: str):
    """删除指定会话（释放内存）。"""
    if not session_store.exists(session_id):
        raise HTTPException(status_code=404, detail=f"会话 {session_id} 不存在")
    session_store.delete(session_id)
    return {"message": f"会话 {session_id} 已删除"}


@router.get("/config/llm", response_model=LLMConfig, summary="读取已保存的 LLM 配置")
async def get_llm_config():
    """
    从数据库读取上次保存的 LLM 配置，供前端页面回显。
    若从未保存过，返回当前运行时默认值（api_key 不返回）。
    """
    from app.config import settings
    saved = await db_service.kv_get("llm_config")
    if saved and isinstance(saved, dict):
        return LLMConfig(
            provider=saved.get("provider", settings.LLM_PROVIDER),
            model=saved.get("model", settings.LLM_MODEL),
            api_key=saved.get("api_key"),
            base_url=saved.get("base_url"),
        )
    return LLMConfig(provider=settings.LLM_PROVIDER, model=settings.LLM_MODEL)


@router.post("/config/llm", summary="更新 LLM 配置（全局默认）")
async def update_llm_config(config: LLMConfig = Body(...)):
    """
    更新后端默认 LLM 配置并持久化到本地 SQLite，重启后自动恢复。
    已有会话不受影响（各会话维护自己的 llm_config）。
    """
    from app.config import settings
    settings.LLM_PROVIDER = config.provider
    settings.LLM_MODEL = config.model
    if config.api_key:
        if config.provider == "openai":
            settings.OPENAI_API_KEY = config.api_key
        elif config.provider == "anthropic":
            settings.ANTHROPIC_API_KEY = config.api_key
    if config.base_url:
        settings.OPENAI_BASE_URL = config.base_url

    # 持久化到 SQLite
    await db_service.kv_set("llm_config", {
        "provider": config.provider,
        "model": config.model,
        "api_key": config.api_key,
        "base_url": config.base_url,
    })
    return {"message": "LLM 配置已保存", "provider": config.provider, "model": config.model}
