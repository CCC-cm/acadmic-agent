# -*- coding: utf-8 -*-
"""会话多轮记忆：优先按嵌入向量相似度召回相关历史，嵌入不可用时退回字符重合。"""

from collections import OrderedDict
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from src.knowledge.ollama_embed_compat import OllamaCompatEmbedding
from src import config

_ollama = config.ollama_config()
_rag = config.rag_config()
EMBED_MODEL_ID = _ollama["embed_model"]
OLLAMA_HOST = _ollama["host"]
# 向量相似度召回阈值
VECTOR_RECALL_THRESHOLD = _rag["memory_recall_threshold"]

_embedder: Optional[OllamaCompatEmbedding] = None


def _get_embedder() -> OllamaCompatEmbedding:
    global _embedder
    if _embedder is None:
        _embedder = OllamaCompatEmbedding(
            model=EMBED_MODEL_ID, dimensions=768, host=OLLAMA_HOST
        )
    return _embedder


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    va = np.asarray(a, dtype=float)
    vb = np.asarray(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb) + 1e-8
    return float(np.dot(va, vb) / denom)


def _char_overlap(q: str, text: str) -> int:
    q_tokens = {ch for ch in q if not ch.isspace()}
    h_tokens = {ch for ch in text if not ch.isspace()}
    return len(q_tokens & h_tokens)


class ConversationMemory:
    """单会话的多轮记忆，线程内使用。"""

    def __init__(self, max_turns: int = 10, recall_top_k: int = 3):
        self.max_turns = max_turns
        self.recall_top_k = recall_top_k
        self._turns: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

    def add(self, question: str, answer_summary: str, citations: Optional[List[Dict]] = None) -> None:
        """记录一轮问答，并缓存摘要向量。"""
        text = f"{question} {answer_summary}"
        vec: List[float] = []
        try:
            vec = _get_embedder().get_embedding(text)
        except Exception:
            vec = []
        self._turns[question] = {
            "question": question,
            "summary": answer_summary,
            "citations": citations or [],
            "vec": vec,
        }
        while len(self._turns) > self.max_turns:
            self._turns.popitem(last=False)

    def recent_turns(self, n: int = 1) -> List[Dict[str, Any]]:
        """返回最近 n 轮原始记录（question/summary/citations），用于追问指代消解。"""
        return list(self._turns.values())[-n:]

    def recall(self, question: str) -> List[Dict[str, str]]:
        """召回相关历史，返回可拼进 messages 的片段。"""
        if not self._turns:
            return []

        query_vec: List[float] = []
        try:
            query_vec = _get_embedder().get_embedding(question)
        except Exception:
            query_vec = []

        use_vector = bool(query_vec)
        scored: List[tuple[float, Dict[str, Any]]] = []
        for turn in self._turns.values():
            if use_vector and turn.get("vec"):
                score = _cosine(query_vec, turn["vec"])
                if score < VECTOR_RECALL_THRESHOLD:
                    continue
            else:
                score = float(_char_overlap(question, f"{turn['question']} {turn['summary']}"))
                if score == 0:
                    continue
            scored.append((score, turn))

        scored.sort(key=lambda item: item[0], reverse=True)
        recalled = [turn for _, turn in scored[: self.recall_top_k]]

        history: List[Dict[str, str]] = []
        for turn in recalled:
            history.append({"role": "user", "content": turn["question"]})
            history.append({"role": "assistant", "content": turn["summary"]})
        return history

    def clear(self) -> None:
        self._turns.clear()


_memories: Dict[str, ConversationMemory] = {}


def get_memory(session_id: str) -> ConversationMemory:
    """获取（或创建）指定会话的记忆实例。"""
    if session_id not in _memories:
        _memories[session_id] = ConversationMemory()
    return _memories[session_id]
