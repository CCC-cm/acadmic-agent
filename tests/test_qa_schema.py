# -*- coding: utf-8 -*-
"""结构化模型与校验测试：ServiceGuide 合法性校验。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.orchestration.schema_critic import validate_service_guide
from src.agents.qa_service import classify_reply_type


def test_valid_guide():
    payload = {
        "question": "转专业条件",
        "answer_summary": "符合条件可申请",
        "required_materials": ["申请表"],
        "steps": ["提交申请"],
        "responsible_dept": "教务处",
        "time_limit": "",
        "citations": [{"doc": "规定.pdf", "section": "第十四条", "quote": "原文"}],
        "coverage": "covered",
        "final_status": "answered",
    }
    assert validate_service_guide(payload)["approved"] is True


def test_invalid_status():
    payload = {
        "question": "x", "answer_summary": "x", "required_materials": [], "steps": [],
        "responsible_dept": "x", "time_limit": "", "citations": [],
        "coverage": "covered", "final_status": "unknown",
    }
    assert validate_service_guide(payload)["approved"] is False


def test_reply_type_classification():
    assert classify_reply_type("绩点是怎么计算的") == "policy"
    assert classify_reply_type("转专业需要什么材料和流程") == "guide"
    assert classify_reply_type("奖学金怎么申请") == "guide"


def test_reply_type_in_schema():
    payload = {
        "question": "x", "reply_type": "guide", "answer_summary": "x",
        "required_materials": [], "steps": [], "responsible_dept": "x",
        "time_limit": "", "citations": [], "coverage": "covered",
        "final_status": "answered",
    }
    assert validate_service_guide(payload)["approved"] is True


if __name__ == "__main__":
    test_valid_guide()
    test_invalid_status()
    test_reply_type_classification()
    test_reply_type_in_schema()
    print("test_qa_schema 全部通过")
