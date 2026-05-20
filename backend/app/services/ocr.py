"""手写公式 OCR 服务 — 支持 GLM-4.6V / Qwen3.6-Plus / SimpleTex (公式/通用) 四种后端。

- GLM-4.6V             : 智谱多模态大模型, 接口与 OpenAI 兼容。
- Qwen3.6-Plus         : 阿里百炼多模态大模型 (DashScope OpenAI 兼容端点), 手写草稿表现强。
- SimpleTex (公式)     : 专用公式识别 latex_ocr, 输出纯 LaTeX。
- SimpleTex (通用图片) : simpletex_ocr 接口, 支持文档/表格/混排, 可开启自动旋转矫正。

入口函数 `recognize_formula(image_bytes)` 根据 settings.OCR_PROVIDER 自动派发。
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import random
import re
import string
from typing import Any

import requests
from openai import OpenAI

from ..config import settings


class OCRError(RuntimeError):
    pass


_OCR_SYSTEM_PROMPT = """你是一个数学公式 OCR 引擎。
任务: 仔细识别图片中的全部数学内容(手写体或印刷体), 输出对应的 LaTeX 源码。

严格要求:
1. 仅输出 LaTeX 源码本身, 不要任何解释、说明、问候。
2. 不要使用 ``` 代码块包裹。
3. 不要使用 $...$ 或 $$...$$ 包裹, 直接输出公式内容。
4. 多行公式之间用 \\\\ 换行。
5. 如果图片中确实没有任何数学公式, 仅输出: [EMPTY]
"""

_OCR_USER_PROMPT = "请识别这张图片中的数学公式, 仅返回 LaTeX。"


def _detect_mime(image_bytes: bytes) -> str:
    if image_bytes.startswith(b"\x89PNG"):
        return "image/png"
    if image_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if image_bytes[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"  # 兜底


def _strip_latex(text: str) -> str:
    """去除模型偶尔会加的 ``` 包裹、$ 包裹等。"""
    t = text.strip()
    m = re.match(r"^```(?:latex|tex|math)?\s*([\s\S]*?)\s*```$", t, re.IGNORECASE)
    if m:
        t = m.group(1).strip()
    if t.startswith("$$") and t.endswith("$$"):
        t = t[2:-2].strip()
    elif t.startswith("$") and t.endswith("$") and len(t) > 2:
        t = t[1:-1].strip()
    return t


# ============================================================
#  GLM-4.6V 实现
# ============================================================

def _build_data_url(image_bytes: bytes) -> str:
    mime = _detect_mime(image_bytes)
    b64 = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _glm_recognize(image_bytes: bytes) -> dict[str, Any]:
    if not settings.GLM_API_KEY:
        raise OCRError("GLM_API_KEY 未配置, 请在 .env 中填写")

    client = OpenAI(api_key=settings.GLM_API_KEY, base_url=settings.GLM_BASE_URL)
    data_url = _build_data_url(image_bytes)

    try:
        resp = client.chat.completions.create(
            model=settings.GLM_OCR_MODEL,
            messages=[
                {"role": "system", "content": _OCR_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_url}},
                        {"type": "text", "text": _OCR_USER_PROMPT},
                    ],
                },
            ],
            extra_body={
                "thinking": {"type": "enabled" if settings.GLM_OCR_THINKING else "disabled"},
            },
            temperature=0.0,
        )
    except Exception as e:
        raise OCRError(f"GLM OCR 调用失败: {e}") from e

    content = (resp.choices[0].message.content or "").strip()
    latex = _strip_latex(content)

    if not latex or latex.upper() == "[EMPTY]":
        raise OCRError("未识别到公式")

    return {
        "latex": latex,
        "model": settings.GLM_OCR_MODEL,
        "provider": "glm",
    }


# ============================================================
#  Qwen3.6-Plus (阿里百炼) 实现
# ============================================================

def _qwen_recognize(image_bytes: bytes) -> dict[str, Any]:
    if not settings.QWEN_API_KEY:
        raise OCRError("QWEN_API_KEY 未配置, 请在 .env 中填写 (DashScope API Key)")

    client = OpenAI(api_key=settings.QWEN_API_KEY, base_url=settings.QWEN_BASE_URL)
    data_url = _build_data_url(image_bytes)

    # Qwen3.6 系列默认开启深度思考, 通过 extra_body.enable_thinking 显式控制
    extra_body: dict[str, Any] = {"enable_thinking": bool(settings.QWEN_OCR_THINKING)}

    try:
        resp = client.chat.completions.create(
            model=settings.QWEN_OCR_MODEL,
            messages=[
                {"role": "system", "content": _OCR_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_url}},
                        {"type": "text", "text": _OCR_USER_PROMPT},
                    ],
                },
            ],
            extra_body=extra_body,
            temperature=0.0,
        )
    except Exception as e:
        raise OCRError(f"Qwen OCR 调用失败: {e}") from e

    content = (resp.choices[0].message.content or "").strip()
    latex = _strip_latex(content)

    if not latex or latex.upper() == "[EMPTY]":
        raise OCRError("未识别到公式")

    return {
        "latex": latex,
        "model": settings.QWEN_OCR_MODEL,
        "provider": "qwen",
    }


# ============================================================
#  SimpleTex 实现
# ============================================================

_SIMPLETEX_CHARS = string.ascii_letters + string.digits


def _simpletex_random_str(n: int = 16) -> str:
    return "".join(random.choice(_SIMPLETEX_CHARS) for _ in range(n))


def _simpletex_sign(data: dict[str, Any], app_id: str, secret: str) -> dict[str, str]:
    """按 SimpleTex APP 鉴权规范对 data 进行 MD5 签名, 返回完整 header。"""
    header: dict[str, str] = {
        "timestamp": str(int(datetime.datetime.now().timestamp())),
        "random-str": _simpletex_random_str(16),
        "app-id": app_id,
    }
    # 合并 data 字段与 header 中的 timestamp/random-str/app-id, 按 key 升序排序
    merged_keys = sorted(set(list(data.keys()) + list(header.keys())))
    parts: list[str] = []
    for key in merged_keys:
        value = header[key] if key in header else data[key]
        parts.append(f"{key}={value}")
    pre_sign = "&".join(parts) + f"&secret={secret}"
    header["sign"] = hashlib.md5(pre_sign.encode("utf-8")).hexdigest()
    return header


def _simpletex_build_auth(data: dict[str, Any]) -> dict[str, str]:
    """根据已配置的凭据生成鉴权 header。APP 鉴权优先, 其次 UAT。"""
    if settings.SIMPLETEX_APP_ID and settings.SIMPLETEX_APP_SECRET:
        return _simpletex_sign(
            data, settings.SIMPLETEX_APP_ID, settings.SIMPLETEX_APP_SECRET
        )
    if settings.SIMPLETEX_UAT:
        return {"token": settings.SIMPLETEX_UAT}
    raise OCRError(
        "SimpleTex 未配置鉴权信息: 请在 .env 中设置 "
        "SIMPLETEX_APP_ID + SIMPLETEX_APP_SECRET, 或 SIMPLETEX_UAT"
    )


def _simpletex_extract_latex(res: Any) -> str | None:
    """SimpleTex 不同接口的返回格式略有差异, 尽量兼容地提取 LaTeX 字符串。"""
    if not isinstance(res, dict):
        return None
    # 单图: res.latex
    latex = res.get("latex")
    if isinstance(latex, str) and latex.strip():
        return latex
    # 通用 OCR: res.info
    info = res.get("info")
    if isinstance(info, str) and info.strip():
        return info
    # 批量: res.success_res[文件名].latex —— 取第一个
    success_res = res.get("success_res")
    if isinstance(success_res, dict) and success_res:
        first = next(iter(success_res.values()))
        if isinstance(first, dict):
            v = first.get("latex") or first.get("info")
            if isinstance(v, str) and v.strip():
                return v
    return None


def _simpletex_recognize(image_bytes: bytes) -> dict[str, Any]:
    url = settings.SIMPLETEX_API_URL
    if not url:
        raise OCRError("SIMPLETEX_API_URL 未配置")

    data: dict[str, Any] = {}  # 公式 OCR 接口无额外表单参数
    headers = _simpletex_build_auth(data)

    mime = _detect_mime(image_bytes)
    ext = mime.split("/")[-1] or "png"
    files = {"file": (f"image.{ext}", image_bytes, mime)}

    try:
        resp = requests.post(url, files=files, data=data, headers=headers, timeout=60)
    except requests.RequestException as e:
        raise OCRError(f"SimpleTex 网络请求失败: {e}") from e

    try:
        result = resp.json()
    except ValueError as e:
        raise OCRError(
            f"SimpleTex 返回非 JSON 内容 (HTTP {resp.status_code}): {resp.text[:200]}"
        ) from e

    if not result.get("status"):
        res = result.get("res") or {}
        err = (
            res.get("err_info")
            or res.get("message")
            or result.get("message")
            or result.get("err_info")
            or f"HTTP {resp.status_code}"
        )
        raise OCRError(f"SimpleTex 识别失败: {err}")

    res = result.get("res") or {}
    raw_latex = _simpletex_extract_latex(res)
    if not raw_latex:
        raise OCRError("SimpleTex 未返回有效的 LaTeX 结果")

    latex = _strip_latex(raw_latex)
    if not latex or latex.upper() == "[EMPTY]":
        raise OCRError("未识别到公式")

    out: dict[str, Any] = {
        "latex": latex,
        "model": "simpletex-latex-ocr",
        "provider": "simpletex",
    }
    conf = res.get("conf")
    if isinstance(conf, (int, float)):
        out["conf"] = conf
    return out


# ============================================================
#  SimpleTex 通用图片识别 (含旋转矫正)
# ============================================================

def _valid_wrapper_json(raw: str) -> str | None:
    """校验 wrapper 是否为长度为 2 的字符串数组, 合法时原样回传, 否则丢弃。"""
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if (
        isinstance(parsed, list)
        and len(parsed) == 2
        and all(isinstance(x, str) for x in parsed)
    ):
        return raw
    return None


def _simpletex_general_recognize(image_bytes: bytes) -> dict[str, Any]:
    url = settings.SIMPLETEX_GENERAL_API_URL
    if not url:
        raise OCRError("SIMPLETEX_GENERAL_API_URL 未配置")

    rec_mode = (settings.SIMPLETEX_REC_MODE or "auto").lower()
    if rec_mode not in ("auto", "document", "formula"):
        raise OCRError(
            f"SIMPLETEX_REC_MODE 非法: {settings.SIMPLETEX_REC_MODE!r} (auto/document/formula)"
        )

    # SimpleTex 文档示例采用 'True' / 'false' 字符串形式 (区分大小写不敏感, 但需要参与签名)
    data: dict[str, Any] = {
        "rec_mode": rec_mode,
        "enable_img_rot": "true" if settings.SIMPLETEX_ENABLE_IMG_ROT else "false",
    }
    inline_w = _valid_wrapper_json(settings.SIMPLETEX_INLINE_FORMULA_WRAPPER)
    if inline_w:
        data["inline_formula_wrapper"] = inline_w
    iso_w = _valid_wrapper_json(settings.SIMPLETEX_ISOLATED_FORMULA_WRAPPER)
    if iso_w:
        data["isolated_formula_wrapper"] = iso_w

    headers = _simpletex_build_auth(data)

    mime = _detect_mime(image_bytes)
    ext = mime.split("/")[-1] or "png"
    files = {"file": (f"image.{ext}", image_bytes, mime)}

    try:
        resp = requests.post(url, files=files, data=data, headers=headers, timeout=90)
    except requests.RequestException as e:
        raise OCRError(f"SimpleTex 通用 OCR 网络请求失败: {e}") from e

    try:
        result = resp.json()
    except ValueError as e:
        raise OCRError(
            f"SimpleTex 通用 OCR 返回非 JSON 内容 (HTTP {resp.status_code}): "
            f"{resp.text[:200]}"
        ) from e

    if not result.get("status"):
        res = result.get("res") or {}
        err = (
            res.get("err_info")
            or res.get("message")
            or result.get("message")
            or result.get("err_info")
            or f"HTTP {resp.status_code}"
        )
        raise OCRError(f"SimpleTex 通用 OCR 失败: {err}")

    res = result.get("res") or {}
    raw_text = _simpletex_extract_latex(res)
    if not raw_text:
        raise OCRError("SimpleTex 通用 OCR 未返回有效结果")

    # rec_mode=formula 时是纯 LaTeX, 与公式接口一致需要 _strip_latex 去 $/code fence
    # rec_mode=auto/document 时是 markdown, 不能裁切 $, 否则会破坏行内公式语法
    if rec_mode == "formula":
        text = _strip_latex(raw_text)
    else:
        text = raw_text.strip()

    if not text or text.upper() == "[EMPTY]":
        raise OCRError("未识别到内容")

    out: dict[str, Any] = {
        "latex": text,
        "model": "simpletex-general-ocr",
        "provider": "simpletex_general",
        "rec_mode": rec_mode,
        "img_rot_enabled": bool(settings.SIMPLETEX_ENABLE_IMG_ROT),
    }
    return out


# ============================================================
#  统一入口
# ============================================================

def recognize_formula(image_bytes: bytes) -> dict[str, Any]:
    """识别图片中的数学公式, 根据 OCR_PROVIDER 派发到具体后端。"""
    if not image_bytes:
        raise OCRError("空图片")

    provider = (settings.OCR_PROVIDER or "glm").lower()
    if provider == "simpletex":
        return _simpletex_recognize(image_bytes)
    if provider == "simpletex_general":
        return _simpletex_general_recognize(image_bytes)
    if provider == "qwen":
        return _qwen_recognize(image_bytes)
    if provider == "glm":
        return _glm_recognize(image_bytes)
    raise OCRError(
        f"未知的 OCR_PROVIDER: {settings.OCR_PROVIDER!r} "
        "(可选: glm / qwen / simpletex / simpletex_general)"
    )
