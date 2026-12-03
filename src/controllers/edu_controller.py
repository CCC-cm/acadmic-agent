# -*- coding: utf-8 -*-
"""只读教务查询控制器：/api/edu（登录用户；学生仅本人，管理员任意）。"""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from src.models.dto import EduQueryRequest
from src.service import edu_query_service
from src.service.auth_deps import get_current_user

router = APIRouter(prefix="/api/edu", tags=["edu"])


@router.post("/record")
def query_record(
    req: EduQueryRequest,
    user: Dict[str, str] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return edu_query_service.query(
            student_no=req.student_no,
            record_type=req.record_type,
            current_user=user,
        )
    except edu_query_service.EduQueryError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
