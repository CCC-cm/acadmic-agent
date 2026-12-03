# -*- coding: utf-8 -*-
"""Agentic RAG 对照链路，用于评估对比。"""

import sys
import time
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agents.academic_agent import build_agent

_agent = None


def _get_agent():
    global _agent
    if _agent is None:
        _agent = build_agent()
    return _agent


def run_agentic(question: str) -> Dict[str, Any]:
    """走 Agentica Agent 自主工具调用链路作答。"""
    agent = _get_agent()
    started = time.perf_counter()
    response = agent.run_sync(question)
    elapsed = time.perf_counter() - started

    references = []
    if response.extra_data and response.extra_data.references:
        references = response.extra_data.references

    tool_called = len(references) > 0

    return {
        "content": response.content or "",
        "tool_called": tool_called,
        "reference_count": len(references),
        "elapsed_seconds": round(elapsed, 3),
    }
