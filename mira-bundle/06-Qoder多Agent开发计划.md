# Mira × Qoder 多 Agent 全流程交付开发计划（可直接投喂给 Qoder）

> **用途**：在 **2026-12-02 14:00** 开赛后，将本文档与 `02-技术清单.md` 一并交给 Qoder，驱动 Qoder 内置多 Agent 协作完成一条边界清晰、可核验、可端到端运行的 `DELIVER / 全流程交付` 需求闭环。
>
> **合规约束**：
> 1. 本次多 Agent 协作开发**仅使用 Qoder 及其内置能力**（含内置多 Agent / Quest / Skills），不引入外部 Agent 协作工具。
> 2. 严格区分**赛前基线**（Tag `baseline-pre-comp`）与**赛事期间新增成果**（分支 `feat/deliver-loop`）。
> 3. 每个阶段产出必须落盘结构化交接文档至 `mira-bundle/MET_Jira/docs/deliver/` 并独立 `git commit`，确保技术组可核验「任务 — 过程 — 结果」与 Agent 分工交接记录。

---

## 一、仓库上下文与工程约束（给 Qoder 的系统说明）

- **主工程目录**：`mira-bundle/MET_Jira/`
- **独立只读运维台**：`mira-bundle/MET_Jira-ops/`（严禁导入 `MET_Jira` 业务代码）
- **技术地图**：先完整阅读 `mira-bundle/02-技术清单.md` 与 `mira-bundle/MET_Jira/AGENTS.md`
- **本地运行环境（已就绪）**：
  - Python 虚拟环境：`mira-bundle/MET_Jira/.venv/bin/python`（含 `pytest`、`ruff`、`uvicorn`）
  - 数据库：Docker PostgreSQL 16（`127.0.0.1:5433/met_jira`，`.env` 已配置）
  - 前端：`mira-bundle/MET_Jira/web/`（Node v22、`npm ci` 已完成）
  - LLM：已在 `/settings/llm` 支持本地 Ollama（`qwen2.5:14b`）与云端 Gemini / OpenAI 兼容接口无缝切换
- **不可违背的产品与工程红线**：
  1. `delivery` 项目与 `ongoing` 项目严格隔离（`ongoing` 无交付目标日、无排期基线、无项目级延期风险）。
  2. 已发布排期基线不可变且版本化；自动化改期必须作为「待 PM 确认的建议」并通过乐观锁（`analysis_token` + `expected_lock_version`）执行。
  3. Agent 回答实时业务数据必须走受权工具；所有写操作必须经用户确认卡片并写入审计日志（`AgentAudit` / `ActivityLog`）。
  4. **前端硬校验**：每次改动前端必须通过 `npm run i18n:check`（所有中文文案须在 `web/src/locales/en/` 补齐英文翻译）、`npm run typecheck`、`npm test`、`npm run build`（**入口包体预算 `<= 580 kB`**，新页面/大组件务必懒加载！）。
  5. **后端硬校验**：每次改动后端必须通过 `.venv/bin/ruff check <changed files>` 和 `.venv/bin/pytest -q <related tests>`。
  6. **数据安全**：不得写入任何真实企业数据、密钥或 `.env` 内容到 Git 仓库。

### Qoder 市场 Plugins 与内置能力绑定规范（供 Qoder 准确识别并调用）

> 本项目已在 Qoder Marketplace 安装以下 **4 个核心 Plugin**（配合 Qoder 内置 Multiagent 编排与 `/code-review`）。请各阶段 Agent 在对应环节**显式调用**，并将实际产出写入交接文档（严禁只提名称、必须产生实质工程输出）：

