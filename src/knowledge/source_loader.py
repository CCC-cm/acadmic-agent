# -*- coding: utf-8 -*-
"""政策资料加载：PDF 与 Markdown/纯文本统一读取。"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf

PROJECT_ROOT = Path(__file__).resolve().parents[2]
POLICIES_DIR = PROJECT_ROOT / "data" / "policies"
REFERENCES_DIR = PROJECT_ROOT / "data" / "references"

TEXT_SUFFIXES = {".md", ".txt"}
PDF_SUFFIXES = {".pdf"}

_YEAR_DOC_PATTERN = re.compile(r"〔\s*(\d{4})\s*〕")
_YEAR_DATE_PATTERN = re.compile(r"(\d{4})\s*年\s*\d{1,2}\s*月")
_GRADE_PATTERN = re.compile(r"(\d{4})\s*级")


def _extract_tags(content: str) -> Dict[str, Optional[str]]:
    """从文首文号/印发日期提取政策年份、适用年级；校区按单校本部标注。"""
    head = content[:600]
    year_match = _YEAR_DOC_PATTERN.search(head) or _YEAR_DATE_PATTERN.search(head)
    policy_year = year_match.group(1) if year_match else None
    grade_match = _GRADE_PATTERN.search(head)
    applicable_grade = grade_match.group(1) + "级" if grade_match else None
    return {"policy_year": policy_year, "applicable_grade": applicable_grade, "campus": "校本部"}


def _load_pdf(pdf_path: Path, category: str) -> List[Dict[str, Any]]:
    """读取单个 PDF，逐页保留来源信息。"""
    documents: List[Dict[str, Any]] = []
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as error:
        print(f"读取失败：{pdf_path.name}，原因：{error}")
        return documents

    page_texts: List[str] = []
    try:
        for page_number, page in enumerate(doc, start=1):
            try:
                text = (page.get_text("text") or "").strip()
            except Exception as error:
                print(
                    f"页面提取失败：{pdf_path.name} "
                    f"第 {page_number} 页，原因：{error}"
                )
                continue

            if not text:
                continue
            page_texts.append(text)
            documents.append({
                "content": text,
                "metadata": {
                    "source_file": pdf_path.name,
                    "category": category,
                    "page": page_number,
                    "source_path": str(pdf_path),
                },
            })
    finally:
        doc.close()

    tags = _extract_tags("\n".join(page_texts))
    for item in documents:
        item["metadata"].update(tags)
    return documents


def _load_text(text_path: Path, category: str) -> List[Dict[str, Any]]:
    """读取单个 Markdown / 纯文本文件。"""
    text = text_path.read_text(encoding="utf-8").strip()
    if not text:
        return []

    tags = _extract_tags(text)
    return [{
        "content": text,
        "metadata": {
            "source_file": text_path.name,
            "category": category,
            "page": None,
            "source_path": str(text_path),
            **tags,
        },
    }]


def _load_reference_text(text_path: Path, reference_type: str) -> List[Dict[str, Any]]:
    """读取参考资料文本，标记为非本校依据。"""
    text = text_path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    return [{
        "content": text,
        "metadata": {
            "source_file": text_path.name,
            "category": "reference",
            "page": None,
            "source_path": str(text_path),
            "source_kind": "reference",
            "reference_type": reference_type,
            "non_school": True,
        },
    }]


def load_reference_sources(ref_dir: Path = REFERENCES_DIR) -> List[Dict[str, Any]]:
    """递归读取参考资料目录（national 通用政策 / peer 他校样例）。"""
    documents: List[Dict[str, Any]] = []
    if not ref_dir.exists():
        return documents

    for path in sorted(ref_dir.rglob("*")):
        if not path.is_file():
            continue
        if any(part.startswith("_") for part in path.relative_to(ref_dir).parts[:-1]):
            continue
        reference_type = path.parent.name
        if path.suffix.lower() in TEXT_SUFFIXES:
            documents.extend(_load_reference_text(path, reference_type))

    return documents


def load_policy_sources(policy_dir: Path = POLICIES_DIR) -> List[Dict[str, Any]]:
    """递归读取政策目录下的 PDF 与文本文档。"""
    documents: List[Dict[str, Any]] = []

    if not policy_dir.exists():
        raise FileNotFoundError(f"政策目录不存在：{policy_dir}")

    for path in sorted(policy_dir.rglob("*")):
        if not path.is_file():
            continue

        # 跳过下划线开头的目录（归档/私有文档，不参与检索）
        if any(part.startswith("_") for part in path.relative_to(policy_dir).parts[:-1]):
            continue

        category = path.parent.name
        suffix = path.suffix.lower()

        if suffix in PDF_SUFFIXES:
            documents.extend(_load_pdf(path, category))
        elif suffix in TEXT_SUFFIXES:
            documents.extend(_load_text(path, category))

    return documents


if __name__ == "__main__":
    results = load_policy_sources()
    print(f"成功提取文档条目数：{len(results)}")
    for item in results[:10]:
        meta = item["metadata"]
        print(f"{meta['source_file']} | {meta['category']} | {len(item['content'])} 字")
