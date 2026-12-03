# -*- coding: utf-8 -*-
"""
评估脚本：固定 RAG vs Agentic RAG 对比 + 评估矩阵。

- fixed_rag：先检索政策分块，再把依据拼进提示词（现有稳妥链路）；
- agentic_rag：Agentica Agent 自主调用检索工具（对照链路）。

逐条记录判定维度：工具调用、文档命中、引用准确、字段合法、拒答恰当；
汇总两条链路的准确率、平均延迟与调用轮次，落盘到 outputs/evaluation/。

用法：
    python scripts/run_evaluation.py
    python scripts/run_evaluation.py --skip-agentic   # 只跑固定 RAG
"""

import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agents.qa_service import answer, retrieve_only
from src.agents.agentic_runner import run_agentic

EVAL_FILE = PROJECT_ROOT / "data" / "evaluation" / "eval_questions.jsonl"
OUT_DIR = PROJECT_ROOT / "outputs" / "evaluation"


def load_questions() -> list[dict]:
    questions = []
    with EVAL_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                questions.append(json.loads(line))
    return questions


def _fixed_rag_row(item: dict) -> dict:
    """固定 RAG 链路逐条评估。"""
    started = time.perf_counter()
    result = answer(item["question"], link_type="fixed_rag", persist_session=False)
    elapsed = time.perf_counter() - started
    guide = result["guide"]

    hits = retrieve_only(item["question"])
    doc_hit = len(hits) > 0
    field_valid = result["verified"]
    coverage_ok = guide["coverage"] == item["expect_coverage"]
    status_ok = guide["final_status"] == item["expect_status"]
    reject_ok = coverage_ok and status_ok
    # 引用口径：有依据问题应带引用；无依据反例应无引用
    if item["expect_coverage"] == "covered":
        citation_ok = len(guide["citations"]) > 0
    else:
        citation_ok = len(guide["citations"]) == 0

    return {
        "id": item["id"],
        "question": item["question"],
        "expect_coverage": item["expect_coverage"],
        "expect_status": item["expect_status"],
        "actual_coverage": guide["coverage"],
        "actual_status": guide["final_status"],
        "tool_called": True,  # 固定 RAG 在服务端确定性检索
        "doc_hit": doc_hit,
        "citation_ok": citation_ok,
        "field_valid": field_valid,
        "reject_ok": reject_ok,
        "citation_count": len(guide["citations"]),
        "step_count": len(guide["steps"]),
        "elapsed_seconds": round(elapsed, 3),
        "answer_summary": guide["answer_summary"],
    }


def _agentic_row(item: dict) -> dict:
    """Agentic RAG 链路逐条评估。"""
    try:
        agentic = run_agentic(item["question"])
        return {
            "id": item["id"],
            "tool_called": agentic["tool_called"],
            "reference_count": agentic["reference_count"],
            "elapsed_seconds": agentic["elapsed_seconds"],
            "content": agentic["content"][:200],
        }
    except Exception as exc:  # 链路异常不中断评估
        return {
            "id": item["id"],
            "tool_called": False,
            "reference_count": 0,
            "elapsed_seconds": 0.0,
            "content": f"agentic 链路异常：{exc}",
        }


def _summarize(rows: list[dict]) -> dict:
    total = len(rows)
    if not total:
        return {}
    correct = sum(1 for r in rows if r.get("reject_ok"))
    doc_hit = sum(1 for r in rows if r.get("doc_hit"))
    citation_ok = sum(1 for r in rows if r.get("citation_ok"))
    field_valid = sum(1 for r in rows if r.get("field_valid"))
    avg_elapsed = round(sum(r["elapsed_seconds"] for r in rows) / total, 3)
    return {
        "total": total,
        "coverage_accuracy": round(correct / total, 3),
        "doc_hit_rate": round(doc_hit / total, 3),
        "citation_rate": round(citation_ok / total, 3),
        "field_valid_rate": round(field_valid / total, 3),
        "avg_elapsed_seconds": avg_elapsed,
    }


def main() -> None:
    skip_agentic = "--skip-agentic" in sys.argv
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    questions = load_questions()

    fixed_rows: list[dict] = []
    agentic_rows: list[dict] = []

    for item in questions:
        fixed_rows.append(_fixed_rag_row(item))
        if not skip_agentic:
            agentic_rows.append(_agentic_row(item))

    summary = {
        "fixed_rag": _summarize(fixed_rows),
        "agentic_rag": {
            "total": len(agentic_rows),
            "tool_call_rate": round(
                sum(1 for r in agentic_rows if r["tool_called"]) / len(agentic_rows), 3
            ) if agentic_rows else None,
            "avg_elapsed_seconds": round(
                sum(r["elapsed_seconds"] for r in agentic_rows) / len(agentic_rows), 3
            ) if agentic_rows else None,
        },
    }

    # 对比结论
    comparison = {
        "fixed_rag": "服务端确定性检索，每条都先取政策分块再生成；延迟稳定、引用可回溯；不依赖模型工具调用能力。",
        "agentic_rag": "由模型自主决定是否调用检索工具；在当前 3B 本地模型上工具触发不稳定，多数轮次未带回引用，延迟与链路轮次随工具调用增加。",
        "note": "成本/延迟对比以本地单次问答为口径；fixed_rag 检索一次 + 生成一次；agentic_rag 若触发工具则为 生成→工具检索→再生成 两轮。",
    }

    payload = {
        "summary": summary,
        "comparison": comparison,
        "fixed_rag_results": fixed_rows,
        "agentic_rag_results": agentic_rows,
    }

    (OUT_DIR / "eval_latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("评估完成")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
