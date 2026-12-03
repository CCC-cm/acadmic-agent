# 架构说明（architecture）

> 本文件随实现维护；改动分层、链路或数据流后同步更新。框架基线 Agentica 1.5.1，后端 FastAPI + Uvicorn，前端原生 HTML / JS。

## 1. 分层总览

```
浏览器（views/templates + static）
        │  /api/* JSON
controllers/   参数解析、鉴权、响应组装
        │
service/       业务规则、检索编排、外部调用、留痕
        │
models/        DTO 与本地仓储（账号、人脸绑定 JSON）
schemas/       ServiceGuide / Citation / Advisory 结构化模型与校验
        │
knowledge/     资料加载、分块、向量检索、同义词扩展
orchestration/ 跨会话记忆、SchemaCritic 校验、会话日志
agents/        问答编排、Agentic 对照链路
```

依赖方向单向向下：`controllers → service → models/knowledge/orchestration → schemas`；服务层不导入控制器，视图层不导入后端 Python。

## 2. 配置与运行

- 配置统一由 `src/config.py` 读取，解析顺序 `.env → 系统环境变量 → 内置默认值`；分组：`app_config / ollama_config / rag_config / edu_query_config / face_config / openai_compat_config`。
- 启动：`uvicorn src.application:app --host 127.0.0.1 --port 8000`（`run_web.bat / run_web.ps1`）。
- 对话模型默认走本机 Ollama `qwen2.5:3b`，嵌入模型 `quentinz/bge-base-zh-v1.5`（768 维）走本机 Ollama `http://127.0.0.1:11434`；问答链路同时接入 OpenAI 兼容对话引擎，可在 `.env` 切换外部兼容服务。

## 3. 问答链路（固定 RAG 保底）

1. 前端提交问题 → `qa_controller` → `qa_service.answer()`；
2. 追问消解：`memory.recent_turns()` 回溯最近带主题的历史轮次，把主题词并入检索 query，剔除办事泛词；
3. 同义词扩展 → 本校政策库向量检索（`retrieval_service`，余弦相似度阈值 0.63，强相关 0.65）；
4. 类别相关性 + 版本 / 年级冲突判定；命中不足或冲突 → 拒答兜底（`not_covered / escalate_human`），清空臆造引用；
5. 命中分块拼入提示词 → 对话模型（本地 Ollama 或 `.env` 指定的兼容服务）生成 → Pydantic / SchemaCritic 校验与容错归一化；
6. 结构化答复 `ServiceGuide`：结论、材料、步骤、责任部门、时限、引文、覆盖状态、处理状态；
7. 本校未覆盖时，再走参考通道（独立索引 `reference_chunks.jsonl`）生成 `Advisory` 参考建议，不进本校引文；
8. 全程写会话日志（`session_id`、检索命中、记忆召回、响应、异常、耗时、链路类型）。

## 4. 双链路对照（B6）

- **固定 RAG（fixed_rag）**：服务端确定性检索一次 + 生成一次，不依赖模型工具调用，引用可回溯；
- **Agentic RAG（agentic_rag）**：Agentica Agent 自主决定是否调用检索工具；3B 本地模型工具触发率低，作对照链路；
- 评估脚本对两条链路分别记录工具调用、文档命中、引用准确、字段合法、拒答恰当五维度，汇总成本 / 延迟，落盘 `outputs/evaluation/`。

## 5. 数据与存储

| 数据 | 位置 | 读写 |
|---|---|---|
| 本校政策分块 | `outputs/knowledge_chunks.jsonl` | 重建生成，检索只读 |
| 参考资料分块 | `outputs/reference_chunks.jsonl` | 重建生成，检索只读 |
| 账号表 | `data/accounts.json` | 后台增删 / 启停 |
| 人脸绑定 | `data/face_bindings.json` | 后台绑定 / 解绑 |
| 教务模拟库 | `data/edu_records.json` | 只读查询 |
| 评估集 | `data/evaluation/eval_questions.jsonl` | 只读 |
| 会话留痕 | `outputs/sessions/*.jsonl` | 追加写，复盘只读 |
| 人脸权重 / 样张 | `database/best*.pt`、`workspace/faces/` | 自备 / 程序写入 |

向量库为内存库（`InMemoryVectorDb` + 余弦相似度），分块规模百级；后续增长可替换持久化库，检索接口不变。

## 6. 鉴权与安全

- 登录签发会话令牌；`auth_deps` 按角色鉴权，后台 / 提示词管理仅管理员；
- B8 教务查询强制登录：学生仅查本人学号，管理员可查任意；学号 / 姓名 / 身份证号在答复与审计日志中脱敏；3 秒超时与异常结构化返回，越权 403；
- 对外仅暴露只读检索工具，无写操作、申请提交或审批接口；
- 可选外部服务密钥只存本机 `.env`，不入库、不进日志与答复。

## 7. 已知限制

- 3B 模型长文归纳与工具调用稳定性弱于大模型；
- 内存库重启后需重新载入分块；
- 人脸链路已接入 YOLOv8 单类别权重与 `ultralytics / torch`；权重或依赖缺失时降级密码登录；
- 教务数据源为本地模拟库，未接真实内网系统。
