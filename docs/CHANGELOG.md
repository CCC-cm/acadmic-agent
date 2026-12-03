# 变更记录（CHANGELOG）

> 追加式记录：新条目写在最上方。每条含变更类型、背景、涉及文件、关键规则、影响范围、验证记录、未覆盖项。

## v0.1.0 — 配置外置、人脸链路移植、文档体系对齐

- **变更类型**：重构 / 新功能 / 文档
- **背景**：对齐参考工程的配置外置、分层文档与提示词规范；补齐人脸登录链路与 OpenAI 兼容对话引擎。
- **涉及文件**：
  - 配置：`src/config.py`、`.env.example`、`requirements.txt`
  - 服务：`src/service/face.py`、`src/service/llm_compat.py`、`src/service/auth_service.py`、`src/service/dashboard_service.py`
  - 仓储 / DTO：`src/models/face.py`、`src/models/dto.py`
  - 控制器：`src/controllers/auth_controller.py`
  - 知识 / 编排：`src/knowledge/knowledge_base.py`、`retrieval_service.py`、`src/orchestration/memory.py`、`src/agents/academic_agent.py`、`qa_service.py`、`src/service/edu_query_service.py`
  - 视图：`src/views/templates/login.html`、`dashboard.html`
  - 文档：`docs/` 下 `architecture / agent_rules / requirement / CHANGELOG / tree / VERSION / codingPrompt`
- **关键规则**：
  - 配置三级兜底（.env → 环境变量 → 默认值），业务代码不直接读环境变量；
  - 人脸绑定一账号一模型，样张路径限样本目录内；无权重 / 缺依赖时优雅降级；
  - OpenAI 兼容对话引擎已接入，默认走本地 Ollama；外部服务密钥只存 `.env`，不入库、不进日志；
  - 参考建议与本校结论分离，不进本校引文。
- **影响范围**：后端配置读取、鉴权与人脸接口、后台账号管理页、登录页人脸抓帧；既有问答 / 检索 / 评估链路行为不变。
- **验证记录**：`python -m compileall src` 通过；`tests/test_auth.py`、`test_edu_query.py`、`test_face.py`、`test_prompt_service.py`、`test_qa_schema.py`、`e2e_edu_check.py` 全部通过；`src.application` 装配导入成功。
- **未覆盖**：未接真实教务系统；B9/B10 未迁移到 Agentica 原生 Workspace/SessionLog 原语。
- **补充**：已就位 `database/best1.pt`（单类别 `face_cm`），绑定 admin；`ultralytics 8.4.225` 装入 venv，`torch 2.15.0+cpu` 复用系统 Python；空白图正确降级为未检测到人脸。

## v0.0.1 — 选题 B 基线功能落地

- **变更类型**：功能开发
- **背景**：完成 FRD 必做层 B1–B5、进阶 B6/B7/B9/B10/B11、拔高 B8 的本地实现。
- **涉及文件**：`src/` 全量、`data/policies/`、`data/references/`、`scripts/`、`tests/`、`outputs/`。
- **关键规则**：政策答复全部来自知识库检索并带引文；未覆盖 / 版本冲突正确拒答；只答不办；敏感字段脱敏。
- **影响范围**：问答、检索、记忆、留痕、评估、后台看板与账号管理。
- **验证记录**：21 条评估集（含 6 条反例）固定 RAG 覆盖判定准确率 100%；既有测试通过。
- **未覆盖**：真实教务系统对接；Agentica 原生记忆 / 会话原语迁移。
