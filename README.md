# 教务政策问答与办事引导智能体（选题 B）

面向学生与家长的校内教务政策问答、办事引导助手。基于 **Agentica 1.5.1** 框架，
本地 Ollama 提供对话与向量模型，检索增强生成（RAG），输出结构化引导清单并附政策引用。

> 定位边界：只做咨询与引导，**不替学生提交申请，不承诺任何审批结果或录取结论**。

## 一、功能概览

- 政策文档灌入本地向量库，按问题做中文语义检索；
- 对话模型依据检索到的政策原文作答，输出结论、所需材料、办理步骤、责任部门、办理时限；
- **两类回复区分**：政策问答（知识型问题先给结论再附政策文件）与办事指引（给出材料、步骤、部门、时限的精细流程）；
- 每条答复附政策引用（文件名 + 章节 + 原文摘录），前端点击引用可弹窗查看完整原文片段；
- 覆盖转专业、学籍/请假/休学复学、绩点计算、毕业与学位授予、奖助政策等高频问题；
- 检索无现行依据、版本/年级口径冲突或主题不在知识库范围内时，明确拒答并提示转人工；
- 前台问答已接入**语音识别（浏览器 Web Speech API，麦克风转文字输入，zh-CN）**与**语音合成（浏览器 SpeechSynthesis，朗读答复，zh-CN）**；无需后端语音模型与密钥，Chrome/Edge 允许麦克风即可；
- **只读教务查询（B8）**：登录后按学号查学籍 / 成绩，学生仅可查本人、管理员可查任意；学号、姓名、身份证号一律脱敏，数据源超时 / 异常结构化返回，越权直接拒答，全程审计留痕；
- **答案可信校验**：引文必须能在命中政策分块中逐字回溯，否则剔除；模型/检索服务不可用与"政策未覆盖"明确区分，前者提示稍后再试并支持重试；
- **对话体验**：本地留存聊天记录（刷新不丢）、清空对话、复制回答、失败重试；回答下方给相关追问，点击继续提问；办事指引可打印导出；
- **检索增强**：多轮记忆按向量相似度召回；口语/同义词归一（挂科↔不及格↔重修、绩点↔GPA 等）提升口语化问题命中；
- **评估导出**：后台评估矩阵支持导出 CSV / JSON；页面做了窄屏响应式适配。
- 后台采用左侧分组目录 + 右侧分栏布局：模型引擎、知识库管理、会话管理、评估矩阵、账号管理分栏切换；
- 提供命令行问答与本地 Web 界面两种入口。

### 知识库现存官方文件（内江师范学院教务处 / 信息公开网现行文本）

| 分类 | 文件 | 文号 / 时间 |
|---|---|---|
| 学籍与学业 | 普通全日制学生学籍管理规定（修订） | 内师院发〔2024〕108 号，2024-09-01 执行 |
| 学籍与学业 | 课程重修管理办法（试行） | 内师教字〔2020〕84 号 |
| 学籍与学业 | 学分认定管理办法（修订） | 内师教字〔2023〕162 号 |
| 学籍与学业 | 课程免修管理办法（修订） | 内师教字〔2023〕161 号 |
| 转专业 | 普通全日制本科生转专业管理办法（修订） | 内师教字〔2026〕37 号 |
| 毕业与学位 | 普通全日制本科毕业生学士学位授予工作实施细则（修订） | 内师院发〔2025〕2 号 |
| 奖助学金 | 国家奖助学金评审办法（修订） | 内师院发〔2024〕64 号 |

> 后台「知识库管理 → 新增政策文件」可上传 PDF / MD / TXT 补充更多官方文件；上传后自动落盘、分块并进入检索库。

### 参考资料通道（非本校规定，与本校结论严格分离）

- 目录：`data/references/national/`（国家通用规定要点）、`data/references/peer/`（综合他校公开办法整理的样例）；分块落盘 `outputs/reference_chunks.jsonl`。
- 仅当本校政策库未覆盖时触发：答复仍判 `not_covered / escalate_human`，另起独立「参考建议」区块列出常见材料与办理环节，标注非本校规定；参考资料**不进入**本校政策引用（citations），不承诺审批结果。
- 参考文档头部需注明来源 URL、整理日期与「非本校规定：是」。

