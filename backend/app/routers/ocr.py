"""OCR 路由 - POST /api/ocr"""
from fastapi import APIRouter, File, HTTPException, UploadFile

from ..services.ocr import OCRError, recognize_formula

router = APIRouter(prefix="/api", tags=["ocr"])

MAX_IMAGE_SIZE = 8 * 1024 * 1024  # 8 MB


@router.post("/ocr")
async def ocr_endpoint(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="仅支持图片文件")

    image_bytes = await file.read()
    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="图片过大 (最大 8 MB)")
    if not image_bytes:
        raise HTTPException(status_code=400, detail="空文件")

    try:
        result = recognize_formula(image_bytes)
    except OCRError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR 服务异常: {e}") from e

    return result