| # | Plugin / 能力名称 | 归属阶段与 Agent | 具体使用方式与必须产出的实质成果 |
|---|---|---|---|
| 1 | **`Superpowers`**（@Jesse Vincent） | 全程 · Agent A/B/C/D | 强制执行 `explore → design → plan → TDD → review` 工程流程：Agent A 先调研再定契约，Agent B/C 先列验收用例/测试再写实现，避免直接硬写与跨界改文件 |
| 2 | **`Architecture Visualization`**（@Qoder） | 阶段 1 · Agent A | 为 Mira「4 阶段交付交接闭环」生成架构图与状态机演进图（Mermaid/SVG），直接嵌入 `docs/deliver/01-prd-architecture.md`，并供路演 PPT 复用 |
| 3 | **`Design Review`**（@Qoder） / **`Chrome DevTools`**（@Google Chrome） | 阶段 3 · Agent C & 阶段 4 · Agent D | Agent C 完成前端后调用 `Design Review` 做 UI 一致性与可访问性审查；Agent D 结合 `Chrome DevTools` 实测页面渲染、网络请求与 Console 零报错，并将检查结论写入交接报告 |
| 4 | **`PPT`**（@Qoder） | 阶段 5 · 路演收尾 | 读取 `docs/deliver/01~04`、架构图与 `07-现场操作说明书.md` 的 5 页大纲，生成符合 08 节要求的 3–5 页项目交付说明 PPT |
| 内置 | **`/code-review`** 智能体 | 阶段 4 · Agent D | 针对 `baseline-pre-comp..HEAD` 的 Git diff 执行多维度代码审查（缺陷/安全/性能/风格），将审查发现与修复闭环写入 `04-qa-delivery-report.md` |

---

## 二、本次赛事唯一核心主需求（Epic）

### 需求标题
**为 Mira 软硬件协同研发平台构建「主动式多阶段交付交接闭环（Active Handoff）」与可复现验证体系**

### 核心创新定位（评委 40 分创新性主阵地，请各 Agent 牢记）
1. **双层 DELIVER 闭环（Meta-DELIVER）**：外层由 Qoder 内置多 Agent 分工交接交付本需求；内层交付出的功能本身是服务硬核工业软硬件研发的端到端交付闭环。
2. **混合智能架构（反幻觉设计）**：绝不让 LLM 随意改库，而是 **LLM 负责语义判断**（方案是否实质变更、非结构化需求拆解）+ **确定性引擎负责硬门禁与关键路径级联计算** + **所有写操作经确认卡片、角色权限校验与乐观锁保护**。
3. **主动交接而非被动看板（Active Handoff）**：交接闭环面板不能只是只读进度条，必须提供**预检与一键推进动作**（缺失签核催办、实时同步 Mock 软件 Jira 并自动触发就绪/转测交接、一键拉起级联改期建议），让演示现场肉眼可见「拦截 → 放行 → 跨系统自动交接 → 级联风控」的活闭环！

### 业务目标与详细规格（4 个可验收子目标）
Mira 赛前已具备单点能力（AI 起草查重、三方方案确认、软件 Jira 只读快照、不可变基线级联风险），但各环节相对分散，缺少统一的主动交接编排、本地可交互的软件 Jira 联调中继与交付闭环观测指标。
本次需求在**不破坏既有数据模型和业务不变量**的前提下，完成以下 **4 个可验收子目标**：

