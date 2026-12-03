# -*- coding: utf-8 -*-
"""
命令行问答入口。

用法：
    python scripts/cli_chat.py

输入教务政策问题，回车查看结构化引导结果与政策引用；
输入 exit / quit / 退出 结束对话。
"""

import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agents.qa_service import answer

SESSION_ID = f"session-{uuid.uuid4().hex[:12]}"


def _print_guide(result: dict) -> None:
    guide = result["guide"]
    print("\n" + "-" * 56)
    print(f"【结论】{guide['answer_summary']}")

    if guide["required_materials"]:
        print("\n【所需材料】")
        for idx, mat in enumerate(guide["required_materials"], start=1):
            print(f"  {idx}. {mat}")

    if guide["steps"]:
        print("\n【办理步骤】")
        for idx, step in enumerate(guide["steps"], start=1):
            print(f"  {idx}. {step}")

    if guide["responsible_dept"]:
        print(f"\n【责任部门】{guide['responsible_dept']}")
    if guide["time_limit"]:
        print(f"【办理时限】{guide['time_limit']}")

    if guide["citations"]:
        print("\n【政策引用】")
        for cite in guide["citations"]:
            print(f"  · {cite['doc']}｜{cite['section']}")
            print(f"    原文：{cite['quote']}")

    print(f"\n【覆盖状态】{guide['coverage']}　【处理状态】{guide['final_status']}")
    if guide["final_status"] == "escalate_human":
        print("提示：该问题未在现行政策中查到统一口径，建议转人工咨询教务处。")
    print("-" * 56 + "\n")


def main() -> None:
    print("教务政策问答与办事引导助手（命令行）")
    print(f"会话 ID：{SESSION_ID}")
    print("输入问题开始咨询；输入 exit 退出。\n")
    while True:
        try:
            question = input("你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见。")
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit", "退出", "q"}:
            print("再见。")
            break

        result = answer(question, session_id=SESSION_ID)
        _print_guide(result)


if __name__ == "__main__":
    main()
