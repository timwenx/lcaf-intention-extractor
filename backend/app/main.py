"""
FastAPI 应用主入口
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.routers import intent
from app.services.db_service import init_db, kv_get


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── 启动时：初始化 DB，并从 DB 恢复上次保存的 LLM 配置 ──────
    await init_db()
    saved = await kv_get("llm_config")
    if saved and isinstance(saved, dict):
        if p := saved.get("provider"):
            settings.LLM_PROVIDER = p
        if m := saved.get("model"):
            settings.LLM_MODEL = m
        if k := saved.get("api_key"):
            if saved.get("provider") == "anthropic":
                settings.ANTHROPIC_API_KEY = k
            else:
                settings.OPENAI_API_KEY = k
        if u := saved.get("base_url"):
            settings.OPENAI_BASE_URL = u
    yield


app = FastAPI(
    title="LCAF — Intention Extractor",
    description="LongChain Agent Framework 意图提取器 API",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS 配置 ──────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 注册路由 ──────────────────────────────────────────────────────
app.include_router(intent.router)


@app.get("/health", tags=["System"])
async def health():
    return {"status": "ok", "service": "LCAF Intention Extractor"}