1. **主动式多阶段交付交接编排层（Backend，`backend/services/delivery_loop.py` + 路由）**：
   - **接口 1：`GET /api/issues/{key}/delivery-loop`**（受项目读权限保护），返回统一 JSON：
     - `issue_key`、`project_key`、`work_mode`（`delivery` / `ongoing`）、`current_stage`、`overall_status`
     - `stages`（固定 4 个阶段对象，含 `id`、`title`、`status`: `done|ready|blocked|pending`、`owner_role`、`owner_name`、`blockers: list[str]`、`evidence: list[str]`、`next_action: {action, label, allowed, reason} | null`）：
       - `stage_1_intake`（需求起草与分诊）：检查标题/描述完整度、负责人/截止日/影响范围与 AI 查重/起草审计线索；
       - `stage_2_scheme`（三方方案会签门禁）：读取 `scheme.py` 状态（电气/工艺/软件三方签核、方案是否锁定、最近一次 `scheme_review` LLM 实质变更重签记录与判定理由）；未齐时明确列出缺失签核角色；
       - `stage_3_software_handoff`（软硬件跨系统联调交接）：读取 `involves_software`、`software_jira_key`、`software_jira_snapshot`、`software_ready` 与测试角色门禁；若软件 Jira 未达「待上机验证」或未就绪则标 `blocked` 并列出阻塞原因；
       - `stage_4_schedule_risk`（不可变基线与级联风控）：对 `delivery` 项目读取 `schedule_cascade.suggest_cascade` 中该单据的基线偏差、阻塞下游数与改期建议数；对 `ongoing` 项目明确返回 `status: "not_applicable"` 且提示“持续运维模式不启用交付基线风控”。
     - `recent_handoffs`：聚合该单据最近 10 条关键交接/门禁/方案审查审计事件（来自 `ActivityLog` / `AgentAudit`）。
   - **接口 2：`POST /api/issues/{key}/delivery-loop/advance`**（主动交接执行接口，入参 `{ "action": "...", "dry_run": false }`）：
     - `action = "remind_missing_signers"`：检测 Stage 2 缺失的签核方（电气/工艺/软件），生成一条清晰的结构化交接催办评论与站内通知（@对应责任人），写入 `ActivityLog` 审计记录，返回已通知列表与刷新后的 `delivery_loop`；
     - `action = "sync_software_and_handoff"`：调用 `software_jira` 实时拉取关联单快照；若快照状态达到「待上机验证」，自动标记 `software_ready = True`，并在满足工作流与权限门禁时自动推进至「测试中」（同时写入交接审计记录与 Outbox/站内通知）；若门禁/权限不满足，清晰返回 `blocked: true` 与精确原因（不强行绕过门禁！）；
     - `action = "advance_status"`：尝试按主流程推进到下一目标状态（如 `方案讨论 → 研发中`、`开发完成 → 测试中`），复用后端真实 `issues.update_issue` 硬门禁；支持 `dry_run=true` 预检返回会触发哪些门禁拦截，真实执行失败时返回结构化 409/403 原因。
   - **接口 3：`GET /api/projects/{key}/delivery-metrics`**（交付闭环效能聚合）：
     - 返回 `work_mode`、4 项核心量化指标（均附带分子/分母与明细，不造假数据）：
       - `gate_blocks`：门禁拦截/阻断统计（按方案门禁 / 软件就绪门禁 / 测试门禁分类，统计当前被门禁卡住的单据数 + 历史拦截/重签审计数）；
       - `ai_adoption`：AI 建议与确认卡片采纳率（统计 `AgentAction` 中已确认执行数 / 总提议数，若尚无记录则给出清晰的 `0/0` 空态说明）；
       - `avg_handoff_hours`：基于 `ActivityLog` 状态流转计算的平均阶段交接耗时（小时）；
       - `risk_resolution`：排期风险处置率（基于 `ScheduleRiskEvent` 已处置数 / 总风险事件数；`ongoing` 模式返回 `null`）。
2. **Mock 软件 Jira Relay 与一键竞赛沙箱（Backend / Demo Infra）**：
   - 新增 `scripts/demo/mock_software_jira.py`（默认监听 `127.0.0.1:18787`，鉴权头 `X-Api-Key`）：
     - 实现 Mira 既有客户端调用的 `GET /api/jira/relay?key=<KEY>`（严格兼容 `backend/services/software_jira.py` 的 `HttpSoftwareJira`）；
     - 提供简洁美观的中文 Web 控制台页面（`GET /`）与状态切换接口（`POST /api/mock/issues/{key}`），内置 `SWJIRA-2048`、`SWJIRA-2099`、`SWJIRA-2100` 等演示单，支持一键将 `SWJIRA-2048` 从「开发中」切换为「待上机验证」或推迟截止日，并支持一键重置；
   - 新增 `scripts/demo/seed_competition_sandbox.py`（复用现有 `seed_local_cases.py`，支持 `--reset`），确保一键重置后 Mock 软件 Jira 单号（`SWJIRA-2048`）与 Mira 演示单（`[演示Case 1~5]`）精准联动，并播种有真实数据的 `AgentAction` / `ScheduleRiskEvent` 样本（或由重置脚本走真实接口生成），让交付效能指标一打开就真实饱满。
3. **前端主动交接追踪视图与交付效能看板（Frontend）**：
   - 懒加载组件 `web/src/components/DeliveryLoopPanel.tsx`，接入问题详情页（`IssueDetail`）：
     - 展示 4 阶段交接进度条（状态徽标 + 当前责任角色 + 阻塞项红/黄提示 + Stage 2 展示 LLM 实质变更审查理由）；
     - 提供**可直接点击的主动交接按钮**（调用 `POST /api/issues/{key}/delivery-loop/advance`）：
       - Stage 2 缺签核 →「催办缺失签核人」/「预检并推进研发」；
       - Stage 3 涉及软件 →「同步软件 Jira 并尝试转测交接」；
       - Stage 4 有级联风险 →「查看级联改期建议」（直接跳转时间线并打开级联抽屉）；
     - 底部可折叠查看该单据最近的交接审计轨迹。
   - 懒加载组件 `web/src/components/DeliveryMetricsCard.tsx`，接入项目摘要页（`Summary`）：
     - 展示 4 项交付效能指标（门禁拦截统计、AI 确认采纳率、阶段交接平均耗时、排期风险处置率）；
     - `ongoing` 模式项目展示清晰的“持续运维模式不启用交付基线风控”说明，严格守住产品不变量。
   - 所有新增组件保持**懒加载**，确保 `web` 构建后入口 JS 严格 `<= 580 kB`，且中英文 `i18n:check` 0 报错。
