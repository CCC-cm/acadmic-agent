# 目录结构（tree）

> 由工程实际目录维护；新增 / 移动模块后同步更新本文件。` .venv/`、`__pycache__/`、运行产物不列入。

```
academic-agent/
├── .env.example                  # 配置示例（复制为 .env；密钥不入库、不进日志）
├── README.md                      # 项目门面：功能、目录、启动、接口、演示账号
├── requirements.txt                # Python 依赖（含人脸 ultralytics；torch 复用系统 Python）
├── run_web.bat / run_web.ps1     # 本地启动脚本（uvicorn src.application:app）
├── config/ 与运行目录
│   ├── database/                  # 人脸身份模型权重 best*.pt（已就位 best1.pt；权重不随源码分发）
│   └── workspace/faces/          # 人脸样张（程序写入）
├── data/
│   ├── policies/                  # 本校政策资料（PDF / Markdown，按类别分目录）
│   ├── references/national/     # 国家通用规定要点（非本校）
│   ├── references/peer/           # 他校样例（非本校，仅供参考）
│   ├── evaluation/eval_questions.jsonl   # 评估集（含无答案 / 版本冲突反例）
│   ├── accounts.json              # 账号表（角色 / 启用 / 学号）
│   ├── face_bindings.json         # 人脸模型 ↔ 账号绑定关系
│   └── edu_records.json           # 只读教务模拟库（脱敏后返回）
├── docs/
│   ├── architecture.md            # 架构说明（AI 随实现维护）
│   ├── agent_rules.md             # 协作规则：分层、命名、配置与权限红线
│   ├── codingPrompt.md            # 人类下达给 AI 的任务提示词（任务编号连载）
│   ├── requirement.md             # FRD 需求跟踪表（编号 / 状态 / 落盘位置 / 备注）
│   ├── 技术选型说明.md             # 框架、模型、向量库、检索拒答策略取舍
│   ├── CHANGELOG.md               # 追加式变更记录
│   ├── tree.md                    # 本文件
│   ├── VERSION                    # 版本号
│   └── prompts/                   # 网页可编辑的提示词任务稿（运行时生成）
├── src/
│   ├── application.py             # FastAPI 装配：中间件、静态资源、路由注册
│   ├── config.py                  # 配置读取（.env → 环境变量 → 默认值）
│   ├── controllers/               # 接口层：qa / auth / edu / prompt / dashboard
│   ├── service/                   # 业务服务层：auth / edu / dashboard / prompt / face / llm_compat
│   ├── models/                    # DTO 与仓储：dto.py、face.py（人脸绑定 JSON 仓储）
│   ├── schemas/                   # 结构化输出模型：ServiceGuide / Citation / Advisory
│   ├── knowledge/                 # 资料加载、分块、检索、同义词扩展
│   ├── orchestration/             # 记忆、SchemaCritic 校验、会话留痕
│   ├── agents/                    # 问答编排、Agentic 对照链路
│   └── views/                     # templates + static（css / js / logo.svg）
├── scripts/                       # cli_chat.py（命令行调试）、run_evaluation.py（评估）
├── outputs/                       # 运行产物：分块、评估、会话留痕、样例 JSON、审计日志
└── tests/                         # test_*.py 与 e2e 检查脚本
```

## 分层约定

- **controllers/** 只做参数解析、鉴权、响应组装，不写业务规则；
- **service/** 承载业务规则与外部调用，不直接操作模板；
- **models/** 是请求 / 响应 DTO 与本地仓储读写；**schemas/** 是答复结构与 Pydantic 校验；
- **knowledge/** 只负责资料读取、分块与检索；**orchestration/** 负责记忆、校验与留痕；
- **views/** 不调用后端服务，只通过 `/api/` 接口取数；新增模块先落对应层，不跨层直连。