## 二、技术架构

```
┌──────────────┐   提问   ┌────────────────────────────────────────┐
│  Web / CLI   │ ───────▶ │ FastAPI 后端 (src/application.py)       │
└──────────────┘          │  controllers（路由控制器层）             │
                          │        │                               │
                          │        ▼                               │
                          │  service（业务服务层，薄封装编排）       │
                          │        │                               │
                          │        ▼                               │
                          │  qa_service（问答编排 + 结构化校验）      │
                          │        │                               │
                          │        ▼                               │
                          │  retrieval_service（向量检索 + 阈值过滤）│
                          │        │                               │
                          │        ▼                               │
                          │  Ollama 嵌入模型 bge-base-zh-v1.5       │
                          │  Ollama 对话模型 qwen2.5:3b             │
                          └────────────────────────────────────────┘
```

- **嵌入模型**：`quentinz/bge-base-zh-v1.5`（768 维，中文向量）
- **对话模型**：`qwen2.5:3b`（本地 Ollama）
- **结构化校验**：Pydantic 模型 `ServiceGuide` + SchemaCritic 等价校验
- **向量库**：内存向量库（InMemoryVectorDb，余弦相似度）

## 三、环境准备

### 1. 安装 Ollama 并拉取模型

```powershell
# 对话模型
ollama pull qwen2.5:3b
# 中文向量模型
ollama pull quentinz/bge-base-zh-v1.5
```

> 拉取模型若被代理 TUN 分流拦截（报 `198.18.0.x` / max retries），请先退出代理或放行
> `registry.ollama.ai`、`*.r2.cloudflarestorage.com`。

### 2. 安装 Python 依赖

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. 配置（可选）

```powershell
# 复制配置示例，按需修改；默认值已可本地运行，不改也能启动
Copy-Item .env.example .env
```

### 4. 构建政策知识库（分块已生成时可跳过）

```powershell
.venv\Scripts\python.exe src\knowledge\knowledge_builder.py
```

## 四、启动方式

### Web 界面（推荐）

```powershell
# 方式一：脚本
.\run_web.bat        # 或 .\run_web.ps1

# 方式二：命令
.venv\Scripts\python.exe -m uvicorn src.application:app --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。演示账号：普通用户 `student / 123456`，管理员 `admin / admin123`。

### 角色与权限

- **普通用户（student）**：登录后仅可见问答咨询，不能访问后台看板与提示词栏目；
- **管理员（admin）**：额外可见「提示词任务」「后台看板」，并在后台管理账号（新增/停用/删除/人脸绑定）；
- 后台接口与页面均做了角色校验：普通用户直接访问后台接口返回 403，前端页面自动跳回问答页。

### 页面与功能入口

| 页面 | 路由 | 权限 | 说明 |
|---|---|---|---|
| 问答咨询 | `/` | 所有用户 | 政策问答与办事引导，多轮上下文；登录后可展开「学籍 / 成绩查询」 |
| 登录 | `/login` | 公开 | 用户名密码登录；含摄像头抓帧的人脸登录 |
| 提示词任务 | `/prompts` | 仅管理员 | 分任务提示词文档的查看、编辑、复制、增删 |
| 后台看板 | `/dashboard` | 仅管理员 | 评估矩阵、模型引擎与工具链、知识库管理、会话明细、账号管理 |

### 人脸识别（已接入并实跑可用）

- 登录页「人脸登录」摄像头抓帧提交，YOLOv8 单类别身份模型识别；后台账号弹窗选择权重、拍照绑定 / 解绑 / 查看样张；
- 已就位权重 `database/best1.pt`（类别 `face_cm`），模型加载与识别链路实跑通过；绑定关系落 `data/face_bindings.json`，样张落 `workspace/faces/`；
- 依赖：`ultralytics 8.4.225` 已装入 venv，`torch 2.15.0+cpu` 复用系统 Python（`D:\sw\python3.11`）；权重或依赖缺失时降级为密码登录并提示未就绪，不阻断登录。

### 外部兼容对话模型（已接入，可在本地 / 外部间切换）

- 问答链路已接入 OpenAI 范式兼容引擎（`src/service/llm_compat.py`）：`.env` 启用并填全 `BASE_URL / MODEL` 时走外部兼容服务，否则回退本地 Ollama `qwen2.5:3b`；嵌入向量始终走本地 Ollama `bge-base-zh-v1.5`。
- 当前经本机代理 `http://127.0.0.1:11435/v1`，模型 `smart-chat`，对话链路实测可用；外接其他 OpenAI 范式服务时，在 `.env` 填 `OPENAI_COMPAT_BASE_URL / OPENAI_COMPAT_API_KEY / OPENAI_COMPAT_MODEL`，密钥只存本机 `.env`，不入库、不进日志与答复。