4. **专项边界测试、Playwright E2E、回流修复闭环与验收报告（QA）**：
   - 后端专项测试 `tests/backend/test_delivery_loop.py`，必须覆盖 8 类场景：
     1. 正常端到端 4 阶段交接闭环；
     2. 未完成三方会签被硬门禁拦截 + `remind_missing_signers` 催办落库审计；
     3. 修改核心方案后触发实质变更审查并自动重置三方签核（及在 `delivery-loop` 中可见）；
     4. 非测试角色尝试将单据推入「测试中」被越权拒绝（403）；
     5. `sync_software_and_handoff` 对接 Mock 软件 Jira（注入 client）：状态「开发中」时拦截，推进至「待上机验证」后自动标记软件就绪并满足转测交接；
     6. 排期级联改期建议在并发修改下的乐观锁 / `stale` token 保护；
     7. `ongoing` 项目不产生交付基线/延期风险的隔离验证；
     8. `delivery-metrics` 聚合准确性验证。
   - 端到端 Playwright 测试 `web/e2e/competition-delivery-loop.spec.ts`：覆盖登录 → 查看交付交接面板 → 验证门禁拦截提示与主动交接按钮 → 查看摘要页效能指标与时间线级联改期建议。
   - **必须完成一次真实的「QA 发现问题 → 回流 Dev 修复 → 复测全绿」闭环（阶段 4B）**：
     - 核查赛前基线中 2 条真实存在的既有测试差异（`tests/backend/test_help_kb.py` 标题匹配、`tests/backend/test_software_readiness.py::test_create_cannot_start_in_testing`），结合 `/code-review` 与本次测试发现的任何边界问题，整理问题清单交回 Dev 修复并复测全绿，完整写入 `04-qa-delivery-report.md`！

---

## 三、Qoder 4-Agent 分工与交接协议（含 QA 回流闭环）

每次交接必须满足：**上一个 Agent 产出的交接文档是下一个 Agent 的显式输入**，并在仓库 `mira-bundle/MET_Jira/docs/deliver/` 留存可核验文件：

| 阶段 | Agent 角色 | 职责范围 | 输入材料 | 必须产出的交接文档 | 对应 Git Commit |
|---|---|---|---|---|---|
| 阶段 1 | **Agent A：需求分析与架构师** | 读代码、写 PRD、用 `Architecture Visualization` 画 4 阶段状态机图、冻结 API 契约（含 `advance` 主动动作） | `02-技术清单.md`、本计划书、核心源码 | `docs/deliver/01-prd-architecture.md` | `docs(deliver): add PRD and API contract (Agent A)` |
| 阶段 2 | **Agent B：后端与联调工程师** | 按 `Superpowers` TDD 实现 `delivery_loop.py`（GET + POST advance）、效能聚合、Mock Jira 与竞赛沙箱 | `01-prd-architecture.md` | `docs/deliver/02-backend-handoff.md` | `feat(deliver): add active handoff API, metrics and mock jira (Agent B)` |
| 阶段 3 | **Agent C：前端工程师** | 按契约实现懒加载主动交接面板与效能卡片，执行 `Design Review` 与 i18n/包体校验 | `01-prd-architecture.md`、`02-backend-handoff.md` | `docs/deliver/03-frontend-handoff.md` | `feat(deliver): add active handoff UI and metrics cards (Agent C)` |
| 阶段 4A | **Agent D：QA 测试与验收工程师** | 独立编写 8 类后端边界单测 + Playwright E2E，跑 `/code-review` 与 `Chrome DevTools` 实测，输出问题清单 | `01`、`02`、`03` 全部交接文档 | `docs/deliver/04-qa-delivery-report.md`（初版+问题单） | `test(deliver): add delivery loop pytest and E2E suite (Agent D)` |
| 阶段 4B | **回流修复闭环（Agent D → Agent B/C → Agent D）** | 针对阶段 4A 发现的边界问题、`/code-review` 告警及 2 条基线遗留单测，由开发 Agent 修复后交回 QA 复测全绿 | `04` 中的问题清单 | 更新 `docs/deliver/04-qa-delivery-report.md`（附修复前后对照） | `fix(deliver): resolve QA boundary findings and baseline test drift` |

