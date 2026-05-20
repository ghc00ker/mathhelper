"""FastAPI 入口 - 同时托管前端静态文件。"""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db
from .config import settings
from .routers import chat as chat_router
from .routers import conversations as conversations_router
from .routers import ocr as ocr_router

app = FastAPI(title="AI MathHelper", version="0.1.0")

# CORS: 默认 "*", 生产环境建议在 .env 中配 CORS_ALLOW_ORIGINS="https://your.domain"
_cors_origins = settings.cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    # 当 origins 含通配 "*" 时, allow_credentials 需为 False (CORS 规范限制)
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _init_db() -> None:
    db.init_db()


app.include_router(ocr_router.router)
app.include_router(chat_router.router)
app.include_router(conversations_router.router)


@app.get("/api/health")
def health():
    simpletex_configured = bool(
        (settings.SIMPLETEX_APP_ID and settings.SIMPLETEX_APP_SECRET)
        or settings.SIMPLETEX_UAT
    )
    if settings.OCR_PROVIDER == "simpletex":
        ocr_configured = simpletex_configured
        ocr_model = settings.SIMPLETEX_API_URL
    elif settings.OCR_PROVIDER == "simpletex_general":
        ocr_configured = simpletex_configured
        ocr_model = (
            f"{settings.SIMPLETEX_GENERAL_API_URL} "
            f"(rec_mode={settings.SIMPLETEX_REC_MODE}, "
            f"img_rot={'on' if settings.SIMPLETEX_ENABLE_IMG_ROT else 'off'})"
        )
    elif settings.OCR_PROVIDER == "qwen":
        ocr_configured = bool(settings.QWEN_API_KEY)
        ocr_model = settings.QWEN_OCR_MODEL
    else:
        ocr_configured = bool(settings.GLM_API_KEY)
        ocr_model = settings.GLM_OCR_MODEL
    return {
        "ok": True,
        "deepseek_configured": bool(settings.DEEPSEEK_API_KEY),
        "deepseek_model": settings.DEEPSEEK_MODEL,
        "ocr_provider": settings.OCR_PROVIDER,
        "ocr_configured": ocr_configured,
        "ocr_model": ocr_model,
        # 兼容旧字段
        "glm_configured": bool(settings.GLM_API_KEY),
        "glm_ocr_model": settings.GLM_OCR_MODEL,
        "qwen_configured": bool(settings.QWEN_API_KEY),
        "qwen_ocr_model": settings.QWEN_OCR_MODEL,
        "simpletex_configured": simpletex_configured,
    }


# ---------------- 静态前端托管 ----------------
FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

_NO_CACHE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}

# 生产环境: vendor 资源给长缓存; index.html / app.js / style.css 走短缓存
_PROD_VENDOR_CACHE = {
    "Cache-Control": "public, max-age=2592000, immutable",  # 30 天
}
_PROD_APP_CACHE = {
    "Cache-Control": "public, max-age=300",  # 5 分钟; HTML 改完用户最多等 5 分钟
}

if FRONTEND_DIR.exists():
    @app.middleware("http")
    async def _static_cache_headers(request: Request, call_next):
        response: Response = await call_next(request)
        path = request.url.path
        if not (path == "/" or path.startswith("/assets/")):
            return response

        if settings.is_production:
            if path.startswith("/assets/vendor/"):
                headers = _PROD_VENDOR_CACHE
            elif path == "/":
                # index.html 永远不缓存, 避免新版资源引用对不上
                headers = _NO_CACHE_HEADERS
            else:
                headers = _PROD_APP_CACHE
        else:
            # 开发: 全部不缓存
            headers = _NO_CACHE_HEADERS
        for k, v in headers.items():
            response.headers[k] = v
        return response

    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIR)),
        name="assets",
    )

    @app.get("/")
    def serve_index():
        index = FRONTEND_DIR / "index.html"
        if index.exists():
            return FileResponse(str(index), headers=_NO_CACHE_HEADERS)
        return {"message": "frontend/index.html not found"}
