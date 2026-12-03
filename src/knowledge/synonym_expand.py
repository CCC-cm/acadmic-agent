# -*- coding: utf-8 -*-
"""口语 / 同义词归一：检索前把口语说法扩展为政策文本里的规范词。"""

from typing import Dict, List

# 同义词分组：任一说法命中，整组规范词并入检索文本，帮助口语化问题命中政策分块。
_SYNONYM_GROUPS: List[List[str]] = [
    ["挂科", "不及格", "没及格", "没过", "挂掉"],
    ["绩点", "gpa", "GPA", "学分绩点", "平均绩点", "成绩点数"],
    ["转专业", "转系", "转院", "换专业"],
    ["休学", "停学", "保留学籍"],
    ["复学", "复课", "返校读书"],
    ["退学", "辍学", "退学报退"],
    ["助学金", "困难补助", "国家资助", "帮扶补助"],
    ["奖学金", "励志奖学金", "国家奖学金"],
    ["请假", "考勤", "缺课", "旷课"],
    ["重修", "补考", "重学", "重新学习"],
    ["学位", "学士学位", "学位授予"],
    ["毕业", "结业", "毕业资格", "毕业证书"],
]

# 预编译：成员词 -> 整组规范词
_INDEX: Dict[str, List[str]] = {}
for _group in _SYNONYM_GROUPS:
    for _word in _group:
        _INDEX[_word.lower()] = _group


def expand_query(query: str) -> str:
    """返回原问题 + 命中同义词组的规范词，用于检索嵌入。"""
    if not query:
        return query
    q = query.lower()
    extras: List[str] = []
    for word, group in _INDEX.items():
        if word in q and word not in extras:
            extras.extend(group)
    if not extras:
        return query
    # 去重保序
    seen = set()
    uniq = [w for w in extras if not (w.lower() in seen or seen.add(w.lower()))]
    return f"{query} {' '.join(uniq)}"
