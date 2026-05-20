"""集中读取环境变量配置。"""
import os
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes", "on")


class Settings:
    # ---------- DeepSeek (对话) ----------
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
    DEEPSEEK_THINKING: bool = _bool("DEEPSEEK_THINKING", True)

    # ---------- OCR 提供商 ----------
    # 可选: "glm" / "simpletex"
    OCR_PROVIDER: str = os.getenv("OCR_PROVIDER", "glm").strip().lower()

    # ---------- GLM-4.6V (OCR) ----------
    GLM_API_KEY: str = os.getenv("GLM_API_KEY", "")
    GLM_BASE_URL: str = os.getenv("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
    GLM_OCR_MODEL: str = os.getenv("GLM_OCR_MODEL", "glm-4.6v-flash")
    GLM_OCR_THINKING: bool = _bool("GLM_OCR_THINKING", False)

    # ---------- Qwen3.6-Plus (阿里百炼 · OCR) ----------
    QWEN_API_KEY: str = os.getenv("QWEN_API_KEY", "")
    QWEN_BASE_URL: str = os.getenv(
        "QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    QWEN_OCR_MODEL: str = os.getenv("QWEN_OCR_MODEL", "qwen3.6-plus")
    QWEN_OCR_THINKING: bool = _bool("QWEN_OCR_THINKING", False)

    # ---------- SimpleTex (OCR) ----------
    SIMPLETEX_APP_ID: str = os.getenv("SIMPLETEX_APP_ID", "")
    SIMPLETEX_APP_SECRET: str = os.getenv("SIMPLETEX_APP_SECRET", "")
    SIMPLETEX_UAT: str = os.getenv("SIMPLETEX_UAT", "")
    SIMPLETEX_API_URL: str = os.getenv(
        "SIMPLETEX_API_URL", "https://server.simpletex.cn/api/latex_ocr"
    )
    # ---------- SimpleTex 通用图片识别 ----------
    SIMPLETEX_GENERAL_API_URL: str = os.getenv(
        "SIMPLETEX_GENERAL_API_URL", "https://server.simpletex.cn/api/simpletex_ocr"
    )
    # 识别模式: auto / document / formula
    SIMPLETEX_REC_MODE: str = os.getenv("SIMPLETEX_REC_MODE", "auto").strip().lower()
    # 是否自动矫正 0/90/180/270 度旋转
    SIMPLETEX_ENABLE_IMG_ROT: bool = _bool("SIMPLETEX_ENABLE_IMG_ROT", True)
    # 公式包裹符号 (JSON 数组字符串, 例如 ["$","$"])
    SIMPLETEX_INLINE_FORMULA_WRAPPER: str = os.getenv(
        "SIMPLETEX_INLINE_FORMULA_WRAPPER", ""
    )
    SIMPLETEX_ISOLATED_FORMULA_WRAPPER: str = os.getenv(
        "SIMPLETEX_ISOLATED_FORMULA_WRAPPER", ""
    )

    # ---------- 服务 ----------
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    # development / production
    # production 时静态资源会带 immutable 长缓存; index.html 始终不缓存
    APP_ENV: str = os.getenv("APP_ENV", "development").strip().lower()
    # 逗号分隔: "https://my.domain,http://localhost:3000"; 留空 / "*" 表示允许所有
    CORS_ALLOW_ORIGINS: str = os.getenv("CORS_ALLOW_ORIGINS", "*")

    @property
    def is_production(self) -> bool:
        return self.APP_ENV in ("production", "prod")

    @property
    def cors_origins_list(self) -> list[str]:
        raw = (self.CORS_ALLOW_ORIGINS or "").strip()
        if not raw or raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


settings = Settings()