> **交接文档统一必备字段**（每份文档开头都要写，方便评委一眼看懂交接链路）：
> - `负责 Agent 角色`、`时间`、`承接上游交接物`、`本阶段产出清单`、`自测/验证命令与结果`、`移交给下一 Agent 的明确待办与注意事项`、`遗留风险/边界说明`。

---

## 四、可直接复制发给 Qoder 的分阶段指令模板

### 指令 1：启动 Agent A（需求分析与架构拆解）

```text
请以【Agent A：需求分析与架构师】角色执行阶段 1 任务（仅分析与设计，暂不修改业务代码）。
本次阶段请启用已安装的 `Superpowers`（按 explore → design → plan 约束推进）和 `Architecture Visualization`（生成架构与状态机可视化图）。

请先阅读以下文件建立完整上下文：
1. mira-bundle/02-技术清单.md
2. mira-bundle/06-Qoder多Agent开发计划.md
3. mira-bundle/MET_Jira/AGENTS.md
4. 关键后端源码：backend/services/scheme.py、backend/services/software_jira.py、backend/services/schedule_cascade.py、backend/services/agent.py、backend/routers/issues.py、backend/routers/projects.py

输出物：创建 mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md，内容必须包含：
1. 交接元信息（角色、承接目标、使用的 Qoder Plugin、交接对象：Agent B 与 Agent C）；
2. 核心主需求规格说明与范围边界（明确不改动既有核心表结构或保持最小向后兼容迁移）；
3. 使用 `Architecture Visualization` 生成的 4 阶段交付交接闭环架构图与状态机演进图（阶段 ID、状态枚举 done/ready/blocked/pending、判定规则、门禁拦截码、下一步动作）；
4. 冻结的后端 REST API JSON 契约（必须详细定义以下 4 组接口的入参、响应字段与错误码）：
   - GET /api/issues/{key}/delivery-loop（4 阶段状态、责任角色、阻塞项、LLM 实质变更证据、可执行 next_action、最近交接审计）
   - POST /api/issues/{key}/delivery-loop/advance（主动交接执行接口，支持 remind_missing_signers / sync_software_and_handoff / advance_status 与 dry_run 预检，严守既有硬门禁与权限校验）
   - GET /api/projects/{key}/delivery-metrics（门禁拦截、AI 采纳率、平均交接耗时、排期风险处置率，ongoing 模式严格隔离）
   - Mock 软件 Jira Relay（127.0.0.1:18787 的 /api/jira/relay?key= 及一键状态切换控制台）
5. 前端组件挂载位置与懒加载策略（DeliveryLoopPanel.tsx 接入 IssueDetail、DeliveryMetricsCard.tsx 接入 Summary，确保入口 JS <= 580 kB）；
6. 移交给 Agent D 的 8 类必测边界用例清单（正常闭环、三方门禁拦截+催办审计、实质变更重签、非测试角色越权 403、Mock Jira 自动转测、并发 stale token、ongoing 模式隔离、效能指标聚合）。

完成后请总结关键设计决策供我人工确认，确认后再进入 Agent B 阶段。
```

### 指令 2：交接给 Agent B（后端编排 + Mock Jira + 效能聚合）

