# 协作规则（agent_rules）

> 本文件约束人类开发者与 AI 助手在本工程内的协作方式；与 FRD 红线冲突时以 FRD 为准。

## 1. 发布决策

- 配置变更（端口、模型名、阈值、人脸目录、可选外部服务）走 `.env`，不在业务代码里写死连接信息；
- 政策口径、权限范围、是否开放新工具，由人类确认后改代码；AI 不自行放宽拒答规则或新增写操作；
- 每次完成一个可运行任务后：编译导入通过 → 跑对应 `tests/test_*.py` → 在 `docs/CHANGELOG.md` 追加一条记录。

## 2. 版本号

- 版本号记在 `docs/VERSION`，语义化 `主版本.次版本.修订号`；
- 新增功能 / 新链路升次版本，修复与文档修订升修订号；不随每次提交改号。

## 3. 工作模式

- 本地离线优先：对话与嵌入默认走本机 Ollama；OpenAI 兼容对话引擎已接入，可经 `.env` 切换外部服务，默认仍走本地；
- 文档驱动：任务提示词写在 `docs/codingPrompt.md`，需求状态对照 `docs/requirement.md`，架构变化同步 `docs/architecture.md`；
- 只读写本工程目录；知识库资料放入 `data/policies/<类别>/`，参考资料放入 `data/references/`，重建分块后再问答；
- 评估 / 测试调用不落会话目录（`persist_session=False`），真实对话留痕才写 `outputs/sessions/`。

## 4. 命名规范

- 目录与模块用小写蛇形（`retrieval_service.py`）；类用大驼峰（`FaceService`、`ServiceGuide`）；
- 接口前缀 `/api/<域>/<动作>`；控制器方法名与路由动作对应；
- 运行产物按目录归类：分块 `outputs/knowledge_chunks.jsonl`、评估 `outputs/evaluation/`、留痕 `outputs/sessions/`；
- 测试文件 `tests/test_<模块>.py`，可独立 `python tests/test_xxx.py` 直跑。

## 5. 分层与依赖方向

- 依赖方向：`controllers → service → models/knowledge/orchestration → schemas`；
- 服务层不导入控制器；视图层不导入后端 Python；跨层复用抽到 service 或 models；
- 新增模块先落对应层，禁止在控制器里写检索 / 校验 / 留痕业务规则。

## 6. 配置与密钥红线

- 密钥（可选外部服务 `api_key`）只填本机 `.env`，不写入代码、数据库、日志、答复与前端；
- 日志与答复中的学号、姓名、身份证号必须脱敏；越权查询直接拒绝；
- 人脸权重、样张、账号绑定属于本机数据，不随源码包分发。

## 7. 不可越权事项

- 不替学生提交申请、不代填表单、不承诺审批结果或时间节点；
- 时限只采用政策原文，无依据留空并转人工；
- 库内无现行依据、版本冲突无法判定时，明确提示以教务处最新通知为准，不用旧文件冒充现行；
- 参考资料（国家要点 / 他校样例）不得表述为本校规定。