### 命令行问答

```powershell
.venv\Scripts\python.exe scripts\cli_chat.py
```

### 运行评估集

```powershell
.venv\Scripts\python.exe scripts\run_evaluation.py
```

结果落盘到 `outputs/evaluation/`（含逐条记录与汇总指标）。

## 五、目录结构

```
academic-agent/
├── .env.example                     # 配置示例（复制为 .env；密钥不入库、不进日志）
├── data/
│   ├── policies/                     # 政策资料（官方现行文件 PDF + Markdown）
│   │   ├── major_transfer/            # 转专业管理办法（官方 PDF）
│   │   ├── student_status/             # 学籍管理规定（2024 修订，官方文本）
│   │   ├── graduation/                  # 学士学位授予工作实施细则（2025，官方文本）
│   │   ├── scholarship/               # 国家奖助学金评审办法（2024 修订，官方文本）
│   ├── references/                    # 参考资料通道（非本校规定，独立索引）
│   │   ├── national/                  # 国家通用规定要点
│   │   └── peer/                      # 他校常见材料与流程样例
│   ├── evaluation/eval_questions.jsonl   # 评估集（21 条，含无答案/版本冲突反例）
│   ├── accounts.json                # 本地账号表（角色/启用/绑定学号）
│   ├── face_bindings.json            # 人脸模型 ↔ 账号绑定关系
│   └── edu_records.json             # B8 只读模拟教务库（学籍/成绩；真实环境替换为只读数据源）
├── database/                        # 人脸身份模型权重 best*.pt（已就位 best1.pt；权重不随源码分发）
├── workspace/faces/                 # 人脸样张（程序写入）
├── docs/
│   ├── architecture.md              # 架构说明
│   ├── agent_rules.md               # 协作规则（分层/命名/配置与权限红线）
│   ├── codingPrompt.md              # 任务提示词连载（人类下达给 AI）
│   ├── requirement.md                # FRD 需求跟踪表
│   ├── 技术选型说明.md               # 框架/模型/向量库/检索拒答策略取舍
│   ├── CHANGELOG.md / tree.md / VERSION
│   └── prompts/                      # 网页可编辑的提示词任务稿（运行时生成）
├── src/
│   ├── application.py                # FastAPI 应用装配（入口）
│   ├── config.py                     # 配置读取（.env → 环境变量 → 默认值）
│   ├── controllers/                  # 控制器层：路由与请求编排
│   │   ├── qa_controller.py          # /api/ask 问答接口
│   │   ├── auth_controller.py         # 登录 / 人脸登录 / 身份 / 账号与人脸绑定管理
│   │   ├── prompt_controller.py       # 提示词任务 CRUD（管理员）
│   │   ├── dashboard_controller.py    # 评估 / 会话 / 知识库看板（管理员）
│   │   └── edu_controller.py          # B8 只读教务查询接口（/api/edu/record）
│   ├── service/                      # 业务服务层
│   │   ├── qa_service.py              # 问答业务薄封装
│   │   ├── prompt_service.py          # 提示词文档本地存取
│   │   ├── dashboard_service.py      # 看板数据汇总（含知识库/会话明细）
│   │   ├── auth_service.py            # 账号表 / 令牌 / 角色鉴权
│   │   ├── auth_deps.py              # 管理员依赖注入
│   │   ├── edu_query_service.py      # B8 只读教务查询：鉴权 / 脱敏 / 超时异常 / 审计留痕
│   │   ├── face.py                    # 人脸识别服务（权重懒加载 / 校验 / 样张落盘 / 降级）
│   │   └── llm_compat.py             # OpenAI 兼容对话引擎（已接入，可切换本地 / 外部）
│   ├── models/                       # DTO 请求/响应模型 + 本地仓储（face.py 绑定 JSON）
│   ├── views/                        # 前端视图层
│   │   ├── templates/                # index / login / prompts / dashboard
│   │   └── static/                   # 公共 CSS / JS / 校徽 logo.svg
│   ├── schemas/                      # ServiceGuide / Citation / Advisory 结构化模型
│   ├── knowledge/                    # 知识库：资料加载、分块、向量检索、嵌入适配
│   │   ├── source_loader.py           # PDF / Markdown / 纯文本统一加载
│   │   ├── knowledge_builder.py       # 文档切分与分块落盘
│   │   ├── retrieval_service.py       # 向量检索 + 阈值/类别过滤
│   │   └── knowledge_base.py          # 分块装载为 Agentica 文档
│   ├── orchestration/                # 校验、会话日志、跨会话记忆
│   └── agents/                       # Agent 装配、Agentic 链路、问答编排
├── tests/                            # 鉴权 / 人脸 / 提示词 / 结构化校验测试
├── scripts/
│   ├── cli_chat.py                   # 命令行问答入口
│   └── run_evaluation.py             # 双链路评估 + 对比矩阵
├── outputs/knowledge_chunks.jsonl    # 政策分块
├── outputs/reference_chunks.jsonl    # 参考资料分块
├── outputs/evaluation/               # 评估运行记录与对比表
├── outputs/sessions/                 # 各会话复盘日志（JSONL）
├── outputs/edu_query_log.jsonl       # B8 查询审计留痕（仅脱敏字段）
└── requirements.txt
```

