# -*- coding: utf-8 -*-
"""Ollama 嵌入适配：兼容新版客户端接口。"""

import os
from typing import Any, Dict, List, Optional, Tuple


class OllamaCompatEmbedding:
    """兼容新版 ollama 客户端的中文向量嵌入器。"""

    def __init__(
        self,
        model: str = "quentinz/bge-base-zh-v1.5",
        dimensions: int = 768,
        host: Optional[str] = "http://localhost:11434",
        timeout: Optional[Any] = None,
    ):
        self.model = model
        self.dimensions = dimensions
        self.host = host
        self.timeout = timeout
        self._client: Any = None

    @staticmethod
    def _bypass_local_proxy() -> None:
        """本地 Ollama 请求绕过系统代理。"""
        no_proxy_entries = ["localhost", "127.0.0.1", "::1"]
        existing = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
        parts = [p for p in existing.split(",") if p]
        for entry in no_proxy_entries:
            if entry not in parts:
                parts.append(entry)
        merged = ",".join(parts)
        os.environ["NO_PROXY"] = merged
        os.environ["no_proxy"] = merged

    @property
    def client(self) -> Any:
        if self._client is not None:
            return self._client
        from ollama import Client as OllamaClient

        self._bypass_local_proxy()
        params: Dict[str, Any] = {}
        if self.host:
            params["host"] = self.host
        if self.timeout:
            params["timeout"] = self.timeout
        self._client = OllamaClient(**params)
        return self._client

    def get_embedding(self, text: str) -> List[float]:
        """返回单条文本的向量。"""
        response = self.client.embed(model=self.model, input=text)
        embeddings = getattr(response, "embeddings", None)
        if not embeddings:
            return []
        return list(embeddings[0])

    def get_embeddings(self, texts: List[str]) -> List[List[float]]:
        return [self.get_embedding(text) for text in texts]

    def get_embedding_and_usage(
        self, text: str
    ) -> Tuple[List[float], Optional[Dict]]:
        return self.get_embedding(text), None
