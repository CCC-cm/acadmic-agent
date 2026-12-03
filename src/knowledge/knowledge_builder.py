# -*- coding: utf-8 -*-
"""政策分块构建：读取资料切分后落盘 JSONL。"""

import json
import re
from pathlib import Path

from src.knowledge.source_loader import load_policy_sources, load_reference_sources


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUTPUT_FILE = OUTPUT_DIR / "knowledge_chunks.jsonl"
REFERENCE_OUTPUT_FILE = OUTPUT_DIR / "reference_chunks.jsonl"

CHUNK_SIZE = 1200


def clean_text(text: str) -> str:
    """清理提取文本中的多余空白。"""

    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def is_heading(text: str) -> bool:
    """判断文本是否为章节标题。"""

    patterns = [
        r"^#+\s+",
        r"^第[一二三四五六七八九十百零〇\d]+[章节条]",
        r"^[一二三四五六七八九十]+、",
        r"^（[一二三四五六七八九十]+）",
        r"^\d+(\.\d+)*\s+\S+",
        r"^##+\s+",
    ]

    return any(re.match(pattern, text) for pattern in patterns)


def split_document(document: dict) -> list[dict]:
    """按段落和章节切分文档，同时保留来源信息。"""

    content = clean_text(document["content"])
    metadata = document["metadata"]

    paragraphs = [
        paragraph.strip()
        for paragraph in re.split(r"\n+", content)
        if paragraph.strip()
    ]

    chunks = []
    current_paragraphs = []
    current_length = 0
    current_section = "未识别章节"

    def save_chunk():
        if not current_paragraphs:
            return

        chunks.append({
            "content": "\n".join(current_paragraphs),
            "metadata": {
                **metadata,
                "section": current_section,
            },
        })

    for paragraph in paragraphs:
        if is_heading(paragraph):
            save_chunk()
            current_paragraphs = []
            current_length = 0
            current_section = re.sub(r"^#+\s+", "", paragraph)[:100]

        if current_length + len(paragraph) > CHUNK_SIZE:
            save_chunk()
            current_paragraphs = []
            current_length = 0

        current_paragraphs.append(paragraph)
        current_length += len(paragraph)

    save_chunk()

    return chunks


def build_knowledge():
    """构建政策知识库的分块数据。"""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    documents = load_policy_sources()
    all_chunks = []

    for document in documents:
        chunks = split_document(document)
        all_chunks.extend(chunks)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        for index, chunk in enumerate(all_chunks, start=1):
            metadata = chunk["metadata"]

            record = {
                "id": f"policy_chunk_{index:05d}",
                "content": chunk["content"],
                "metadata": {
                    **metadata,
                    "chunk_index": index,
                },
            }

            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    print("\n知识库文档处理完成")
    print(f"原始文档条目数：{len(documents)}")
    print(f"分块数量：{len(all_chunks)}")
    print(f"输出文件：{OUTPUT_FILE}")


def build_reference_knowledge():
    """构建参考资料分块（通用政策 + 他校样例），单独落盘。"""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    documents = load_reference_sources()
    all_chunks = []

    for document in documents:
        all_chunks.extend(split_document(document))

    with REFERENCE_OUTPUT_FILE.open("w", encoding="utf-8") as file:
        for index, chunk in enumerate(all_chunks, start=1):
            metadata = chunk["metadata"]
            record = {
                "id": f"ref_chunk_{index:05d}",
                "content": chunk["content"],
                "metadata": {**metadata, "chunk_index": index},
            }
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    print("\n参考资料处理完成")
    print(f"原始文档条目数：{len(documents)}")
    print(f"分块数量：{len(all_chunks)}")
    print(f"输出文件：{REFERENCE_OUTPUT_FILE}")


if __name__ == "__main__":
    build_knowledge()
    build_reference_knowledge()