## 六、需求验收对照

| 需求编号 | 要求 | 实现情况 |
|---|---|---|
| FR-B1 | Agentic RAG，答复带文件名 + 段落引用 | ✅ 检索命中分块，引用含文件名/章节/原文；前端可点开查看片段 |
| FR-B2 | 按 `ServiceGuide` 结构化输出，SchemaCritic 校验 | ✅ Pydantic 校验 + 容错归一化 |
| FR-B3 | 无依据/版本冲突正确拒答，不拿旧文件冒充现行 | ✅ 无命中、版本/年级冲突、主题不符均强制 `not_covered/escalate_human` |
| FR-B4 | 只答不办，无自动申请通道 | ✅ 仅咨询引导，无提交/审批动作 |
| FR-B5 | 多次运行留痕，含无答案反例 | ✅ 评估集 21 条（含 6 条无答案/版本冲突反例），记录落盘 |
| B6 | 评估集 + 固定 RAG 与 Agentic RAG 对比 | ✅ 双链路评估矩阵 + 成本/延迟对比，见 `outputs/evaluation/` |
| B7 | 版本冲突命中样例 | ✅ 问题点名特定年级而库内无对应口径时，按版本冲突拒答（`applicable_grade` 元数据校验） |
| B9 | 跨会话记忆，召回只取相关 top-k | ✅ `orchestration/memory.py`，按相关性召回最近历史 |
| B10 | 唯一 session_id + Session Log 复盘 | ✅ `orchestration/session_log.py`，链路事件落盘 JSONL |
| B11 | 选型说明：工具白名单依据 | ✅ 见 `docs/技术选型说明.md`，只读检索白名单与权限边界 |
| B8 | 只读教务查询：鉴权 + 脱敏 + 超时异常 | ✅ `/api/edu/record`；学生仅本人、管理员任意；学号/姓名/身份证脱敏；3 秒超时与数据源异常结构化返回；越权 403；审计落盘 |
| 两类回复 | 政策问答 / 办事指引 分开渲染 | ✅ `reply_type=policy/guide`，问答先结论后附文件，指引出精细流程 |
| 引用回溯 | 点击引用查看具体原文片段 | ✅ 前端弹窗展示文件名、章节、完整命中片段 |
| 后台知识库 | 文档清单 / 分块 / 章节 / 查看片段 / 检索测试 | ✅ 后台「知识库管理」区块 + `/api/dashboard/knowledge/*` |
| 后台上传 | 手动新增 PDF/MD/TXT 政策文件，自动分块入库并参与检索 | ✅ 后台「新增政策文件」+ `POST /api/dashboard/knowledge/documents/upload`；按分类归档、重名自动加序号、上传后重建分块并刷新内存检索缓存 |
| 后台会话 | 会话消息明细与引用回溯 | ✅ 后台「会话明细」+ `/api/dashboard/sessions/{id}/messages` |
| 后台引擎 | 模型引擎 / 工具链 / 链路状态卡片 | ✅ 后台「模型引擎与工具链」+ `/api/dashboard/system` |
| 语音能力 | 语音识别转文字输入、回答朗读 | ✅ 已接入浏览器 Web Speech API：麦克风 SpeechRecognition（zh-CN）转文字、SpeechSynthesis（zh-CN）朗读答复；无需后端语音模型与密钥 |
| 后台布局 | 左侧目录导航 + 右侧分栏内容 | ✅ 后台左侧分组菜单切换，右侧按栏目展示对应模块 |
| 前端 | 问答页 / 登录页 / 提示词管理页 / 后台看板 | ✅ `src/views/templates/`，四页面 + 公共 CSS/JS + 校徽 |
| 分层 | controllers / service / models / views 标准目录 | ✅ `src/` 下按层组织，`application.py` 装配入口 |
| 提示词 | 分任务提示词文档管理（查看/编辑/复制/增删） | ✅ `docs/prompts/` + `/prompts` 页面，供转交 AI 助手 |
| 引文校验 | 摘录须可回溯到原文，剔除编造引用 | ✅ `_validate_citations` 按归一化原文逐字匹配，未命中引用不返回 |
| 故障区分 | 服务不可用 ≠ 政策未覆盖 | ✅ `service_status=unavailable` 时提示稍后再试并支持重试，不误判为拒答 |
| 对话体验 | 历史留存 / 清空 / 复制 / 重试 / 追问推荐 | ✅ localStorage 留存；复制回答；失败重试；按回复类型给相关追问 |
| 检索记忆 | 向量召回 + 同义词归一 | ✅ 记忆按嵌入相似度召回；口语词映射规范词后再检索 |
| 评估导出 | 评估结果导出 CSV / JSON | ✅ `/api/dashboard/evaluation/export`；后台按钮下载 |
| 指引打印 | 办事指引打印为 PDF | ✅ 前台「打印指引」打开可打印视图；窄屏响应式适配 |