```text
请以【Agent B：后端与联调工程师】角色承接 mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md，执行阶段 2 后端开发任务。
请遵循已安装的 `Superpowers`（plan → TDD → self-review）工作流：先明确接口与边界测试点，再完成实现与验证。

具体要求：
1. 严格按照 01-prd-architecture.md 的 JSON 契约实现：
   - 主动式交付交接编排服务（backend/services/delivery_loop.py）及路由：
     * GET /api/issues/{key}/delivery-loop
     * POST /api/issues/{key}/delivery-loop/advance（实现 remind_missing_signers、sync_software_and_handoff、advance_status 及 dry_run 预检；所有动作必须走既有硬门禁与权限校验并写入 ActivityLog 审计）
     * GET /api/projects/{key}/delivery-metrics
   - 独立可运行的 Mock 软件 Jira 中继服务 mira-bundle/MET_Jira/scripts/demo/mock_software_jira.py（默认 127.0.0.1:18787，支持 GET /api/jira/relay?key= 与 X-Api-Key 校验，以及简洁中文 Web 控制台一键把 SWJIRA-2048 切换为「待上机验证」或修改截止日期、并支持重置）；
   - 新增 scripts/demo/seed_competition_sandbox.py（复用 seed_local_cases.py 并支持 --reset），确保演示单与 Mock 软件 Jira 单号一致，同时播种合理的审计/风险事件演示数据让效能看板开箱可读；
2. 保持所有写操作权限校验与既有业务不变量（delivery vs ongoing、乐观锁、受权工具）；
3. 自测验证：
   - 运行 .venv/bin/ruff check 修改与新增的全部 Python 文件，确保 0 报错；
   - 运行既有相关单测（test_scheme_confirmation / test_software_readiness / test_schedule_cascade / test_agent）确认零回归；
4. 创建交接文档 mira-bundle/MET_Jira/docs/deliver/02-backend-handoff.md，写明实际实现的接口路径、示例响应 JSON、本地联调命令、Superpowers TDD 自检结论，以及移交给 Agent C（前端）和 Agent D（QA）的注意事项。
```

### 指令 3：交接给 Agent C（前端交接追踪视图 + 效能看板）

```text
请以【Agent C：前端工程师】角色承接 mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md 和 02-backend-handoff.md，执行阶段 3 前端开发任务。
请配合已安装的 `Superpowers` 与 `Design Review`（及 `Chrome DevTools` 如需本地页面自检）执行开发与界面审查。

具体要求：
1. 实现懒加载组件 web/src/components/DeliveryLoopPanel.tsx（主动式交付交接闭环面板），接入问题详情页（IssueDetail）：
   - 清晰展示 4 个阶段进度条、当前阶段责任角色、门禁拦截原因（红/黄状态）、Stage 2 中 LLM 实质变更审查理由与签核状态；
   - 提供可交互的主动交接按钮，直接调用 POST /api/issues/{key}/delivery-loop/advance（如「催办缺失签核人」、「预检并推进状态」、「同步软件 Jira 并尝试转测交接」），操作后给出 Toast 反馈并自动刷新当前单据与交接面板；
   - Stage 4 提供「查看级联改期建议」按钮，一键跳转时间线/拉起级联抽屉；
   - 底部展示可折叠的最近交接审计轨迹；
2. 实现懒加载组件 web/src/components/DeliveryMetricsCard.tsx（交付闭环效能观测卡片），接入项目摘要页（Summary）：
   - 展示门禁拦截次数（含分类明细）、AI 确认采纳率、阶段交接平均耗时、排期风险处置率；
   - ongoing 模式项目显示“持续运维模式不启用交付基线风控”提示，严格符合产品不变量；
3. i18n 与包体硬要求：
   - 所有中文 UI 文案用 t() 包裹，并在 web/src/locales/en/ 补齐精炼英文翻译；
   - 务必使用懒加载（React.lazy / 动态 import），保持 dist 入口 JS 严格 <= 580 kB；
4. 完成后调用 `Design Review` 对新增页面/卡片做一轮 UI 一致性与可访问性审查，修正发现的问题，并在 web/ 目录下运行全套前端验证确保全部通过：
   - npm run i18n:check
   - npm run typecheck
   - npm test
   - npm run build
5. 创建交接文档 mira-bundle/MET_Jira/docs/deliver/03-frontend-handoff.md，记录新增组件路径、页面入口、构建包体数据、Design Review 审查结论与修改项，以及移交给 Agent D 的 E2E 关键交互选择器。
```

### 指令 4：交接给 Agent D（QA 边界测试 + Playwright E2E + 回流修复）

