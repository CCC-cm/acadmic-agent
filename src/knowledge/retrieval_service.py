# -*- coding: utf-8 -*-
"""政策检索：内存向量库检索与上下文组装。"""

from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from agentica.vectordb.memory_vectordb import InMemoryVectorDb

from src.knowledge.ollama_embed_compat import OllamaCompatEmbedding
from src.knowledge.knowledge_base import AcademicKnowledgeBase
from src.knowledge.synonym_expand import expand_query
from src import config

_ollama = config.ollama_config()
_rag = config.rag_config()
EMBED_MODEL_ID = _ollama["embed_model"]
OLLAMA_HOST = _ollama["host"]
# 弱相关过滤阈值
SIMILARITY_THRESHOLD = _rag["similarity_threshold"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REFERENCE_CHUNKS_PATH = PROJECT_ROOT / "outputs" / "reference_chunks.jsonl"


class RetrievalService:
    """基于本地向量库的检索服务（单例复用）。"""

    def __init__(self, top_k: int = 5, chunks_path: Optional[Path] = None):
        self.top_k = top_k
        self.chunks_path = chunks_path
        self._vector_db: Optional[InMemoryVectorDb] = None
        self._documents: List[Any] = []

    def _ensure_loaded(self) -> None:
        if self._vector_db is not None:
            return

        self._reload()

    def _reload(self) -> None:
        """从分块文件重建内存向量库；新增/删除文档后调用以刷新检索。"""
        kb = AcademicKnowledgeBase(chunks_path=self.chunks_path) if self.chunks_path else AcademicKnowledgeBase()
        self._documents = kb.load_chunks()

        embedder = OllamaCompatEmbedding(
            model=EMBED_MODEL_ID,
            dimensions=768,
            host=OLLAMA_HOST,
        )
        self._vector_db = InMemoryVectorDb(embedding=embedder)
        self._vector_db.create()
        self._vector_db.insert(self._documents)

    def search(self, query: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """检索相关政策分块，按相似度过滤弱相关项。"""
        self._ensure_loaded()
        limit = top_k or self.top_k
        # 口语/同义词归一后再检索
        expanded = expand_query(query)
        results = self._vector_db.search(query=expanded, limit=limit)

        # 重新计算相似度并按阈值过滤（向量库本身不返回分数）
        query_vec = self._vector_db.embedding.get_embedding(expanded)
        output: List[Dict[str, Any]] = []
        for document in results:
            if document.embedding is None or query_vec is None:
                continue
            score = float(np.dot(query_vec, document.embedding) / (
                np.linalg.norm(query_vec) * np.linalg.norm(document.embedding) + 1e-8
            ))
            if score < SIMILARITY_THRESHOLD:
                continue
            metadata = document.meta_data or {}
            output.append({
                "content": document.content,
                "source_file": metadata.get("source_file", "未知文件"),
                "category": metadata.get("category"),
                "page": metadata.get("page"),
                "section": metadata.get("section"),
                "policy_year": metadata.get("policy_year"),
                "applicable_grade": metadata.get("applicable_grade"),
                "campus": metadata.get("campus"),
                "source_kind": metadata.get("source_kind"),
                "reference_type": metadata.get("reference_type"),
                "non_school": metadata.get("non_school"),
                "similarity": round(score, 4),
            })
        output.sort(key=lambda item: item["similarity"], reverse=True)
        return output[:limit]

    def build_context(self, query: str, top_k: Optional[int] = None) -> str:
        """把命中分块组装成带引用编号的上下文文本。"""
        hits = self.search(query, top_k=top_k)
        if not hits:
            return ""

        blocks: List[str] = []
        for index, hit in enumerate(hits, start=1):
            section = hit.get("section") or "未识别章节"
            page = hit.get("page")
            page_text = f"，第 {page} 页" if page else ""
            header = f"【依据{index}｜{hit['source_file']}{page_text}｜{section}】"
            blocks.append(f"{header}\n{hit['content']}")

        return "\n\n".join(blocks)


def reload_retrieval_service() -> None:
    """清空单例内存缓存；下次检索时重新从分块文件加载，使新入库文档可被检索。"""
    global _service, _ref_service
    _service = None
    _ref_service = None


# 模块级单例，避免每次问答重复建库
_service: Optional[RetrievalService] = None
_ref_service: Optional[RetrievalService] = None


def get_retrieval_service(top_k: int = 5) -> RetrievalService:
    global _service
    if _service is None:
        _service = RetrievalService(top_k=top_k)
    return _service


def get_reference_retrieval_service(top_k: int = 3) -> RetrievalService:
    """参考资料通道（通用政策 + 他校样例），与本校政策库隔离。"""
    global _ref_service
    if _ref_service is None:
        _ref_service = RetrievalService(
            top_k=top_k, chunks_path=REFERENCE_CHUNKS_PATH
        )
    return _ref_service
