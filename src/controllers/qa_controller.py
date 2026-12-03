# -*- coding: utf-8 -*-
"""问答控制器：/api/ask 接口（登录用户或匿名访客均可问答）。"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException

from src.models.dto import AskRequest
from src.agents.qa_service import answer
from src.service.auth_service import verify

router = APIRouter(prefix="/api", tags=["qa"])


def _current_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    return verify(token) or {
        "username": "anonymous",
        "role": "guest",
        "display_name": "访客",
    }


@router.post("/ask")
def ask(req: AskRequest, user: Dict[str, str] = Depends(_current_user)) -> Dict[str, Any]:
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="请输入问题。")
    result = answer(question, session_id=req.session_id)
    return {
        "guide": result["guide"],
        "citations": result["citations"],
        "hits": result["hits"],
        "verified": result["verified"],
        "session_id": result["session_id"],
        "link_type": result["link_type"],
        "service_status": result.get("service_status", "ok"),
        "user": user["display_name"],
    }
