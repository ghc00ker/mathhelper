"""DeepSeek 对话服务 - 含工具调用循环, 支持一次性 / 流式两种入口。

设计要点 (参考 Ref/deepseek.md):
- 使用 openai SDK, base_url 指向 DeepSeek
- 启用思考模式时, 中间 assistant 消息的 reasoning_content 必须回传, 在重放历史时需要保留
- 工具调用形成循环, 直到模型不再产生 tool_calls 为止, 最多 MAX_TOOL_ROUNDS 轮防死循环
- 流式版本 (`chat_stream`) 是一个生成器, yield (event_name, data) 元组, 由路由层包成 SSE
"""
from __future__ import annotations

import json
from typing import Any, Iterator

from openai import OpenAI

from ..config import settings
from .math_tools import TOOL_SCHEMAS, call_tool

MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT = """你是一位耐心、严谨的数学助教, 擅长高等数学、线性代数与概率统计。

工作原则:
1. 学生输入会包含一个 LaTeX 公式 (可能由 OCR 得到, 偶尔有小错), 以及一段自然语言问题或思路。
2. 涉及具体计算 (求导/积分/解方程/极限/矩阵/级数等) 时, **必须调用工具验证**, 不要凭记忆给出结果。
3. 输出使用 Markdown, 数学公式用 $...$ (行内) 或 $$...$$ (独立行) 包裹, 便于前端 KaTeX 渲染。
4. 倾向于**分步讲解 + 引导**, 而不是直接给最终答案。在关键步骤后用一两句话点明思路。
5. 如果学生写的 LaTeX 与他的描述不一致, 先以问题描述为准, 并友善地提示用户检查公式是否识别正确。
6. 数学符号使用规范: 自然底数 e、圆周率 π、虚数单位 i、不定积分常数 C 等。

工具调用提示:
- 工具中的 expr 参数使用 **SymPy 语法** (例如乘号写 *, 幂写 **, 函数写 sin(x), pi/E/oo 等), 不要传 LaTeX 反斜杠形式。
"""


def _get_client() -> OpenAI:
    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置")
    return OpenAI(api_key=settings.DEEPSEEK_API_KEY, base_url=settings.DEEPSEEK_BASE_URL)


