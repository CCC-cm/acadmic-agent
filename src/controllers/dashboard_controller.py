# -*- coding: utf-8 -*-
"""后台看板控制器：/api/dashboard（仅管理员）。"""

import csv
import io
from typing import Any, Dict

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response

from src.service import dashboard_service
from src.service.auth_deps import get_admin

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/evaluation")
def evaluation(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return dashboard_service.get_latest_evaluation()


@router.get("/sessions")
def sessions(
    limit: int = 50, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    return {"items": dashboard_service.list_sessions(limit=limit)}


@router.get("/sessions/{session_id}")
def session_detail(
    session_id: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    record = dashboard_service.get_session_detail(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="会话记录不存在。")
    return record


@router.get("/knowledge")
def knowledge(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return dashboard_service.knowledge_overview()


@router.get("/system")
def system_status(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return dashboard_service.system_status()


@router.get("/knowledge/documents")
def knowledge_documents(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return {"items": dashboard_service.knowledge_documents()}


@router.get("/knowledge/documents/{source_file}/chunks")
def knowledge_chunks(
    source_file: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    return {"items": dashboard_service.knowledge_chunks_of_doc(source_file)}


@router.get("/knowledge/search")
def knowledge_search(
    q: str, top_k: int = 5, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    return {"items": dashboard_service.search_knowledge(q, top_k=top_k)}


@router.get("/knowledge/categories")
def knowledge_categories(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return {"items": dashboard_service.list_categories()}


@router.post("/knowledge/documents/upload")
async def upload_knowledge_document(
    file: UploadFile = File(...),
    category: str = Form(...),
    _: Dict[str, str] = Depends(get_admin),
) -> Dict[str, Any]:
    content = await file.read()
    try:
        return dashboard_service.upload_policy_file(
            filename=file.filename or "未命名文件",
            content=content,
            category=category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sessions/{session_id}/messages")
def session_messages(
    session_id: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    return {"items": dashboard_service.session_messages(session_id)}


@router.get("/evaluation/export")
def export_evaluation(
    format: str = "json", _: Dict[str, str] = Depends(get_admin)
) -> Response:
    """导出最近一次评估结果：JSON 全量或 CSV 逐条固定 RAG 结果。"""
    data = dashboard_service.get_latest_evaluation()
    if format == "csv":
        rows = data.get("fixed_rag_results", [])
        headers = [
            "id", "question", "expect_coverage", "expect_status",
            "actual_coverage", "actual_status", "doc_hit", "citation_ok",
            "field_valid", "reject_ok", "citation_count", "step_count",
            "elapsed_seconds", "answer_summary",
        ]
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
        return Response(
            content=buf.getvalue().encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=evaluation.csv"},
        )
    return JSONResponse(
        content=data,
        headers={"Content-Disposition": "attachment; filename=evaluation.json"},
    )
