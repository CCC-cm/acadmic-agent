# -*- coding: utf-8 -*-
"""提示词管理控制器：/api/prompts（仅管理员）。"""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from src.models.dto import PromptSaveRequest
from src.service import prompt_service
from src.service.auth_deps import get_admin

router = APIRouter(prefix="/api/prompts", tags=["prompts"])


@router.get("")
def list_prompts(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return {"items": prompt_service.list_prompts()}


@router.get("/{task_id}")
def get_prompt(task_id: str, _: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    record = prompt_service.get_prompt(task_id)
    if record is None:
        raise HTTPException(status_code=404, detail="提示词任务不存在。")
    return record


@router.post("")
def save_prompt(
    req: PromptSaveRequest, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    if not req.title.strip() or not req.content.strip():
        raise HTTPException(status_code=400, detail="标题与内容不能为空。")
    record = prompt_service.save_prompt(
        title=req.title.strip(),
        content=req.content,
        task_id=req.task_id,
        summary=req.summary or "",
        tags=req.tags,
    )
    if record is None:
        raise HTTPException(status_code=500, detail="保存失败。")
    return record


@router.delete("/{task_id}")
def delete_prompt(
    task_id: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, str]:
    if not prompt_service.delete_prompt(task_id):
        raise HTTPException(status_code=404, detail="提示词任务不存在。")
    return {"status": "ok"}
