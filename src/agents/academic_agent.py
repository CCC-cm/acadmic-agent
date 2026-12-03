# -*- coding: utf-8 -*-
"""Agent 工厂：装配知识库与本地对话模型。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agentica import Agent
from agentica.knowledge import Knowledge
from agentica.model.ollama.chat import Ollama
from agentica.vectordb.memory_vectordb import InMemoryVectorDb

from src.knowledge.ollama_embed_compat import OllamaCompatEmbedding
from src import config

_ollama = config.ollama_config()
CHAT_MODEL_ID = _ollama["chat_model"]
EMBED_MODEL_ID = _ollama["embed_model"]
OLLAMA_HOST = _ollama["host"]


def _build_knowledge(num_documents: int = 5) -> Knowledge:
    """基于已有分块构建带本地向量库的 Knowledge。"""
    from src.knowledge.knowledge_base import AcademicKnowledgeBase

    kb = AcademicKnowledgeBase()
    documents = kb.load_chunks()

    embedder = OllamaCompatEmbedding(
        model=EMBED_MODEL_ID,
        dimensions=768,
        host=OLLAMA_HOST,
    )

    vector_db = InMemoryVectorDb(embedding=embedder)
    vector_db.create()
    vector_db.insert(documents)

    knowledge = Knowledge(
        vector_db=vector_db,
        num_documents=num_documents,
        chunk=False,
    )
    knowledge.load_documents(documents=documents, skip_existing=False)
    return knowledge


def build_agent(
    num_documents: int = 5,
    enable_memory: bool = False,
) -> Agent:
    """构建问答 Agent。"""
    model = Ollama(
        id=CHAT_MODEL_ID,
        host=OLLAMA_HOST,
        options={"temperature": 0.3},
    )

    knowledge = _build_knowledge(num_documents=num_documents)

    instructions = [
        "你是给学生、家长答疑的教务助手，只根据检索到的教务政策文档回答。",
        "引用政策时要标清文件名和章节/段落，引用内容得能对回原文。",
        "办事问题整理成：所需材料、办理步骤（按顺序）、责任部门、办理时限。",
        "时限只能写政策原文里有的；原文没写就把 time_limit 留空，不许自己估。",
        "如果查不到现行依据，或者不同年级/版本说法冲突判不准，别凭记忆答，"
        "也别拿旧文件冒充现行规定；要说“未查到现行统一口径，以教务处最新通知为准”，并转人工。",
        "你只做咨询和引导，不替学生交申请，也不保证审批结果或录取结论。",
        "用简体中文回答。",
    ]

    agent = Agent(
        model=model,
        name="academic-policy-agent",
        description="教务政策问答与办事引导助手",
        instructions=instructions,
        knowledge=knowledge,
        add_history_to_context=enable_memory,
        debug=False,
    )
    agent.update_model()
    return agent
