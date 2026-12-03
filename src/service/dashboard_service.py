# -*- coding: utf-8 -*-
"""后台看板服务：汇总评估、会话与知识库概况。"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from src import config

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = PROJECT_ROOT / "outputs" / "evaluation"
SESSION_DIR = PROJECT_ROOT / "outputs" / "sessions"
CHUNKS_FILE = PROJECT_ROOT / "outputs" / "knowledge_chunks.jsonl"
POLICIES_DIR = PROJECT_ROOT / "data" / "policies"

# 政策分类目录映射
CATEGORY_DIRS = {
    "student_status": "学籍与学业",
    "major_transfer": "转专业",
    "graduation": "毕业与学位",
    "scholarship": "奖助学金",
}

ALLOWED_SUFFIXES = {".pdf", ".md", ".txt"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20MB


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def get_latest_evaluation() -> Dict[str, Any]:
    """读取最近一次评估结果（双链路矩阵 + 汇总）。"""
    latest = EVAL_DIR / "eval_latest.json"
    data = _read_json(latest)
    if data is None:
        return {"summary": {}, "comparison": {}, "fixed_rag_results": [], "agentic_rag_results": []}
    return {
        "summary": data.get("summary", {}),
        "comparison": data.get("comparison", {}),
        "fixed_rag_results": data.get("fixed_rag_results", []),
        "agentic_rag_results": data.get("agentic_rag_results", []),
    }


def list_sessions(limit: int = 50) -> List[Dict[str, Any]]:
    """列出最近会话复盘记录摘要。"""
    if not SESSION_DIR.exists():
        return []
    summaries: List[Dict[str, Any]] = []
    for log_file in sorted(SESSION_DIR.glob("*.jsonl"), reverse=True):
        try:
            record = json.loads(log_file.read_text(encoding="utf-8").splitlines()[-1])
            summaries.append(
                {
                    "session_id": record.get("session_id"),
                    "started_at": record.get("started_at"),
                    "question": record.get("question"),
                    "coverage": (record.get("guide") or {}).get("coverage"),
                    "final_status": (record.get("guide") or {}).get("final_status"),
                    "elapsed_seconds": record.get("elapsed_seconds"),
                    "link_type": record.get("link_type"),
                    "verified": record.get("verified"),
                }
            )
        except (json.JSONDecodeError, KeyError, IndexError):
            continue
        if len(summaries) >= limit:
            break
    return summaries


def get_session_detail(session_id: str) -> Optional[Dict[str, Any]]:
    """读取单条会话复盘详情。"""
    log_file = SESSION_DIR / f"{session_id}.jsonl"
    if not log_file.exists():
        return None
    lines = [ln for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return None
    return json.loads(lines[-1])


def system_status() -> Dict[str, Any]:
    """汇总本地配置与最近运行记录，展示模型、工具和两条链路状态；不触发模型调用。"""
    latest = _read_json(EVAL_DIR / "eval_latest.json") or {}
    summary = latest.get("summary", {})
    fixed = summary.get("fixed_rag", {})

    _ollama = config.ollama_config()
    models = [
        {
            "name": "smart-chat",
            "kind": "对话模型",
            "endpoint": _ollama["host"],
            "model": _ollama["chat_model"],
            "status": "运行中",
            "note": "本地 Ollama 对话模型",
        },
        {
            "name": "bge-embed",
            "kind": "嵌入模型",
            "endpoint": _ollama["host"],
            "model": _ollama["embed_model"],
            "status": "运行中",
            "note": f"中文向量检索，{_ollama['embed_dim']} 维",
        },
        {
            "name": "voice-stt",
            "kind": "语音识别(STT)",
            "endpoint": "浏览器 Web Speech API（可外接 Ollama/Whisper）",
            "model": "zh-CN 语音转文字",
            "status": "已接入",
            "note": "前台麦克风录音转文字输入；后端预留 Whisper/外部 STT 模型配置位",
        },
        {
            "name": "voice-tts",
            "kind": "语音合成(TTS)",
            "endpoint": "浏览器 SpeechSynthesis（可外接 TTS 模型）",
            "model": "zh-CN 回答朗读",
            "status": "已接入",
            "note": "朗读助手答复；后端预留外部 TTS 模型配置位",
        },
    ]

    # 可选 OpenAI 兼容服务：默认关闭，仍走本地 Ollama；卡片不展示密钥明文
    _compat = config.openai_compat_config()
    if _compat["enabled"] and _compat["base_url"]:
        models.append({
            "name": "openai-compat",
            "kind": "外部兼容模型(预留)",
            "endpoint": _compat["base_url"],
            "model": _compat["model"] or "未指定",
            "status": "已启用",
            "note": "可选 OpenAI 兼容服务；密钥仅存本机 .env，不入库、不进日志",
        })
    else:
        models.append({
            "name": "openai-compat",
            "kind": "外部兼容模型(预留)",
            "endpoint": "未配置",
            "model": "—",
            "status": "未启用",
            "note": "默认走本地 Ollama；需要时在 .env 填写 OPENAI_COMPAT_*",
        })
    tools = [
        {
            "name": "search_knowledge",
            "kind": "只读检索工具",
            "params": "question, top_k",
            "version": "1.0",
            "enabled": True,
            "note": "检索政策知识库，不开放写操作",
        },
        {
            "name": "list_sessions",
            "kind": "只读查询工具",
            "params": "limit",
            "version": "1.0",
            "enabled": True,
            "note": "读取会话复盘日志",
        },
    ]
    pipelines = [
        {
            "name": "fixed_rag",
            "label": "固定 RAG 链路",
            "status": "启用",
            "doc_hit_rate": fixed.get("doc_hit_rate"),
            "avg_elapsed": fixed.get("avg_elapsed_seconds"),
            "note": "服务端确定性检索一次 + 生成一次",
        },
        {
            "name": "agentic_rag",
            "label": "Agentic RAG 链路",
            "status": "对照",
            "tool_call_rate": (summary.get("agentic_rag") or {}).get("tool_call_rate"),
            "note": "3B 模型工具触发不稳定，作对照链路",
        },
    ]
    return {"models": models, "tools": tools, "pipelines": pipelines}


def knowledge_overview() -> Dict[str, Any]:
    """知识库分块概况。"""
    total = 0
    categories: Dict[str, int] = {}
    if CHUNKS_FILE.exists():
        for line in CHUNKS_FILE.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            total += 1
            try:
                chunk = json.loads(line)
                cat = chunk.get("category") or chunk.get("source_file") or "未分类"
                categories[cat] = categories.get(cat, 0) + 1
            except json.JSONDecodeError:
                continue
    return {"chunk_count": total, "categories": categories}


def knowledge_documents() -> List[Dict[str, Any]]:
    """按文档聚合知识库清单：来源、类别、分块数、章节与片段预览。"""
    docs: Dict[str, Dict[str, Any]] = {}
    if not CHUNKS_FILE.exists():
        return []

    for line in CHUNKS_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue
        meta = chunk.get("metadata", {})
        key = meta.get("source_file", "未知文件")
        entry = docs.setdefault(key, {
            "source_file": key,
            "category": meta.get("category") or "未分类",
            "source_path": meta.get("source_path"),
            "chunk_count": 0,
            "sections": [],
            "preview": "",
        })
        entry["chunk_count"] += 1
        section = meta.get("section")
        if section and section not in entry["sections"]:
            entry["sections"].append(section)
        if not entry["preview"]:
            entry["preview"] = chunk.get("content", "")[:120]

    return sorted(docs.values(), key=lambda d: (d["category"], d["source_file"]))


def knowledge_chunks_of_doc(source_file: str) -> List[Dict[str, Any]]:
    """返回某文档下的全部分块，供后台查看原文片段。"""
    chunks: List[Dict[str, Any]] = []
    if not CHUNKS_FILE.exists():
        return chunks
    for line in CHUNKS_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue
        meta = chunk.get("metadata", {})
        if meta.get("source_file") == source_file:
            chunks.append({
                "id": chunk.get("id"),
                "section": meta.get("section"),
                "content": chunk.get("content", ""),
                "page": meta.get("page"),
                "category": meta.get("category"),
            })
    return chunks


def session_messages(session_id: str) -> List[Dict[str, Any]]:
    """读取单条会话的消息明细（用户提问、机器人答复、引用命中）。"""
    record = get_session_detail(session_id)
    if record is None:
        return []
    guide = record.get("guide") or {}
    messages: List[Dict[str, Any]] = [{
        "role": "user",
        "content": record.get("question", ""),
        "time": record.get("started_at"),
    }]
    summary = guide.get("answer_summary", "")
    messages.append({
        "role": "assistant",
        "content": summary,
        "time": record.get("finished_at") or record.get("started_at"),
        "reply_type": guide.get("reply_type"),
        "status": guide.get("final_status"),
        "citations": guide.get("citations") or [],
    })
    return messages


def search_knowledge(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """后台检索测试：直接复用检索服务返回命中片段。"""
    from src.knowledge.retrieval_service import get_retrieval_service
    service = get_retrieval_service(top_k=top_k)
    return service.search(query, top_k=top_k)


def list_categories() -> List[Dict[str, str]]:
    """返回可选的政策分类目录（供后台上传时选择）。"""
    return [{"key": key, "label": label} for key, label in CATEGORY_DIRS.items()]


def _safe_filename(name: str) -> str:
    """清洗上传文件名，去除路径分隔与非法字符，避免目录穿越。"""
    name = Path(name).name.strip()
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    return name or "未命名文件"


def upload_policy_file(
    filename: str,
    content: bytes,
    category: str,
) -> Dict[str, Any]:
    """保存后台上传的政策文档并重建分块：校验分类/后缀/大小，落盘后重建全库并刷新检索缓存。"""
    if category not in CATEGORY_DIRS:
        raise ValueError(f"不支持的分类：{category}")

    safe_name = _safe_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError(f"仅支持 PDF / MD / TXT 文件，收到：{suffix or '无后缀'}")

    if not content:
        raise ValueError("上传文件内容为空。")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("文件大小超过 20MB 限制。")

    target_dir = POLICIES_DIR / category
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / safe_name

    # 重名追加序号，避免覆盖既有政策文件
    index = 1
    while target_path.exists():
        stem = Path(safe_name).stem
        target_path = target_dir / f"{stem}_{index}{suffix}"
        index += 1

    target_path.write_bytes(content)

    # 重建分块文件，并清空内存检索缓存
    from src.knowledge.knowledge_builder import build_knowledge
    from src.knowledge.retrieval_service import reload_retrieval_service

    build_knowledge()
    reload_retrieval_service()

    docs = knowledge_documents()
    uploaded = next(
        (doc for doc in docs if doc["source_path"] == str(target_path)),
        None,
    )
    return {
        "saved_path": str(target_path),
        "source_file": target_path.name,
        "category": category,
        "size_bytes": len(content),
        "chunk_count": (uploaded or {}).get("chunk_count", 0),
        "documents": docs,
        "overview": knowledge_overview(),
    }
