# -*- coding: utf-8 -*-
"""提示词服务测试：新建、读取、更新、删除。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.service import prompt_service


def test_save_and_get():
    record = prompt_service.save_prompt(
        title="测试任务", content="## 目标\n测试正文", summary="摘要", tags=["测试"]
    )
    try:
        assert record is not None
        fetched = prompt_service.get_prompt(record["task_id"])
        assert fetched["title"] == "测试任务"
        assert "测试正文" in fetched["content"]
    finally:
        prompt_service.delete_prompt(record["task_id"])
    return record["task_id"]


def test_update_and_delete():
    task_id = test_save_and_get()
    updated = prompt_service.save_prompt(
        title="测试任务改", content="更新正文", task_id=task_id
    )
    try:
        assert updated["title"] == "测试任务改"
    finally:
        assert prompt_service.delete_prompt(task_id) is True


if __name__ == "__main__":
    test_save_and_get()
    test_update_and_delete()
    print("test_prompt_service 全部通过")