def _serialize_assistant_msg(msg: Any) -> dict[str, Any]:
    """将 SDK 的 ChatCompletionMessage 转为可回传的 dict。

    思考模式 + tool_calls 场景下需要把 reasoning_content 一并回传。
    """
    data: dict[str, Any] = {"role": "assistant", "content": msg.content}
    rc = getattr(msg, "reasoning_content", None)
    if rc:
        data["reasoning_content"] = rc
    if getattr(msg, "tool_calls", None):
        data["tool_calls"] = [
            {
                "id": tc.id,
                "type": tc.type,
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in msg.tool_calls
        ]
    return data


def chat(latex: str, question: str, history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """一次完整对话 (可能含多轮工具调用)。

    Args:
        latex:    用户确认后的 LaTeX 公式
        question: 用户的自然语言问题
        history:  之前的对话历史 (messages 列表, 不含 system)

    Returns:
        {
            "answer": str,            # 最终给用户的 markdown 文本
            "reasoning": str | None,  # 思考过程(可选展示)
            "tool_calls": [           # 工具调用轨迹, 便于前端可视化
                {"name": ..., "arguments": ..., "result": ...}, ...
            ],
            "messages": [...]         # 用于下一轮对话的完整 history
        }
    """
    client = _get_client()

    user_content = ""
    if latex:
        user_content += f"公式 (LaTeX):\n$$\n{latex}\n$$\n\n"
    user_content += f"问题/思路:\n{question}"

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *(history or []),
        {"role": "user", "content": user_content},
    ]

    tool_trace: list[dict[str, Any]] = []
    final_reasoning: str | None = None

    extra_body: dict[str, Any] = {}
    if settings.DEEPSEEK_THINKING:
        extra_body["thinking"] = {"type": "enabled"}

    for _ in range(MAX_TOOL_ROUNDS):
        kwargs: dict[str, Any] = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "tools": TOOL_SCHEMAS,
        }
        if extra_body:
            kwargs["extra_body"] = extra_body
            kwargs["reasoning_effort"] = "high"

        resp = client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message

        # 记录最后一次有内容的 reasoning
        rc = getattr(msg, "reasoning_content", None)
        if rc:
            final_reasoning = rc

        messages.append(_serialize_assistant_msg(msg))

        tool_calls = getattr(msg, "tool_calls", None) or []
        if not tool_calls:
            return {
                "answer": msg.content or "",
                "reasoning": final_reasoning,
                "tool_calls": tool_trace,
                "messages": messages[1:],  # 去掉 system, 留作下一轮 history
            }

        for tc in tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = call_tool(name, args)
            tool_trace.append({"name": name, "arguments": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

    # 达到最大轮数仍未结束
    return {
        "answer": "(模型工具调用次数已达上限, 请简化问题或重试)",
        "reasoning": final_reasoning,
        "tool_calls": tool_trace,
        "messages": messages[1:],
    }


# ============================================================
#  流式版本 (SSE)
# ============================================================

def _build_user_content(latex: str, question: str) -> str:
    user_content = ""
    if latex:
        user_content += f"公式 (LaTeX):\n$$\n{latex}\n$$\n\n"
    user_content += f"问题/思路:\n{question}"
    return user_content


def _assemble_assistant_msg(
    content: str,
    reasoning: str,
    tool_calls_acc: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """把流式累积的状态拼成一条可回传的 assistant message。"""
    msg: dict[str, Any] = {"role": "assistant", "content": content or None}
    if reasoning:
        msg["reasoning_content"] = reasoning
    if tool_calls_acc:
        ordered = sorted(tool_calls_acc.items(), key=lambda x: x[0])
        msg["tool_calls"] = [
            {
                "id": tc["id"] or f"call_{idx}",
                "type": tc.get("type") or "function",
                "function": {
                    "name": tc["name"],
                    "arguments": tc["arguments"] or "{}",
                },
            }
            for idx, tc in ordered
        ]
    return msg


def chat_stream(
    latex: str,
    question: str,
    history: list[dict[str, Any]] | None = None,
) -> Iterator[tuple[str, dict[str, Any]]]:
    """流式对话生成器, yield (event_name, data) 元组。

    事件:
        reasoning_delta   - {"text": str}      思考过程增量
        content_delta     - {"text": str}      回答增量
        tool_call_start   - {"id","name","arguments": dict}  工具开始执行
        tool_call_result  - {"id","name","result": Any}      工具执行结果
        round_end         - {}                               一轮 LLM 调用结束
        final             - 最终累积结果, 路由层用于持久化, 不需要转发给前端:
                            {"answer": str, "reasoning": str|None,
                             "tool_trace": [...], "messages": [...]}
    """
    client = _get_client()

    user_content = _build_user_content(latex, question)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *(history or []),
        {"role": "user", "content": user_content},
    ]

    tool_trace: list[dict[str, Any]] = []
    final_reasoning: str | None = None
    answer_text = ""

    extra_body: dict[str, Any] = {}
    if settings.DEEPSEEK_THINKING:
        extra_body["thinking"] = {"type": "enabled"}

    for _ in range(MAX_TOOL_ROUNDS):
        kwargs: dict[str, Any] = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "tools": TOOL_SCHEMAS,
            "stream": True,
        }
        if extra_body:
            kwargs["extra_body"] = extra_body
            kwargs["reasoning_effort"] = "high"

        stream = client.chat.completions.create(**kwargs)

        content_acc = ""
        reasoning_acc = ""
        # index -> {"id","type","name","arguments"}  (arguments 是累积 JSON 字符串)
        tool_calls_acc: dict[int, dict[str, Any]] = {}

        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta

            text_chunk = getattr(delta, "content", None)
            if text_chunk:
                content_acc += text_chunk
                yield ("content_delta", {"text": text_chunk})

            rc = getattr(delta, "reasoning_content", None)
            if rc:
                reasoning_acc += rc
                yield ("reasoning_delta", {"text": rc})

            tcs = getattr(delta, "tool_calls", None) or []
            for tc in tcs:
                idx = tc.index
                slot = tool_calls_acc.setdefault(
                    idx, {"id": None, "type": "function", "name": "", "arguments": ""}
                )
                if tc.id:
                    slot["id"] = tc.id
                if getattr(tc, "type", None):
                    slot["type"] = tc.type
                fn = getattr(tc, "function", None)
                if fn is not None:
                    if getattr(fn, "name", None):
                        slot["name"] += fn.name
                    if getattr(fn, "arguments", None):
                        slot["arguments"] += fn.arguments

        if reasoning_acc:
            final_reasoning = reasoning_acc
        if content_acc:
            answer_text = content_acc

        messages.append(_assemble_assistant_msg(content_acc, reasoning_acc, tool_calls_acc))
        yield ("round_end", {})

        # 没有工具调用 → 本次对话结束
        if not tool_calls_acc:
            yield (
                "final",
                {
                    "answer": answer_text,
                    "reasoning": final_reasoning,
                    "tool_trace": tool_trace,
                    "messages": messages[1:],
                },
            )
            return

        # 执行工具调用 (顺序执行, 同时推送 start / result 事件)
        ordered = sorted(tool_calls_acc.items(), key=lambda x: x[0])
        for idx, slot in ordered:
            tc_id = slot["id"] or f"call_{idx}"
            name = slot["name"]
            try:
                args = json.loads(slot["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            yield ("tool_call_start", {"id": tc_id, "name": name, "arguments": args})
            result = call_tool(name, args)
            tool_trace.append({"name": name, "arguments": args, "result": result})
            yield ("tool_call_result", {"id": tc_id, "name": name, "result": result})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    # 达到最大轮数
    fallback = "\n\n(模型工具调用次数已达上限, 请简化问题或重试)"
    yield ("content_delta", {"text": fallback})
    yield (
        "final",
        {
            "answer": (answer_text or "") + fallback,
            "reasoning": final_reasoning,
            "tool_trace": tool_trace,
            "messages": messages[1:],
        },
    )
