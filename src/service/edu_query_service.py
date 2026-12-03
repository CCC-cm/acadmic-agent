# -*- coding: utf-8 -*-
"""B8 只读教务查询：按学号查学籍/成绩。学生只查本人，管理员可查任意；敏感信息脱敏，超时异常结构化返回。"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FILE = PROJECT_ROOT / "data" / "edu_records.json"
LOG_FILE = PROJECT_ROOT / "outputs" / "edu_query_log.jsonl"

from src import config

QUERY_TIMEOUT_SECONDS = config.edu_query_config()["timeout_seconds"]
RECORD_TYPES = ("status", "grades", "all")
_NO_PATTERN = re.compile(r"^\d{8,12}$")


class EduQueryError(Exception):
    """教务查询基础异常，携带 HTTP 状态码。"""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class EduPermissionError(EduQueryError):
    def __init__(self, detail: str):
        super().__init__(403, detail)


class EduNotFound(EduQueryError):
    def __init__(self, detail: str = "未查询到该学号的学籍记录。"):
        super().__init__(404, detail)


class EduSourceTimeout(EduQueryError):
    def __init__(self):
        super().__init__(504, "教务系统响应超时，请稍后再试。")


class EduSourceError(EduQueryError):
    def __init__(self, detail: str = "教务系统暂不可用，请稍后再试。"):
        super().__init__(503, detail)


# ---- 脱敏工具 ----

def mask_name(name: str) -> str:
    if not name:
        return ""
    if len(name) == 1:
        return name
    return name[0] + "*" * (len(name) - 1)


def mask_id_card(id_card: str) -> str:
    if not id_card:
        return ""
    if len(id_card) <= 10:
        return id_card[:2] + "*" * (len(id_card) - 2)
    return id_card[:6] + "*" * (len(id_card) - 10) + id_card[-4:]


def mask_student_no(student_no: str) -> str:
    if not student_no:
        return ""
    if len(student_no) <= 4:
        return "*" * len(student_no)
    return student_no[:2] + "*" * (len(student_no) - 4) + student_no[-2:]


# ---- 数据源（只读） ----

def _read_source() -> List[Dict[str, Any]]:
    try:
        payload = json.loads(SOURCE_FILE.read_text(encoding="utf-8"))
        return payload.get("records", [])
    except FileNotFoundError as exc:
        raise EduSourceError("教务数据文件缺失。") from exc
    except json.JSONDecodeError as exc:
        raise EduSourceError("教务数据解析失败。") from exc


def _fetch_record(student_no: str) -> Optional[Dict[str, Any]]:
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_read_source)
        try:
            records = future.result(timeout=QUERY_TIMEOUT_SECONDS)
        except FutureTimeout as exc:
            raise EduSourceTimeout() from exc
    for rec in records:
        if rec.get("student_no") == student_no:
            return rec
    return None


def _mask_status(rec: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "student_no": mask_student_no(rec.get("student_no", "")),
        "name": mask_name(rec.get("name", "")),
        "gender": rec.get("gender", ""),
        "grade": rec.get("grade", ""),
        "college": rec.get("college", ""),
        "major": rec.get("major", ""),
        "status": rec.get("status", ""),
        "gpa": rec.get("gpa"),
        "total_credits": rec.get("total_credits"),
    }


def _mask_grades(rec: Dict[str, Any]) -> Dict[str, Any]:
    courses = [
        {
            "name": c.get("name", ""),
            "credit": c.get("credit"),
            "score": c.get("score"),
            "grade_point": c.get("grade_point"),
        }
        for c in rec.get("courses", [])
    ]
    return {"courses": courses, "gpa": rec.get("gpa"), "total_credits": rec.get("total_credits")}


def _audit(entry: Dict[str, Any]) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry["timestamp"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def query(
    student_no: str,
    record_type: str,
    current_user: Dict[str, str],
) -> Dict[str, Any]:
    """执行只读查询；鉴权失败 / 查无记录 / 数据源异常时抛 EduQueryError。"""
    started = time.perf_counter()
    student_no = (student_no or "").strip()
    record_type = (record_type or "all").strip().lower()

    if not _NO_PATTERN.match(student_no):
        raise EduQueryError(400, "学号格式不正确，应为 8—12 位数字。")
    if record_type not in RECORD_TYPES:
        raise EduQueryError(400, "查询类型只能是 status、grades 或 all。")

    username = current_user.get("username", "")
    role = current_user.get("role", "")
    own_no = current_user.get("student_no", "") or ""

    # 权限校验：管理员可查任意；学生仅可查本人；未绑定学号的学生账号拒绝。
    if role != "admin":
        if not own_no:
            raise EduPermissionError("当前账号未绑定学号，无法自助查询，请联系教务窗口。")
        if student_no != own_no:
            raise EduPermissionError("越权查询：仅可查询本人的学籍与成绩信息。")

    try:
        rec = _fetch_record(student_no)
    except EduQueryError:
        _audit({
            "username": username, "role": role,
            "requested_no": mask_student_no(student_no),
            "record_type": record_type, "result": "source_error",
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        })
        raise

    if rec is None:
        _audit({
            "username": username, "role": role,
            "requested_no": mask_student_no(student_no),
            "record_type": record_type, "result": "not_found",
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        })
        raise EduNotFound()

    record: Dict[str, Any] = {}
    if record_type in ("status", "all"):
        record["status"] = _mask_status(rec)
    if record_type in ("grades", "all"):
        record["grades"] = _mask_grades(rec)

    _audit({
        "username": username, "role": role,
        "requested_no": mask_student_no(student_no),
        "record_type": record_type, "result": "found",
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    })

    return {
        "found": True,
        "record_type": record_type,
        "record": record,
        "coverage": "covered",
        "final_status": "answered",
    }
