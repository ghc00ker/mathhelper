"""SQLite 持久化层 — 对话与对话回合。

设计:
- 用 stdlib sqlite3 即可, 不引入 SQLAlchemy 等重量依赖。
- 每次调用现开连接 (短生命周期), 避免跨线程问题; FastAPI 是异步的, 但这里都是
  CPU/磁盘短操作, 写一次几毫秒, 不阻塞事件循环到可感知。
- 启用 WAL + foreign_keys, 让读写更顺畅, 删除会话时 turn 自动级联。

表结构:
- conversation(id PK TEXT, title, created_at, updated_at, llm_history JSON)
- turn(id PK INT, conversation_id FK, user_latex, user_question,
       ai_answer, ai_reasoning, tool_calls JSON, created_at)

`llm_history` 是给 DeepSeek 重放用的完整 messages (不含 system),
`turn` 是给前端展示用的"一问一答"快照。
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DB_DIR / "app.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversation (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL DEFAULT '新对话',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    llm_history TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS turn (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
    user_latex      TEXT,
    user_question   TEXT,
    ai_answer       TEXT,
    ai_reasoning    TEXT,
    tool_calls      TEXT NOT NULL DEFAULT '[]',
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_turn_conv ON turn(conversation_id, id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, isolation_level=None)  # autocommit
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = WAL")
        yield con
    finally:
        con.close()


def init_db() -> None:
    with _conn() as c:
        c.executescript(_SCHEMA)


# ============================================================
#  Conversation CRUD
# ============================================================

def create_conversation(title: str = "新对话") -> dict[str, Any]:
    cid = uuid.uuid4().hex[:16]
    now = _now()
    with _conn() as c:
        c.execute(
            "INSERT INTO conversation (id, title, created_at, updated_at, llm_history)"
            " VALUES (?, ?, ?, ?, '[]')",
            (cid, title, now, now),
        )
    return {
        "id": cid,
        "title": title,
        "created_at": now,
        "updated_at": now,
        "turn_count": 0,
    }


def list_conversations() -> list[dict[str, Any]]:
    sql = """
        SELECT c.id, c.title, c.created_at, c.updated_at,
               (SELECT COUNT(*) FROM turn t WHERE t.conversation_id = c.id) AS turn_count
        FROM conversation c
        ORDER BY datetime(c.updated_at) DESC
    """
    with _conn() as c:
        rows = c.execute(sql).fetchall()
    return [dict(r) for r in rows]


def get_conversation(cid: str) -> dict[str, Any] | None:
    with _conn() as c:
        row = c.execute(
            "SELECT id, title, created_at, updated_at, llm_history FROM conversation WHERE id = ?",
            (cid,),
        ).fetchone()
        if not row:
            return None
        turns = c.execute(
            "SELECT id, user_latex, user_question, ai_answer, ai_reasoning, tool_calls, created_at"
            " FROM turn WHERE conversation_id = ? ORDER BY id ASC",
            (cid,),
        ).fetchall()

    return {
        "id": row["id"],
        "title": row["title"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "llm_history": _sanitize_llm_history(json.loads(row["llm_history"] or "[]")),
        "turns": [
            {
                "id": t["id"],
                "user_latex": t["user_latex"],
                "user_question": t["user_question"],
                "ai_answer": t["ai_answer"],
                "ai_reasoning": t["ai_reasoning"],
                "tool_calls": json.loads(t["tool_calls"] or "[]"),
                "created_at": t["created_at"],
            }
            for t in turns
        ],
    }


def get_llm_history(cid: str) -> list[dict[str, Any]]:
    with _conn() as c:
        row = c.execute(
            "SELECT llm_history FROM conversation WHERE id = ?", (cid,)
        ).fetchone()
    if not row:
        return []
    return _sanitize_llm_history(json.loads(row["llm_history"] or "[]"))


def rename_conversation(cid: str, title: str) -> bool:
    with _conn() as c:
        cur = c.execute(
            "UPDATE conversation SET title = ?, updated_at = ? WHERE id = ?",
            (title, _now(), cid),
        )
        return cur.rowcount > 0


def delete_conversation(cid: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM conversation WHERE id = ?", (cid,))
        return cur.rowcount > 0


# ============================================================
#  Turn 写入
# ============================================================

def _auto_title(question: str, fallback: str = "新对话") -> str:
    q = (question or "").strip().splitlines()[0] if question else ""
    q = q.strip()
    if not q:
        return fallback
    return q[:30] + ("..." if len(q) > 30 else "")


def _sanitize_llm_history(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """跨轮持久化的 llm_history 清理:

    DeepSeek 思考模式下, 把上轮 assistant.reasoning_content 回传给 API 会让
    新一轮请求行为异常 (报错或回空). 在写库 / 加载时都剥掉它, 保证下次重放干净.

    工具调用循环内部 (chat_stream 单次执行的中间 assistant) 仍会保留
    reasoning_content, 不受这里影响.
    """
    cleaned: list[dict[str, Any]] = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        if m.get("role") == "assistant" and "reasoning_content" in m:
            m = {k: v for k, v in m.items() if k != "reasoning_content"}
        cleaned.append(m)
    return cleaned


def append_turn(
    *,
    conversation_id: str,
    user_latex: str | None,
    user_question: str,
    ai_answer: str,
    ai_reasoning: str | None,
    tool_calls: list[dict[str, Any]],
    new_llm_history: list[dict[str, Any]],
) -> dict[str, Any]:
    """追加一条 turn, 同时更新 conversation.llm_history 与 updated_at。
    如果会话当前还是默认标题 "新对话", 用本次问题自动生成。
    """
    now = _now()
    # 跨轮重放前清理 (见 _sanitize_llm_history 注释)
    safe_history = _sanitize_llm_history(new_llm_history)

    with _conn() as c:
        row = c.execute(
            "SELECT title FROM conversation WHERE id = ?", (conversation_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"conversation {conversation_id} not found")

        new_title: str | None = None
        if row["title"] in ("", "新对话"):
            new_title = _auto_title(user_question)

        cur = c.execute(
            "INSERT INTO turn (conversation_id, user_latex, user_question, ai_answer,"
            "  ai_reasoning, tool_calls, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                conversation_id,
                user_latex,
                user_question,
                ai_answer,
                ai_reasoning,
                json.dumps(tool_calls, ensure_ascii=False),
                now,
            ),
        )
        turn_id = cur.lastrowid

        if new_title is not None:
            c.execute(
                "UPDATE conversation SET title = ?, updated_at = ?, llm_history = ? WHERE id = ?",
                (new_title, now, json.dumps(safe_history, ensure_ascii=False), conversation_id),
            )
        else:
            c.execute(
                "UPDATE conversation SET updated_at = ?, llm_history = ? WHERE id = ?",
                (now, json.dumps(safe_history, ensure_ascii=False), conversation_id),
            )

    return {
        "turn_id": turn_id,
        "conversation_id": conversation_id,
        "title": new_title,  # None 表示未修改
        "updated_at": now,
    }
