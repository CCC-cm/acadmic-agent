# -*- coding: utf-8 -*-
"""提示词任务文档本地存取服务。"""

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPT_DIR = PROJECT_ROOT / "docs" / "prompts"

FRONT_MATTER_RE = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _slug(task_id: str) -> str:
    """文件名安全化。"""
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", task_id).strip("-") or "prompt"


def _ensure_dir() -> None:
    PROMPT_DIR.mkdir(parents=True, exist_ok=True)


def _parse_file(path: Path) -> Optional[Dict[str, Any]]:
    """解析一条提示词文档；损坏文件返回 None。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return None
    try:
        meta = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return {
        "task_id": meta.get("task_id", path.stem),
        "title": meta.get("title", path.stem),
        "summary": meta.get("summary", ""),
        "tags": meta.get("tags", []),
        "content": match.group(2).strip(),
        "created_at": meta.get("created_at", ""),
        "updated_at": meta.get("updated_at", ""),
    }


def _write_file(record: Dict[str, Any]) -> Path:
    _ensure_dir()
    front = {
        "task_id": record["task_id"],
        "title": record["title"],
        "summary": record.get("summary", ""),
        "tags": record.get("tags", []),
        "created_at": record.get("created_at") or _now_iso(),
        "updated_at": _now_iso(),
    }
    body = record["content"].strip()
    text = "---\n" + json.dumps(front, ensure_ascii=False, indent=2) + "\n---\n\n" + body + "\n"
    path = PROMPT_DIR / f"{_slug(record['task_id'])}.md"
    path.write_text(text, encoding="utf-8")
    return path


def list_prompts() -> List[Dict[str, Any]]:
    """列出全部提示词任务（不含正文，按更新时间倒序）。"""
    _ensure_dir()
    records: List[Dict[str, Any]] = []
    for path in sorted(PROMPT_DIR.glob("*.md")):
        parsed = _parse_file(path)
        if parsed:
            parsed.pop("content", None)
            records.append(parsed)
    records.sort(key=lambda r: r.get("updated_at", ""), reverse=True)
    return records


def get_prompt(task_id: str) -> Optional[Dict[str, Any]]:
    """读取单条提示词完整内容。"""
    path = PROMPT_DIR / f"{_slug(task_id)}.md"
    if not path.exists():
        return None
    return _parse_file(path)


def save_prompt(
    title: str,
    content: str,
    task_id: Optional[str] = None,
    summary: str = "",
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """新建或更新一条提示词文档。"""
    existing: Optional[Dict[str, Any]] = None
    if task_id:
        existing = get_prompt(task_id)
    if existing is None:
        new_id = task_id or f"task-{uuid.uuid4().hex[:8]}"
        record = {
            "task_id": new_id,
            "title": title,
            "summary": summary,
            "tags": tags or [],
            "content": content,
            "created_at": _now_iso(),
        }
    else:
        record = existing
        record.update(
            {
                "title": title,
                "summary": summary,
                "tags": tags or [],
                "content": content,
            }
        )
    _write_file(record)
    return get_prompt(record["task_id"])  # type: ignore[return-value]


def delete_prompt(task_id: str) -> bool:
    """删除一条提示词文档。"""
    path = PROMPT_DIR / f"{_slug(task_id)}.md"
    if path.exists():
        path.unlink()
        return True
    return False


def seed_default_prompts() -> None:
    """首次运行写一份格式示例。"""
    if list_prompts():
        return
    save_prompt(
        title="示例：新任务提示词",
        content=(
            "## 要做什么\n"
            "一句话写清这个任务大致目标。\n\n"
            "## 大致要求\n"
            "- 列几条主要做法；\n"
            "- 说清涉及的文件位置。\n\n"
            "## 限制条件\n"
            "- 不能做什么，写在这里。\n"
        ),
        summary="提示词文档格式示例，可直接改写成新任务。",
        tags=["示例"],
    )
