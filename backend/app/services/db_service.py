"""
SQLite 数据库服务 —— 使用标准库 sqlite3（同步）持久化配置项。
运行在 FastAPI 的异步环境中时，通过 run_in_executor 包裹执行。
数据库文件存储在 backend/ 目录下的 lcaf.db。
"""
import sqlite3
import json
import asyncio
from pathlib import Path
from functools import partial
from typing import Optional, Union

DB_PATH = str(Path(__file__).parent.parent.parent / "lcaf.db")


def _init_db_sync() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS kv_store (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.commit()


def _kv_set_sync(key: str, raw: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO kv_store(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, raw),
        )
        conn.commit()


def _kv_get_sync(key: str) -> Optional[str]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT value FROM kv_store WHERE key=?", (key,)
        ).fetchone()
        return row[0] if row else None


async def init_db() -> None:
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _init_db_sync)


async def kv_set(key: str, value: Union[dict, str]) -> None:
    raw = json.dumps(value, ensure_ascii=False) if isinstance(value, dict) else value
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, partial(_kv_set_sync, key, raw))


async def kv_get(key: str) -> Optional[Union[dict, str]]:
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(None, partial(_kv_get_sync, key))
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw

