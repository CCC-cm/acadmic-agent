# -*- coding: utf-8 -*-
"""问答核心：检索增强、结构化输出、校验与拒答兜底。"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import ollama

from src.schemas import ServiceGuide, Advisory
from src.knowledge.retrieval_service import (
    get_retrieval_service,
    get_reference_retrieval_service,
)
from src.orchestration.schema_critic import validate_service_guide
from src.orchestration.session_log import SessionRecorder
from src.orchestration.memory import get_memory
from src.service.llm_compat import CompatEngine
from src import config

_ollama = config.ollama_config()
_rag = config.rag_config()
_compat = config.openai_compat_config()
CHAT_MODEL_ID = _ollama["chat_model"]
OLLAMA_HOST = _ollama["host"]

SYSTEM_PROMPT = """你是给学生、家长答疑的教务助手，只根据下面给的“政策依据”回答，别拿自己记得的旧政策或常识瞎猜。

先判断问题属于哪一类：
- reply_type="policy"（政策问答）：问“是什么、为什么、有什么条件、怎么规定、怎么算、政策口径”这类知识问题。answer_summary 先用一两句话给结论，再附上政策依据；不用列办理材料和步骤。
- reply_type="guide"（办事指引）：问“怎么办、怎么申请、流程、要什么材料、手续、去哪办、找谁办”这类办事问题。在 required_materials、steps、responsible_dept、time_limit 里写清楚流程，材料和步骤都要能在政策依据里找到。

注意：
1. 结论、材料、步骤、部门、时限都得在政策依据里有出处，引用要能对回原文。
2. 时限只写政策依据里明确写了的；没写就把 time_limit 留空，不许自己估。
3. 如果依据和问题对不上、查不到现行规定，或者不同年级/版本说法冲突判不准：coverage 填 not_covered，final_status 填 escalate_human，answer_summary 写“未查到现行统一口径，以教务处最新通知为准”，材料和步骤留空。
4. 你只做咨询和引导，不替学生交申请，也不保证审批结果或录取结论。
5. 输出必须是符合给定 schema 的 JSON，JSON 之外别写别的解释。"""

# 办事诉求关键词，服务端兜底分类
_GUIDE_KEYWORDS = [
    "怎么办", "怎么申请", "如何申请", "如何办理", "怎么办理", "流程", "手续",
    "材料", "步骤", "申请条件", "去哪办", "找谁", "哪个部门", "去哪里",
    "转专业申请", "申请转专业", "请假手续", "补办", "办理", "提交", "申报",
]
_POLICY_KEYWORDS = [
    "是什么", "为什么", "什么条件", "规定", "标准", "比例", "金额", "多少",
    "怎么算", "计算", "绩点", "政策", "口径", "能否", "可不可以", "资格",
]


def classify_reply_type(question: str, guide: Optional[Dict[str, Any]] = None) -> str:
    """判定回复类型，优先模型输出，否则按关键词兜底。"""
    model_type = (guide or {}).get("reply_type")
    if model_type in ("policy", "guide"):
        return model_type

    q = question.strip()
    if any(keyword in q for keyword in _GUIDE_KEYWORDS):
        return "guide"
    return "policy"

JSON_SCHEMA = ServiceGuide.model_json_schema()


def _build_prompt(question: str, context: str) -> str:
    if context.strip():
        return (
            f"【用户问题】\n{question}\n\n"
            f"【政策依据】\n{context}\n\n"
            "按上面的政策依据，照 schema 输出结构化结果。citations 里的 quote 必须是政策依据原文，"
            "section 填对应章节/段落名，doc 填文件名。"
        )
    return (
        f"【用户问题】\n{question}\n\n"
        "【政策依据】\n没查到相关的现行政策依据。\n\n"
        "按 schema 输出：coverage=not_covered，final_status=escalate_human，"
        "answer_summary 写未查到现行统一口径、以教务处最新通知为准，材料和步骤留空，citations 为空列表。"
    )


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """从模型输出中提取 JSON 对象，兼容代码块包裹与截断。"""
    if not text:
        return None
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    raw = match.group(0)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    # 截断兜底：按未闭合的 { } [ ] 补齐，去掉悬空的键值/字符串
    repaired = _repair_truncated_json(raw)
    if repaired is None:
        return None
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        return None


def _repair_truncated_json(raw: str) -> Optional[str]:
    """对被生成长度截断的 JSON 做最小闭合修复。"""
    stack: list[str] = []
    in_str = False
    escape = False
    for ch in raw:
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if stack:
                stack.pop()
    if in_str:
        raw = raw.rstrip()
        if raw.endswith("\\"):
            raw = raw[:-1]
        raw += '"'
    # 截在悬空键值（最后一个 : 后缺值）时，丢弃该键
    cleaned = raw
    if stack:
        depth = len(stack)
        closing = "".join("}" if c == "{" else "]" for c in reversed(stack))
        candidate = cleaned + closing
        try:
            json.loads(candidate)
            return candidate
        except json.JSONDecodeError:
            return None
    return cleaned


def _coerce_payload(payload: Dict[str, Any], question: str) -> Dict[str, Any]:
    """归一化模型输出，补全字段、修正枚举、剔除多余键。"""
    raw_steps = payload.get("steps") or []
    steps: List[str] = []
    for item in raw_steps:
        if isinstance(item, str):
            steps.append(item)
        elif isinstance(item, dict):
            step_text = item.get("step") or item.get("text") or ""
            if step_text:
                steps.append(str(step_text))

    reply_type = payload.get("reply_type")
    if reply_type not in ("policy", "guide"):
        reply_type = classify_reply_type(question)

    coerced: Dict[str, Any] = {
        "question": question,
        "reply_type": reply_type,
        "answer_summary": payload.get("answer_summary") or "",
        "required_materials": payload.get("required_materials") or [],
        "steps": steps,
        "responsible_dept": payload.get("responsible_dept") or "需人工核实",
        "time_limit": payload.get("time_limit") or "",
        "citations": payload.get("citations") or [],
        "coverage": payload.get("coverage") or "not_covered",
        "final_status": payload.get("final_status") or "escalate_human",
    }

    if coerced["final_status"] not in ("answered", "escalate_human"):
        coerced["final_status"] = "escalate_human"
    if coerced["coverage"] not in ("covered", "not_covered"):
        coerced["coverage"] = "not_covered"

    materials = coerced["required_materials"]
    cleaned_materials: List[str] = []
    for item in materials:
        if isinstance(item, str):
            cleaned_materials.append(item)
        elif isinstance(item, dict):
            mat = item.get("material") or item.get("text") or ""
            if mat:
                cleaned_materials.append(str(mat))
    coerced["required_materials"] = cleaned_materials
    return coerced


def _normalize_text(text: str) -> str:
    """去除空白与标点，便于引文逐字比对。"""
    if not text:
        return ""
    return re.sub(r"[\s\W_]+", "", text.lower())


def _validate_citations(
    citations: List[Dict[str, Any]], hits: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """只保留能在命中分块原文中逐字找到的引用，丢弃模型编造的摘录。"""
    valid: List[Dict[str, Any]] = []
    for cite in citations:
        if not isinstance(cite, dict):
            continue
        doc = (cite.get("doc") or "").strip()
        section = (cite.get("section") or "").strip()
        quote = (cite.get("quote") or "").strip()
        if not quote or len(_normalize_text(quote)) < 3:
            continue
        matched = [h for h in hits if h.get("source_file") == doc]
        if section:
            section_match = [h for h in matched if h.get("section") == section]
            if section_match:
                matched = section_match
        if not matched:
            continue
        norm_quote = _normalize_text(quote)
        if any(norm_quote in _normalize_text(h.get("content", "")) for h in matched):
            valid.append({"doc": doc, "section": section, "quote": quote})
    return valid


def retrieve_only(question: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """仅做政策检索，返回命中分块（供评估矩阵判定文档命中）。"""
    retrieval = get_retrieval_service(top_k=top_k)
    return retrieval.search(question, top_k=top_k)


ADVISORY_DISCLAIMER = (
    "下面是国家通用规定要点或其他高校公开办法的参考整理，不是本校现行规定，"
    "仅供参考；具体怎么办以教务处最新通知为准。"
)


def _extract_advisory_items(context: str) -> tuple[List[str], List[str]]:
    """从参考材料中提炼通用材料与办理环节；失败时返回空列表。"""
    try:
        client = ollama.Client(host=OLLAMA_HOST, timeout=30)
        response = client.chat(
            model=CHAT_MODEL_ID,
            messages=[
                {
                    "role": "system",
                    "content": "你是学生事务参考助手。只根据给的参考材料，整理出通用申请材料清单和办理环节，"
                    "别编材料名称或时限；输出 JSON：{\"materials\":[...],\"steps\":[...]}。",
                },
                {"role": "user", "content": f"【参考材料】\n{context}"},
            ],
            options={"temperature": 0.2, "num_predict": 512},
        )
        payload = _extract_json(response.message.content or "")
        if payload:
            materials = [
                str(x) for x in (payload.get("materials") or [])
                if isinstance(x, str) and x.strip()
            ]
            steps = [
                str(x) for x in (payload.get("steps") or [])
                if isinstance(x, str) and x.strip()
            ]
            if materials or steps:
                return materials, steps
    except Exception:
        pass
    return _parse_advisory_fallback(context)


def _parse_advisory_fallback(context: str) -> tuple[List[str], List[str]]:
    """规则兜底：从参考材料的条目行中解析常见材料与办理环节。"""
    materials: List[str] = []
    steps: List[str] = []
    current_heading = ""
    for line in context.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#") or s.startswith("【依据") or re.match(r"^第[一二三四五六七八九十百零〇\d]+[章节条]", s):
            current_heading = s
            continue
        item = re.sub(r"^[-•·]\s+|^\d+[.、]\s+", "", s)
        if len(item) < 4:
            continue
        if any(k in current_heading for k in ("材料", "申请条件")):
            materials.append(item)
        elif any(k in current_heading for k in ("环节", "流程", "程序", "步骤")):
            steps.append(item)
    return materials[:6], steps[:6]


def _build_advisory(
    guide: ServiceGuide, query: str, service_status: Optional[str]
) -> Optional[Advisory]:
    """本校无依据时，从参考通道提炼非本校参考建议；参考命中不进入本校引用。"""
    if service_status == "unavailable" or guide.coverage == "covered":
        return None
    ref_service = get_reference_retrieval_service(top_k=3)
    ref_hits = ref_service.search(query, top_k=3)
    if not ref_hits:
        return Advisory(available=False)
    context = ref_service.build_context(query, top_k=3)
    materials, steps = _extract_advisory_items(context)
    sources = sorted({h["source_file"] for h in ref_hits})
    return Advisory(
        available=True,
        materials=materials,
        steps=steps,
        sources=sources,
        disclaimer=ADVISORY_DISCLAIMER,
    )


def _fallback_guide(question: str) -> ServiceGuide:
    """查不到依据或解析失败时，返回拒答结构。"""
    return ServiceGuide(
        question=question,
        reply_type=classify_reply_type(question),
        answer_summary="未查到现行统一口径，以教务处最新通知为准。",
        required_materials=[],
        steps=[],
        responsible_dept="教务处（需人工核实）",
        time_limit="",
        citations=[],
        coverage="not_covered",
        final_status="escalate_human",
    )


def answer(
    question: str,
    top_k: int = 5,
    link_type: str = "fixed_rag",
    session_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
    persist_session: bool = True,
) -> Dict[str, Any]:
    """作答并返回结构化结果、引用与检索命中。persist_session=False 时不写会话目录。"""
    recorder = SessionRecorder(session_id=session_id, link_type=link_type)
    session_id = recorder.session_id
    memory = get_memory(session_id)

    prior_turns = memory.recent_turns(3)
    search_query = _resolve_search_query(question, prior_turns)

    service_status = "ok"
    service_error: Optional[str] = None
    hits: List[Dict[str, Any]] = []
    context = ""
    try:
        retrieval = get_retrieval_service(top_k=top_k)
        hits = retrieval.search(search_query, top_k=top_k)
        context = retrieval.build_context(search_query, top_k=top_k)
    except Exception as exc:
        service_error = f"检索服务异常：{exc}"
        recorder.log("retrieval_error", error=str(exc))

    recorder.log("query_resolved", original=question, resolved=search_query)
    recorder.log("retrieved", hits=[{"source_file": h["source_file"],
                                   "section": h.get("section"),
                                   "similarity": h.get("similarity")} for h in hits])

    recalled_history = history if history is not None else memory.recall(question)
    recorder.log("memory_recall", turns=len(recalled_history) // 2)

    raw_text = ""
    guide: Optional[ServiceGuide] = None
    verified = False

    try:
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
        ]
        if recalled_history:
            messages.extend(recalled_history)
        messages.append({"role": "user", "content": _build_prompt(question, context)})

        # 启用且填全了云端配置才走兼容服务，否则用本地 Ollama
        use_compat = bool(_compat["enabled"] and _compat["base_url"] and _compat["model"])
        for attempt in range(2):
            try:
                if use_compat:
                    ok, content, _usage, msg = CompatEngine.chat(
                        base_url=_compat["base_url"],
                        api_key=_compat["api_key"],
                        model_name=_compat["model"],
                        messages=messages,
                        temperature=0.2,
                    )
                    if not ok:
                        raise RuntimeError(msg)
                    raw_text = content
                else:
                    client = ollama.Client(host=OLLAMA_HOST, timeout=60)
                    response = client.chat(
                        model=CHAT_MODEL_ID,
                        messages=messages,
                        format=JSON_SCHEMA,
                        options={"temperature": 0.2, "num_predict": 1024},
                    )
                    raw_text = response.message.content or ""
                payload = _extract_json(raw_text)
                if payload is not None:
                    coerced = _coerce_payload(payload, question)
                    # 引文一致性校验：剔除无法回溯到原文的摘录
                    coerced["citations"] = _validate_citations(
                        coerced["citations"], hits
                    )
                    verdict = validate_service_guide(coerced)
                    if verdict["approved"]:
                        guide = ServiceGuide.model_validate(coerced)
                        guide.reply_type = classify_reply_type(question, guide.model_dump())
                        verified = True
                recorder.log("model_response", verified=verified, raw=raw_text, attempt=attempt + 1)
                break
            except Exception as exc:
                service_error = f"模型调用异常：{exc}"
                raw_text = raw_text or f"模型调用异常：{exc}"
                recorder.log("model_error", error=str(exc), attempt=attempt + 1)
    except Exception as exc:
        service_error = f"模型服务不可用：{exc}"

    if guide is None:
        if service_error:
            service_status = "unavailable"
            guide = ServiceGuide(
                question=question,
                reply_type=classify_reply_type(question),
                answer_summary="教务助手暂不可用，模型或检索服务未启动/响应超时，请稍后再试。",
                required_materials=[],
                steps=[],
                responsible_dept="教务处（需人工核实）",
                time_limit="",
                citations=[],
                coverage="not_covered",
                final_status="escalate_human",
            )
        else:
            guide = _fallback_guide(question)

    if service_status != "unavailable":
        _normalize_coverage(guide, question=question, hits=hits, resolve_query=search_query)

    guide.advisory = _build_advisory(guide, search_query, service_status)
    recorder.log("advisory", available=bool(guide.advisory and guide.advisory.available))

    memory.add(
        question=question,
        answer_summary=guide.answer_summary,
        citations=[c.model_dump() for c in guide.citations],
    )

    record = recorder.finish(
        question=question,
        hits=hits,
        guide=guide.model_dump(),
        verified=verified,
        raw=raw_text,
        extra={"link_type": link_type, "service_status": service_status},
        persist=persist_session,
    )

    return {
        "guide": guide.model_dump(),
        "citations": guide.citations,
        "hits": hits,
        "verified": verified,
        "raw": raw_text,
        "session_id": record["session_id"],
        "link_type": link_type,
        "service_status": service_status,
    }


# 强相关相似度阈值
STRONG_SIMILARITY = _rag["strong_similarity"]

# 问题主题到文档类别的关键词映射
_CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "major_transfer": ["转专业", "转入", "转出"],
    "graduation": ["毕业", "结业", "学位", "毕业证", "学位授予"],
    "scholarship": ["奖学金", "助学金", "励志", "困难补助", "资助", "奖助"],
    "student_status": ["学籍", "休学", "退学", "请假", "考勤", "辅修", "复学", "在读证明",
                       "绩点", "学分绩", "gpa", "成绩计算", "绩点计算", "入学", "注册"],
    "campus_locations": ["教室", "教学楼", "楼栋", "找教室", "校园地点"],
}


def _topic_terms(text: str) -> List[str]:
    """提取文本中出现的政策主题关键词（用于追问补全），剔除办事泛词。"""
    terms: List[str] = []
    for keywords in _CATEGORY_KEYWORDS.values():
        for k in keywords:
            if not k or k in _GUIDE_KEYWORDS or k not in text or k in terms:
                continue
            terms.append(k)
    return terms


def _resolve_search_query(
    question: str, prior_turns: Optional[List[Dict[str, Any]]]
) -> str:
    """省略式追问：回溯最近一个带主题的历史轮次，把主题并入检索词。"""
    if not prior_turns:
        return question
    if _topic_terms(question):
        return question
    for turn in reversed(prior_turns):  # 由近及远找带主题的历史轮次
        topic = _topic_terms(turn.get("question", ""))
        if topic:
            return f"{' '.join(topic)} {question}"
    latest = (prior_turns[-1].get("question") or "").strip()
    return f"{latest} {question}" if latest else question


# 库内不覆盖的主题关键词
_OUT_OF_SCOPE_KEYWORDS = [
    "宿舍", "研究生", "学费减免", "助学贷款", "校园网", "宽带", "报修",
    "宿舍申请", "创业学分", "竞赛兑换学分",
]


def _category_matches(question: str, hits: List[Dict[str, Any]]) -> bool:
    """判断命中类别是否与问题主题相关。"""
    q = question.lower()
    if any(k in q for k in _OUT_OF_SCOPE_KEYWORDS):
        return False
    matched_categories = set()
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(k.lower() in q for k in keywords):
            matched_categories.add(category)
    if not matched_categories:
        return True  # 问题主题无法归类时，不做类别过滤
    hit_categories = {h.get("category") for h in hits}
    return bool(matched_categories & hit_categories)


_GRADE_PATTERN = re.compile(r"(20\d{2})\s*级")


def _version_mismatch(question: str, hits: List[Dict[str, Any]]) -> bool:
    """版本/年级存疑：点名年级但库内无对应口径时判冲突。"""
    grades = set(_GRADE_PATTERN.findall(question))
    if not grades:
        return False
    for h in hits:
        hit_grade = str(h.get("applicable_grade") or "")
        if any(g in hit_grade for g in grades):
            return False
    return True


def _normalize_coverage(
    guide: ServiceGuide,
    question: str,
    hits: List[Dict[str, Any]],
    resolve_query: Optional[str] = None,
) -> None:
    """服务端兜底：纠正覆盖状态，强相关放行，其余强制拒答。"""
    check_text = resolve_query or question
    version_conflict = _version_mismatch(check_text, hits)
    category_match = _category_matches(check_text, hits)
    strong_hit = any(
        (h.get("similarity") or 0) >= STRONG_SIMILARITY for h in hits
    )
    reject_summary = "未查到现行统一口径，以教务处最新通知为准"
    if strong_hit and not version_conflict and category_match:
        guide.coverage = "covered"
        guide.final_status = "answered"
        if not guide.answer_summary or guide.answer_summary.strip() == reject_summary:
            guide.answer_summary = "按现行教务政策可以办，具体见下面的材料、步骤和政策引用。"
    else:
        guide.citations = []
        guide.steps = []
        guide.coverage = "not_covered"
        guide.final_status = "escalate_human"
        guide.answer_summary = reject_summary + "。"
