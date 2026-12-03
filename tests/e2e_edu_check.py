# -*- coding: utf-8 -*-
"""B8 端到端冒烟：TestClient 走完整鉴权与查询链路。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from src.application import create_app

client = TestClient(create_app())


def login(username: str, password: str) -> str:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def bearer(token: str) -> dict:
    return {"Authorization": "Bearer " + token}


# 学生本人查询
stu = login("student", "123456")
r = client.post("/api/edu/record", json={"student_no": "20240101", "record_type": "all"}, headers=bearer(stu))
assert r.status_code == 200, r.text
body = r.json()
assert body["found"] and "status" in body["record"] and "grades" in body["record"]
assert body["record"]["status"]["student_no"] != "20240101"
print("学生本人查询 200，脱敏学号：", body["record"]["status"]["student_no"])

# 学生越权查他人
r = client.post("/api/edu/record", json={"student_no": "20240102"}, headers=bearer(stu))
assert r.status_code == 403, r.text
print("学生越权查询 403：", r.json()["detail"])

# 管理员查任意
adm = login("admin", "admin123")
r = client.post("/api/edu/record", json={"student_no": "20240102", "record_type": "status"}, headers=bearer(adm))
assert r.status_code == 200, r.text
print("管理员查询 200，专业：", r.json()["record"]["status"]["major"])

# 查无此学号
r = client.post("/api/edu/record", json={"student_no": "20999999"}, headers=bearer(adm))
assert r.status_code == 404, r.text
print("查无记录 404：", r.json()["detail"])

# 未登录
r = client.post("/api/edu/record", json={"student_no": "20240101"})
assert r.status_code == 401, r.text
print("未登录 401：", r.json()["detail"])

print("e2e_edu_check 全部通过")
