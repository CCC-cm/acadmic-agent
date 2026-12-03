# -*- coding: utf-8 -*-
"""鉴权服务测试：登录、令牌、账号增删与停用。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.service import auth_service


def test_login_success():
    result = auth_service.login("student", "123456")
    assert result is not None
    assert result["role"] == "student"
    assert result["token"]


def test_login_wrong_password():
    assert auth_service.login("student", "wrong") is None


def test_token_verify_and_logout():
    result = auth_service.login("admin", "admin123")
    token = result["token"]
    assert auth_service.verify(token)["role"] == "admin"
    auth_service.logout(token)
    assert auth_service.verify(token) is None


def test_account_create_toggle_delete():
    name = "test_user_tmp"
    try:
        auth_service.create_account(name, "pwd123", "测试用户", role="student")
        accounts = {a["username"]: a for a in auth_service.list_accounts()}
        assert name in accounts
        assert accounts[name]["enabled"] is True

        assert auth_service.set_enabled(name, False) is True
        accounts = {a["username"]: a for a in auth_service.list_accounts()}
        assert accounts[name]["enabled"] is False

        assert auth_service.delete_account(name) is True
        accounts = {a["username"]: a for a in auth_service.list_accounts()}
        assert name not in accounts
    finally:
        auth_service.delete_account(name)


def test_builtin_admin_protected():
    try:
        auth_service.delete_account("admin")
        assert False, "内置 admin 应禁止删除"
    except ValueError:
        pass


if __name__ == "__main__":
    test_login_success()
    test_login_wrong_password()
    test_token_verify_and_logout()
    test_account_create_toggle_delete()
    test_builtin_admin_protected()
    print("test_auth 全部通过")