## 七、已知限制与后续方向

- **B8 只读教务查询当前接本地模拟库**：`data/edu_records.json` 为演示用只读数据源，鉴权、脱敏、超时、异常与审计链路已闭环；后续接入真实教务系统时，仅需替换 `edu_query_service._read_source()` 为鉴权后的只读 HTTP/DB 调用，权限与脱敏规则保持不变。
- 对话模型为 3B 本地小模型，复杂长文归纳能力有限；摘要文案偶有保守倾向，后续可换更大模型。
- 当前检索增强为"先检索再拼提示词"；Agentica Agent 对照链路已在 `academic_agent.py` / `agentic_runner.py` 装配并纳入双链路评估；3B 模型自主工具触发率低，后续可换更强模型验证。
- 知识库为内存库，重启后需重新载入分块；后续可替换为持久化向量库。
- 模型输出受生成长度限制可能被截断，已在 `qa_service.py` 做 JSON 括号闭合修复、单次重试与
  60 秒客户端超时；无命中时清空占位引用与步骤，强制拒答兜底。
- **语音识别 / 合成已接入浏览器 Web Speech API**：识别用 SpeechRecognition、朗读用 SpeechSynthesis，均为 zh-CN；无需后端 Whisper / TTS 模型与密钥，建议 Chrome/Edge 并允许麦克风权限；后续如需离线自托管语音模型，可在后端替换对应链路。

## 八、本地模型与服务排查

- 确认 Ollama 服务在运行：访问 <http://127.0.0.1:11434/api/version>；
- 若报 `Failed to connect to Ollama`，先启动 Ollama 后台（托盘或 `ollama serve`）；
- 本地请求被系统代理干扰时，确保 `localhost/127.0.0.1` 加入代理绕过名单。
