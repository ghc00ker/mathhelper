"""对话持久化路由 - /api/conversations"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import db

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class CreateBody(BaseModel):
    title: str = Field(default="新对话", max_length=120)


class RenameBody(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


@router.get("")
def list_all():
    return {"items": db.list_conversations()}


@router.post("")
def create(body: CreateBody | None = None):
    title = (body.title if body else "新对话") or "新对话"
    return db.create_conversation(title=title)


@router.get("/{cid}")
def get_one(cid: str):
    conv = db.get_conversation(cid)
    if not conv:
        raise HTTPException(status_code=404, detail="对话不存在")
    return conv


@router.patch("/{cid}")
def rename(cid: str, body: RenameBody):
    if not db.rename_conversation(cid, body.title.strip()):
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"ok": True}


@router.delete("/{cid}")
def delete(cid: str):
    if not db.delete_conversation(cid):
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"ok": True}
