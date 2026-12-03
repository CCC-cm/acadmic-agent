# -*- coding: utf-8 -*-
"""B8 只读教务查询测试：鉴权、脱敏、查无记录与格式校验。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.service import edu_query_service as svc

STUDENT = {"username": "student", "role": "student", "student_no": "20240101"}
ADMIN = {"username": "admin", "role": "admin", "student_no": ""}
UNBOUND = {"username": "guest", "role": "student", "student_no": ""}


def test_masking():
    assert svc.mask_name("张三") == "张*"
    assert svc.mask_id_card("511002200601011234").endswith("1234")
    assert "*" in svc.mask_id_card("511002200601011234")
    assert svc.mask_student_no("20240101").startswith("20")
    assert "*" in svc.mask_student_no("20240101")


def test_student_self_query_found_and_masked():
    result = svc.query("20240101", "all", STUDENT)
    assert result["found"] is True
    status = result["record"]["status"]
    assert status["student_no"] != "20240101"
    assert "*" in status["name"]
    assert status["id_card"] if "id_card" in status else True
    # 身份证号不得出现在返回结构中
    assert "id_card" not in status
    assert result["record"]["grades"]["courses"]


def test_student_cross_query_forbidden():
    try:
        svc.query("20240102", "all", STUDENT)
        assert False, "学生查询他人学号应被拒绝"
    except svc.EduPermissionError as exc:
        assert exc.status == 403


def test_student_unbound_forbidden():
    try:
        svc.query("20240101", "all", UNBOUND)
        assert False, "未绑定学号的学生账号应被拒绝"
    except svc.EduPermissionError as exc:
        assert exc.status == 403


def test_admin_query_any():
    result = svc.query("20240102", "status", ADMIN)
    assert result["found"] is True
    assert "grades" not in result["record"]
    assert result["record"]["status"]["major"] == "软件工程"


def test_not_found():
    try:
        svc.query("20999999", "all", ADMIN)
        assert False, "不存在的学号应返回 404"
    except svc.EduNotFound as exc:
        assert exc.status == 404


def test_invalid_format():
    try:
        svc.query("abc123", "all", ADMIN)
        assert False, "非法学号格式应返回 400"
    except svc.EduQueryError as exc:
        assert exc.status == 400


if __name__ == "__main__":
    test_masking()
    test_student_self_query_found_and_masked()
    test_student_cross_query_forbidden()
    test_student_unbound_forbidden()
    test_admin_query_any()
    test_not_found()
    test_invalid_format()
    print("test_edu_query 全部通过")
