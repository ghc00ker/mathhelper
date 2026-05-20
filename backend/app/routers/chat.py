"""对话路由 - /api/chat (一次性) 与 /api/chat/stream (SSE 流式)

支持 (可选) `conversation_id`:
- 提供则从 SQLite 加载该会话的历史并追加; 不提供则自动新建一个会话。
- 一次对话完成后, 把新的 llm_history 与一条 turn 快照写回数据库。
"""
import json
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import db
from ..services.llm import chat, chat_stream

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    latex: str = Field("", description="用户确认后的 LaTeX 公式 (可空)")
    question: str = Field(..., min_length=1, description="自然语言问题/思路描述")
    conversation_id: str | None = Field(
        default=None, description="为空则自动新建一个会话"
    )
    # 兼容旧前端: 仍接受 history, 但仅在未提供 conversation_id 时作为兜底使用
    history: list[dict[str, Any]] = Field(
        default_factory=list, description="此前的对话历史 (仅当未传 conversation_id 时生效)"
    )


@router.post("/chat")
def chat_endpoint(req: ChatRequest):
    if not req.question.strip() and not req.latex.strip():
        raise HTTPException(status_code=400, detail="公式与问题不能同时为空")

    # 1. 解析 / 创建会话
    if req.conversation_id:
        conv = db.get_conversation(req.conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="对话不存在")
        cid = conv["id"]
        history = conv["llm_history"]
    else:
        new_conv = db.create_conversation()
        cid = new_conv["id"]
        history = list(req.history or [])

    # 2. 调用 LLM
    try:
        result = chat(latex=req.latex, question=req.question, history=history)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"对话失败: {e}") from e

    # 3. 持久化: turn 快照 + 新 llm_history
    try:
        meta = db.append_turn(
            conversation_id=cid,
            user_latex=req.latex or None,
            user_question=req.question,
            ai_answer=result.get("answer", "") or "",
            ai_reasoning=result.get("reasoning"),
            tool_calls=result.get("tool_calls") or [],
            new_llm_history=result.get("messages") or [],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"对话持久化失败: {e}") from e

    return {
        **result,
        "conversation_id": cid,
        "turn_id": meta["turn_id"],
        "title": meta["title"],  # 若有自动改名则返回新标题, 否则 None
    }


# ============================================================
#  SSE 流式版本
# ============================================================

def _sse(event: str, data: dict[str, Any]) -> bytes:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n".encode("utf-8")


@router.post("/chat/stream")
def chat_stream_endpoint(req: ChatRequest):
    """SSE 流式对话, 事件类型见 services/llm.chat_stream 注释。

    返回事件 (依次):
        meta              - {"conversation_id"}
        reasoning_delta   - {"text"}
        content_delta     - {"text"}
        tool_call_start   - {"id","name","arguments"}
        tool_call_result  - {"id","name","result"}
        round_end         - {}
        done              - {"conversation_id","turn_id","title"}
        error             - {"message"}
    """
    if not req.question.strip() and not req.latex.strip():
        raise HTTPException(status_code=400, detail="公式与问题不能同时为空")

    # 1. 解析 / 创建会话 (在生成器外执行, 失败时能直接返回 4xx)
    if req.conversation_id:
        conv = db.get_conversation(req.conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="对话不存在")
        cid = conv["id"]
        history = conv["llm_history"]
    else:
        new_conv = db.create_conversation()
        cid = new_conv["id"]
        history = list(req.history or [])

    def event_source():
        yield _sse("meta", {"conversation_id": cid})

        answer = ""
        reasoning: str | None = None
        tool_trace: list[dict[str, Any]] = []
        messages_final: list[dict[str, Any]] = []

        try:
            for event, data in chat_stream(req.latex, req.question, history):
                if event == "final":
                    answer = data.get("answer", "") or ""
                    reasoning = data.get("reasoning")
                    tool_trace = data.get("tool_trace") or []
                    messages_final = data.get("messages") or []
                    continue  # 不转发给前端
                yield _sse(event, data)
        except Exception as e:  # noqa: BLE001
            yield _sse("error", {"message": f"对话失败: {e}"})
            return

        # 2. 持久化 turn + llm_history
        try:
            meta = db.append_turn(
                conversation_id=cid,
                user_latex=req.latex or None,
                user_question=req.question,
                ai_answer=answer,
                ai_reasoning=reasoning,
                tool_calls=tool_trace,
                new_llm_history=messages_final,
            )
        except Exception as e:  # noqa: BLE001
            yield _sse("error", {"message": f"对话持久化失败: {e}"})
            return

        yield _sse(
            "done",
            {
                "conversation_id": cid,
                "turn_id": meta["turn_id"],
                "title": meta["title"],
            },
        )

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",  # 防止 nginx 等反向代理缓冲
    }
    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers=headers,
    )
