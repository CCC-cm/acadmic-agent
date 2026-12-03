# -*- coding: utf-8 -*-
"""用户人脸绑定仓储：模型绑到账号，一对一；绑定关系落 data/face_bindings.json。"""

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src import config

BINDINGS_FILE = config.DATA_DIR / "face_bindings.json"
_ACCOUNTS_FILE = config.ACCOUNTS_FILE

FACE_KEY_MAX = 64
_FACE_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fa5.]{1,64}$")


def normalize_face_key(value: str) -> str:
    return (value or "").strip()


def _load_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def _load_accounts() -> List[Dict[str, Any]]:
    return _load_json(_ACCOUNTS_FILE, [])


def _load_bindings() -> Dict[str, Dict[str, Any]]:
    data = _load_json(BINDINGS_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_bindings(bindings: Dict[str, Dict[str, Any]]) -> None:
    BINDINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    BINDINGS_FILE.write_text(
        json.dumps(bindings, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _account_by_username(username: str) -> Optional[Dict[str, Any]]:
    for acc in _load_accounts():
        if acc.get("username") == username:
            return acc
    return None


def _with_account(binding: Dict[str, Any], username: str) -> Optional[Dict[str, Any]]:
    account = _account_by_username(username)
    if account is None:
        return None
    return {
        "username": username,
        "role": account.get("role", "student"),
        "enabled": account.get("enabled", True),
        "display_name": account.get("display_name", username),
        "student_no": account.get("student_no", ""),
        **binding,
    }


class FaceRepository:
    """人脸绑定关系读写（JSON 落盘）。"""

    @staticmethod
    def get_binding_by_user(username: str) -> Optional[Dict[str, Any]]:
        bindings = _load_bindings()
        binding = bindings.get(username)
        if not binding:
            return None
        return _with_account(binding, username)

    @staticmethod
    def get_binding_by_model(model_key: str) -> Optional[Dict[str, Any]]:
        model_key = normalize_face_key(model_key)
        if not model_key:
            return None
        bindings = _load_bindings()
        for username, binding in bindings.items():
            if binding.get("model_key") == model_key:
                return _with_account(binding, username)
        return None

    @staticmethod
    def get_binding_for_detection(model_key: str, face_label: str = "") -> Optional[Dict[str, Any]]:
        binding = FaceRepository.get_binding_by_model(model_key)
        if binding:
            return binding
        face_label = normalize_face_key(face_label)
        if face_label and face_label != normalize_face_key(model_key):
            return FaceRepository.get_binding_by_model(face_label)
        return None

    @staticmethod
    def list_bindings() -> List[Dict[str, Any]]:
        bindings = _load_bindings()
        items: List[Dict[str, Any]] = []
        for username, binding in bindings.items():
            row = _with_account(binding, username)
            if row:
                items.append(row)
        return items

    @staticmethod
    def bindings_map() -> Dict[str, Dict[str, str]]:
        bindings = _load_bindings()
        return {
            username: {
                "model_key": binding.get("model_key", ""),
                "face_label": binding.get("face_label", ""),
            }
            for username, binding in bindings.items()
        }

    @staticmethod
    def bind(username: str, model_key: str, face_label: str = "",
             sample_path: Optional[str] = None) -> tuple:
        model_key = normalize_face_key(model_key)
        if not _FACE_KEY_PATTERN.match(model_key):
            return False, "人脸模型标识不合法（1-64 位字母、数字、下划线、短横线、点或中文）", ""
        face_label = (face_label or "").strip()[:FACE_KEY_MAX]

        if _account_by_username(username) is None:
            return False, "用户不存在", ""

        bindings = _load_bindings()
        for other, binding in bindings.items():
            if other != username and binding.get("model_key") == model_key:
                other_account = _account_by_username(other)
                name = other_account.get("display_name", other) if other_account else other
                return False, f"该人脸模型已绑定账号「{name}」，请先解绑", ""

        current = bindings.get(username)
        old_sample = current.get("sample_path", "") if current else ""
        new_sample = old_sample if sample_path is None else (sample_path or "")

        bindings[username] = {
            "model_key": model_key,
            "face_label": face_label or (current or {}).get("face_label", ""),
            "sample_path": new_sample,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        _save_bindings(bindings)
        return True, "人脸模型绑定成功", old_sample

    @staticmethod
    def unbind(username: str) -> tuple:
        bindings = _load_bindings()
        current = bindings.get(username)
        if not current:
            return False, "该用户尚未绑定人脸", ""
        sample_path = current.get("sample_path", "") or ""
        bindings.pop(username, None)
        _save_bindings(bindings)
        return True, "已解除人脸绑定", sample_path

    @staticmethod
    def delete_by_users(usernames: List[str]) -> List[str]:
        targets = set(usernames or [])
        if not targets:
            return []
        bindings = _load_bindings()
        samples = [
            bindings[name].get("sample_path", "")
            for name in targets if name in bindings
        ]
        remaining = {
            name: binding for name, binding in bindings.items() if name not in targets
        }
        _save_bindings(remaining)
        return [sample for sample in samples if sample]

    @staticmethod
    def count_bindings() -> int:
        return len(_load_bindings())
