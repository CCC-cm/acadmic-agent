# -*- coding: utf-8 -*-
"""会话日志：记录问答链路，供故障复盘。"""

import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SESSION_DIR = PROJECT_ROOT / "outputs" / "sessions"


def new_session_id() -> str:
    """生成唯一会话 ID。"""
    return f"session-{uuid.uuid4().hex[:12]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class SessionRecorder:
    """单次问答的记录收集器，结束时落盘。"""

    def __init__(self, session_id: Optional[str] = None, link_type: str = "fixed_rag"):
        self.session_id = session_id or new_session_id()
        self.link_type = link_type
        self.started_at = time.perf_counter()
        self.record: Dict[str, Any] = {
            "session_id": self.session_id,
            "started_at": _now_iso(),
            "link_type": link_type,
            "events": [],
        }

    def log(self, event: str, **payload: Any) -> None:
        """追加一条事件。"""
        self.record["events"].append(
            {"timestamp": _now_iso(), "event": event, **payload}
        )

    def finish(
        self,
        question: str,
        hits: List[Dict[str, Any]],
        guide: Dict[str, Any],
        verified: bool,
        raw: str,
        extra: Optional[Dict[str, Any]] = None,
        persist: bool = True,
    ) -> Dict[str, Any]:
        """收尾并落盘记录，返回完整记录字典。persist=False 时不写会话目录。"""
        elapsed = round(time.perf_counter() - self.started_at, 3)
        self.record.update(
            {
                "question": question,
                "hits": hits,
                "guide": guide,
                "verified": verified,
                "raw": raw,
                "elapsed_seconds": elapsed,
                "finished_at": _now_iso(),
            }
        )
        if extra:
            self.record["extra"] = extra

        if persist:
            SESSION_DIR.mkdir(parents=True, exist_ok=True)
            log_file = SESSION_DIR / f"{self.session_id}.jsonl"
            with log_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(self.record, ensure_ascii=False) + "\n")
            self.record["log_file"] = str(log_file)
        else:
            self.record["log_file"] = ""
        return self.record


def load_session(session_id: str) -> Optional[Dict[str, Any]]:
    """按 session_id 读取复盘记录。"""
    log_file = SESSION_DIR / f"{session_id}.jsonl"
    if not log_file.exists():
        return None
    lines = [ln for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return None
    return json.loads(lines[-1])


def list_sessions() -> List[Dict[str, Any]]:
    """列出最近的会话记录摘要。"""
    if not SESSION_DIR.exists():
        return []
    summaries: List[Dict[str, Any]] = []
    for log_file in sorted(SESSION_DIR.glob("*.jsonl"), reverse=True):
        try:
            record = json.loads(log_file.read_text(encoding="utf-8").splitlines()[-1])
            summaries.append(
                {
                    "session_id": record["session_id"],
                    "started_at": record.get("started_at"),
                    "question": record.get("question"),
                    "coverage": (record.get("guide") or {}).get("coverage"),
                    "final_status": (record.get("guide") or {}).get("final_status"),
                    "elapsed_seconds": record.get("elapsed_seconds"),
                    "link_type": record.get("link_type"),
                }
            )
        except (json.JSONDecodeError, KeyError):
            continue
    return summaries
