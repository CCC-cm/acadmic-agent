# -*- coding: utf-8 -*-
"""鉴权 FastAPI 依赖：当前用户、管理员校验。"""

from typing import Dict, Optional

from fastapi import Depends, Header, HTTPException

from src.service.auth_service import verify


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, str]:
    """解析当前登录用户；未登录抛 401。"""
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    user = verify(token)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录或登录已过期。")
    return user


def get_admin(user: Dict[str, str] = Depends(get_current_user)) -> Dict[str, str]:
    """要求管理员；非管理员抛 403。"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可访问后台。")
    return user
