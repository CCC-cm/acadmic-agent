
import json
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agentica.embedding.hash import HashEmbedding
from agentica.vectordb.memory_vectordb import InMemoryVectorDb
from agentica.knowledge.document import Document
from src import config

_ollama = config.ollama_config()
CHUNKS_PATH = PROJECT_ROOT / "outputs" / "knowledge_chunks.jsonl"


class AcademicKnowledgeBase:
    """教务政策向量知识库。"""

    def __init__(
        self,
        chunks_path: Optional[Path] = None,
        embedding_type: Optional[str] = None,
        top_k: int = 5,
    ):
        self.chunks_path = Path(chunks_path or CHUNKS_PATH)
        self.top_k = top_k

        self.embedding_type = (
            embedding_type
            or config.get("ACADEMIC_EMBEDDING", "ollama")
        ).lower()

        self.embedding = self._create_embedding()
        self.vector_db = InMemoryVectorDb(
            embedding=self.embedding
        )

        self.document_count = 0

    def _create_embedding(self):
        """根据配置创建向量模型。"""

        if self.embedding_type == "ollama":
            from src.knowledge.ollama_embed_compat import OllamaCompatEmbedding

            return OllamaCompatEmbedding(
                model=_ollama["embed_model"],
                dimensions=_ollama["embed_dim"],
                host=_ollama["host"],
            )

        if self.embedding_type == "hash":
            warnings.warn(
                "当前使用 HashEmbedding，仅用于流程测试，"
                "不具备真正的中文语义检索能力。",
                RuntimeWarning,
            )
            return HashEmbedding()

        raise ValueError(
            f"不支持的向量模型类型：{self.embedding_type}"
        )

    def load_chunks(self) -> List[Document]:
        """读取 JSONL 分块并转换为 Agentica Document。"""

        if not self.chunks_path.exists():
            raise FileNotFoundError(
                f"知识分块文件不存在：{self.chunks_path}"
            )

        documents = []

        with self.chunks_path.open(
            "r",
            encoding="utf-8"
        ) as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue

                try:
                    item = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"第 {line_number} 行 JSON 格式错误"
                    ) from exc

                content = item.get("content", "").strip()

                if not content:
                    continue

                metadata = item.get("metadata", {})

                documents.append(
                    Document(
                        id=item.get("id"),
                        content=content,
                        name=metadata.get("source_file", "未知文件"),
                        meta_data=metadata,
                    )
                )

        return documents

    def build(self) -> int:
        """建立向量索引并写入全部政策分块。"""

        documents = self.load_chunks()

        if not documents:
            raise ValueError("知识分块文件中没有有效内容。")

        # 检查向量模型是否能够正常生成向量
        test_embedding = self.embedding.get_embedding("教务政策检索测试")

        if not test_embedding:
            raise RuntimeError(
                "向量模型没有返回有效向量。"
                "请检查 Ollama 是否启动，以及模型是否可用。"
            )

        self.vector_db.create()
        self.vector_db.insert(documents)

        self.document_count = len(documents)

        return self.document_count

    def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """检索政策内容，并返回来源信息。"""

        if not query or not query.strip():
            raise ValueError("检索问题不能为空。")

        if self.document_count == 0:
            raise RuntimeError(
                "知识库尚未建立，请先调用 build()。"
            )

        results = self.vector_db.search(
            query=query.strip(),
            limit=top_k or self.top_k,
            filters=filters,
        )

        output = []

        for document in results:
            metadata = document.meta_data or {}

            output.append({
                "content": document.content,
                "source_file": metadata.get(
                    "source_file", "未知文件"
                ),
                "category": metadata.get("category"),
                "page": metadata.get("page"),
                "section": metadata.get("section"),
                "policy_year": metadata.get("policy_year"),
                "applicable_grade": metadata.get(
                    "applicable_grade"
                ),
                "campus": metadata.get("campus"),
                "source_path": metadata.get("source_path"),
            })

        return output


if __name__ == "__main__":
    knowledge_base = AcademicKnowledgeBase()

    print("正在建立教务政策知识库……")

    try:
        count = knowledge_base.build()
        print(f"知识库建立成功，共载入 {count} 个分块。")

        question = "本科生申请转专业需要满足什么条件？"

        print(f"\n测试问题：{question}")

        results = knowledge_base.search(question)

        for index, result in enumerate(results, start=1):
            print(f"\n检索结果 {index}")
            print("政策文件：", result["source_file"])
            print("页码：", result["page"])
            print("章节：", result["section"])
            print("内容：", result["content"][:500])

    except Exception as exc:
        print("\n知识库运行失败：", exc)
        raise