```text
请以【Agent D：QA 测试与验收工程师】角色承接 docs/deliver/01、02、03 全部交接文档，执行阶段 4 测试验证与边界排查任务。
请配合 `Superpowers`、`Chrome DevTools`（检查前端运行态网络与控制台零报错）以及 Qoder 内置 `/code-review` 智能体（审查 baseline-pre-comp..HEAD 的 Git diff）完成验收。

具体要求：
1. 编写后端专项测试 mira-bundle/MET_Jira/tests/backend/test_delivery_loop.py，必须覆盖 8 类场景：
   - 正常 4 阶段交付交接闭环；
   - 未完成三方会签被硬门禁拦截 + 调用 remind_missing_signers 催办生成评论/通知与审计；
   - 修改方案核心参数后触发实质变更审查重置签核，并在 delivery-loop 中可见审查证据；
   - 非测试角色越权推入「测试中」返回 403；
   - 调用 sync_software_and_handoff 对接 Mock 软件 Jira（注入 client）：状态「开发中」拦截，推进至「待上机验证」后自动满足软件就绪并推进转测；
   - 排期级联改期建议在并发修改下触发乐观锁 / stale token 保护；
   - ongoing 项目模式隔离（无交付基线与延期风险）；
   - delivery-metrics 交付效能指标聚合准确性验证。
2. 编写端到端 Playwright 测试 mira-bundle/MET_Jira/web/e2e/competition-delivery-loop.spec.ts，覆盖登录、查看交付交接面板、验证门禁拦截提示与主动交接按钮交互、查看效能指标与级联改期建议，并使用空闲端口（PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820）跑通。
3. 执行【阶段 4B：回流修复闭环】：
   - 使用 `/code-review` 审查本次分支变更（baseline-pre-comp..HEAD），并用 `Chrome DevTools` 抽查本地运行页面（http://127.0.0.1:8800）确认无 Console Error / 5xx 接口报错；
   - 同步排查赛前基线遗留的 2 条真实单测差异（tests/backend/test_help_kb.py 与 tests/backend/test_software_readiness.py::test_create_cannot_start_in_testing）；
   - 将上述发现整理为结构化问题清单，明确交回对应开发 Agent 修复（独立 fix commit），再由 QA Agent 复测至全绿！
4. 运行全量验证命令并收集真实输出：
   - .venv/bin/ruff check backend tests scripts/demo/mock_software_jira.py
   - .venv/bin/pytest -q tests/backend/test_delivery_loop.py
   - cd web && npm run i18n:check && npm run typecheck && npm test && npm run build
   - cd web && PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820 npx playwright test e2e/competition-delivery-loop.spec.ts
5. 创建最终验收交接报告 mira-bundle/MET_Jira/docs/deliver/04-qa-delivery-report.md，如实记录：测试通过汇总、`/code-review` 与 `Chrome DevTools` 检查结果、「QA 发现 → Dev 修复 → QA 复测」回流对照表、赛前 vs 赛时变更对比说明，以及尚未解决的问题或适用条件。
```

### 指令 5：收尾生成 3–5 页路演 PPT（12/3 08:30—09:15）

```text
请使用已安装的 `PPT` Plugin（@Qoder），基于以下真实工程材料生成一份 5 页以内的项目路演说明 PPT（输出至 mira-bundle/MET_Jira/docs/deliver/mira-deliver-pitch.pptx 或指定格式）：
1. mira-bundle/01-报名提案填写稿.md（痛点与目标）
2. mira-bundle/07-现场操作说明书.md（第三部分 5 页 PPT 黄金大纲）
3. mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md（含 Architecture Visualization 架构图）
4. mira-bundle/MET_Jira/docs/deliver/02-backend-handoff.md、03-frontend-handoff.md、04-qa-delivery-report.md（真实交付物、Plugin/多 Agent 证据与实测数据）

要求：
- 严格控制在 5 页内、少字多图、突出 4-Agent 分工交接与真实测试结果；
- 如实标注赛前基线（baseline-pre-comp）与赛时新增工作边界，明确标注演示采用脱敏模拟数据，不夸大为真实企业生产效果。
```

---

## 五、全套验收标准（Definition of Done）

- [ ] `docs/deliver/01~04` 四份多 Agent 交接文档齐全且上下游逻辑闭环；
- [ ] Qoder 关键执行对话、多 Agent 分工与交接过程均已截图留存；
- [ ] `scripts/demo/mock_software_jira.py` + `seed_competition_sandbox.py --reset` + Mira 主服务本地一键可复现；
- [ ] 后端 `ruff check` 0 报错、`test_delivery_loop.py` 全绿；
- [ ] 前端 `i18n:check` / `typecheck` / `vitest` / `build`（`<= 580 kB`）全绿；
- [ ] Playwright E2E `competition-delivery-loop.spec.ts` 全绿；
- [ ] 所有改动集中在独立分支 `feat/deliver-loop`，与赛前基线 `baseline-pre-comp` 差异清晰可核验。
