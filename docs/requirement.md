# 需求跟踪表（requirement）

> 对照《功能需求说明书（选题 B）》FR-B1～B11。状态：已落地 / 部分落地 / 未做。落盘位置为代码或产物路径。

| 编号 | 任务 | 来源 FRD | 状态 | 落盘位置 | 备注 |
|---|---|---|---|---|---|
| B1 | Agentic RAG 检索，答复附文件名 + 段落引用，可逐字回溯 | FR-B1 | 已落地 | `src/knowledge/retrieval_service.py`、`src/agents/qa_service.py`、`src/schemas/models.py` | 固定 RAG 保底；Agentic 链路作对照，3B 模型工具触发不稳定 |
| B2 | 结构化办事引导 `ServiceGuide`，SchemaCritic 校验 | FR-B2 | 已落地 | `src/schemas/models.py`、`src/orchestration/schema_critic.py` | 字段缺失 / 枚举错填服务端容错归一化 |
| B3 | 政策未覆盖 / 版本冲突正确拒答，不用旧版冒充现行 | FR-B3 | 已落地 | `src/agents/qa_service.py`、`src/knowledge/retrieval_service.py` | 固定拒答话术：未查到现行统一口径，以教务处通知为准 |
| B4 | 只答不办：无提交动作、不承诺结果 | FR-B4 | 已落地 | 全链路接口白名单 | 对外仅只读检索工具，无申请 / 审批通道 |
| B5 | 运行留痕 ≥3 次，含 ≥1 条查无依据反例 | FR-B5 | 已落地 | `outputs/sessions/*.jsonl`、`src/orchestration/session_log.py` | 评估调用不落会话目录 |
| B6 | 评估集 ≥10 条（含 ≥2 无答案），五维度 + 双链路成本 / 延迟对比 | FR-B6 | 已落地 | `data/evaluation/eval_questions.jsonl`、`scripts/run_evaluation.py`、`outputs/evaluation/` | 21 条，含 6 条无答案 / 版本冲突反例 |
| B7 | 同问题不同年级版本命中正确文档（冲突样例验证） | FR-B7 | 已落地 | `src/knowledge/source_loader.py`、`knowledge_builder.py`、`retrieval_service.py` | 分块带 `policy_year / applicable_grade / campus` 标签 |
| B8 | 只读教务查询：鉴权 + 脱敏 + 超时异常 | FR-B8 | 部分落地 | `src/service/edu_query_service.py`、`src/controllers/edu_controller.py`、`data/edu_records.json` | 数据源为本地模拟库；接真实内网系统时仅替换读取实现 |
| B9 | 跨会话记忆，只召回相关 top-k | FR-B9 | 已落地 | `src/orchestration/memory.py` | 自研 `ConversationMemory` + 向量召回；未替换为 Agentica 原生 Workspace 原语 |
| B10 | 唯一 `session_id`，Session Log 还原答错 / 查无链路 | FR-B10 | 已落地 | `src/orchestration/session_log.py`、`outputs/sessions/` | 记录检索命中、记忆召回、模型响应、异常与耗时 |
| B11 | 选型说明：为何不全量默认工具、白名单依据 | FR-B11 | 已落地 | `docs/技术选型说明.md`、`docs/agent_rules.md` | 对外仅暴露只读检索工具 |

## 附加能力（任务书外补充）

| 编号 | 任务 | 状态 | 落盘位置 | 备注 |
|---|---|---|---|---|
| F1 | 参考资料双通道：国家要点 + 他校样例，独立索引，拒答时附分离参考建议 | 已落地 | `data/references/`、`src/service/`、前端 `index.html` | 参考命中不进本校 citations，带免责声明 |
| F2 | 多轮追问指代消解：历史主题并入检索词 | 已落地 | `src/orchestration/memory.py`、`src/agents/qa_service.py` | 留痕 `query_resolved` 事件 |
| F3 | 人脸登录与后台绑定链路（YOLOv8 单类别权重，缺权重时降级密码登录） | 已落地 | `src/service/face.py`、`src/models/face.py`、`src/controllers/auth_controller.py`、`database/`、`workspace/faces/` | 已就位 `best1.pt`（`face_cm`）并绑定 admin；ultralytics 8.4.225 已装，torch 复用系统 CPU 版；模型加载与识别实跑通过 |
| F4 | OpenAI 兼容对话引擎（已接入，可切换本地 / 外部） | 已落地 | `src/service/llm_compat.py`、`.env.example`、`src/config.py`、`src/agents/qa_service.py` | 默认走本地 Ollama；经 `.env` 切换外部 OpenAI 范式服务；当前本机代理 `smart-chat` 实测可用；密钥只存本机 .env，不入库、不进日志 |
| F5 | 语音识别（STT）与语音合成（TTS） | 已落地 | `src/views/templates/index.html` | 浏览器 Web Speech API：SpeechRecognition（zh-CN）麦克风转文字、SpeechSynthesis（zh-CN）朗读答复；无需后端语音模型与密钥 |

## 已知待办 / 取舍

- B9 / B10 当前用自研记忆与留痕模块，未替换为 Agentica 原生 `Workspace / WorkspaceMemoryConfig / SessionLog` 原语；功能等价，视评分要求再迁移。
- B8 未接真实教务系统（内网 / VPN / 验证码 / 加密，无公开 API）。
- `best1.pt` 仅识别其训练样本对应的身份；更换登录人需重新训练对应权重或在后台改绑。
