# -*- coding: utf-8 -*-
"""本地账号与鉴权服务，演示用。"""

import json
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ACCOUNTS_FILE = PROJECT_ROOT / "data" / "accounts.json"

_SESSIONS: Dict[str, Dict[str, str]] = {}
_TOKEN_TTL_SECONDS = 8 * 3600

_DEFAULT_ACCOUNTS: List[Dict[str, Any]] = [
    {
        "username": "admin",
        "password": "admin123",
        "role": "admin",
        "display_name": "系统管理员",
        "enabled": True,
    },
    {
        "username": "student",
        "password": "123456",
        "role": "student",
        "display_name": "学生用户",
        "enabled": True,
    },
]


def _load_accounts() -> List[Dict[str, Any]]:
    if not ACCOUNTS_FILE.exists():
        ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        ACCOUNTS_FILE.write_text(
            json.dumps(_DEFAULT_ACCOUNTS, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return list(_DEFAULT_ACCOUNTS)
    try:
        return json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return list(_DEFAULT_ACCOUNTS)


def _save_accounts(accounts: List[Dict[str, Any]]) -> None:
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ACCOUNTS_FILE.write_text(
        json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _find(accounts: List[Dict[str, Any]], username: str) -> Optional[Dict[str, Any]]:
    for acc in accounts:
        if acc["username"] == username:
            return acc
    return None


def _issue_token(account: Dict[str, Any]) -> Dict[str, str]:
    """按账号信息签发会话令牌，返回令牌与身份信息。"""
    token = secrets.token_urlsafe(24)
    session = {
        "username": account["username"],
        "role": account["role"],
        "display_name": account["display_name"],
        "student_no": account.get("student_no", ""),
        "issued_at": str(time.time()),
    }
    _SESSIONS[token] = session
    return {"token": token, **session}


def login(username: str, password: str) -> Optional[Dict[str, str]]:
    """校验账号，成功返回令牌与身份信息；失败返回 None。"""
    accounts = _load_accounts()
    account = _find(accounts, username)
    if (
        not account
        or not account.get("enabled", True)
        or account["password"] != password
    ):
        return None
    return _issue_token(account)


def session_for_username(username: str) -> Optional[Dict[str, str]]:
    """人脸登录复用：按已绑定账号签发会话；账号不存在或已停用返回 None。"""
    accounts = _load_accounts()
    account = _find(accounts, username)
    if not account or not account.get("enabled", True):
        return None
    return _issue_token(account)


def verify(token: Optional[str]) -> Optional[Dict[str, str]]:
    """校验令牌是否有效，返回身份信息；无效返回 None。"""
    if not token:
        return None
    session = _SESSIONS.get(token)
    if not session:
        return None
    issued = float(session.get("issued_at", "0"))
    if time.time() - issued > _TOKEN_TTL_SECONDS:
        _SESSIONS.pop(token, None)
        return None
    return session


def logout(token: Optional[str]) -> None:
    if token:
        _SESSIONS.pop(token, None)


def list_accounts() -> List[Dict[str, Any]]:
    """列出全部账号（不返回明文密码）。"""
    from src.models.face import FaceRepository

    face_map = FaceRepository.bindings_map()
    accounts = _load_accounts()
    return [
        {
            "username": a["username"],
            "role": a["role"],
            "display_name": a["display_name"],
            "enabled": a.get("enabled", True),
            "face_enrolled": a.get("username") in face_map,
            "face_model": face_map.get(a["username"], {}).get("model_key", ""),
            "student_no": a.get("student_no", ""),
        }
        for a in accounts
    ]


def create_account(
    username: str,
    password: str,
    display_name: str,
    role: str = "student",
    student_no: str = "",
) -> Dict[str, Any]:
    """新增账号；用户名重复或角色非法时抛 ValueError。"""
    accounts = _load_accounts()
    if _find(accounts, username):
        raise ValueError("用户名已存在。")
    if role not in ("admin", "student"):
        raise ValueError("角色只能是 admin 或 student。")
    if not username.strip() or not password.strip():
        raise ValueError("用户名与密码不能为空。")
    account = {
        "username": username.strip(),
        "password": password,
        "role": role,
        "display_name": display_name or username,
        "enabled": True,
        "student_no": student_no.strip(),
    }
    accounts.append(account)
    _save_accounts(accounts)
    return {k: v for k, v in account.items() if k != "password"}


def set_enabled(username: str, enabled: bool) -> bool:
    """启用/停用账号；返回是否找到。"""
    accounts = _load_accounts()
    account = _find(accounts, username)
    if account is None:
        return False
    account["enabled"] = enabled
    _save_accounts(accounts)
    return True


def delete_account(username: str) -> bool:
    """删除账号；内置 admin 不可删除。级联清理人脸绑定与样张。"""
    from src.models.face import FaceRepository
    from src.service.face import FaceService

    if username == "admin":
        raise ValueError("内置管理员账号不可删除。")
    accounts = _load_accounts()
    account = _find(accounts, username)
    if account is None:
        return False
    accounts = [a for a in accounts if a["username"] != username]
    _save_accounts(accounts)
    for sample in FaceRepository.delete_by_users([username]):
        FaceService.remove_sample(sample)
    return True

