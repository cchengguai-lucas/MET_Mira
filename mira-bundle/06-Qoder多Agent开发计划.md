# Mira × Qoder 多 Agent 全流程交付开发计划（方向 1 升级版 · 可直接投喂给 Qoder）

> **用途**：基于已提交的赛前基线 `baseline-pre-comp`（`4e63712`）与阶段 1 初版 PRD（`2cbe741`），在 `feat/deliver-loop` 分支上驱动 Qoder 内置 4-Agent 完成方案升级与全栈交付。
>
> **合规与变更留痕约束**：
> 1. 本次多 Agent 协作开发**仅使用 Qoder 及其内置能力**（含内置 Multiagent / `/code-review` / Plugins），不引入外部 Agent 协作工具。
> 2. **保留 `2cbe741`（Agent A v1 PRD）历史，不做推倒重来或强制覆盖**：由 Agent A 增量升级 `docs/deliver/01-prd-architecture.md` 至 v2 并独立 `git commit`，完整记录「v1 复盘 → 需求升维 → v2 冻结契约 → B/C 实现 → D 验收与回流」的敏捷交付证据链。
> 3. 严格区分**赛前基线**（Tag `baseline-pre-comp`）与**赛事期间新增成果**（分支 `feat/deliver-loop`），每阶段产出交接文档至 `mira-bundle/MET_Jira/docs/deliver/` 并独立 `git commit`。

---

## 一、仓库上下文与工程约束（给 Qoder 的系统说明）

- **主工程目录**：`mira-bundle/MET_Jira/`
- **独立只读运维台**：`mira-bundle/MET_Jira-ops/`（严禁导入 `MET_Jira` 业务代码）
- **必读前置上下文**：
  - `mira-bundle/02-技术清单.md`
  - `mira-bundle/MET_Jira/AGENTS.md`
  - `mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md`（保留其中已冻结的权限、硬门禁与无副作用原则）
- **本地运行环境（已就绪）**：
  - Python 虚拟环境：`mira-bundle/MET_Jira/.venv/bin/python`（含 `pytest`、`ruff`、`uvicorn`）
  - 数据库：Docker PostgreSQL 16（`127.0.0.1:5433/met_jira`，`.env` 已配置）
  - 前端：`mira-bundle/MET_Jira/web/`（Node v22、`npm ci` 已完成）
  - LLM：已在 `/settings/llm` 支持云端 Gemini（`gemini-4-neon`）与本地 Ollama（`qwen2.5:14b`）无缝切换
- **不可违背的产品与工程红线**：
  1. `delivery` 项目与 `ongoing` 项目严格隔离（`ongoing` 无交付目标日、无排期基线、无项目级延期风险）。
  2. 已发布排期基线不可变且版本化；自动化改期/恢复方案必须先做 **dry-run 推演**，再经 PM 确认与乐观锁（`simulation_token` / `analysis_token` + `expected_lock_version`）原子落地。
  3. 绝不改变既有核心表结构（仅允许在受控 JSON 元数据中记录契约指纹/审计标识，不触发破坏性迁移）。
  4. Agent 回答实时业务数据或解析突发变更时**绝不直接写库**；写操作必须经权限校验、硬门禁校验与审计日志（`AgentAudit` / `ActivityLog`）。
  5. **前端硬校验**：每次改动前端必须通过 `npm run i18n:check`、`npm run typecheck`、`npm test`、`npm run build`（**入口包体预算 `<= 580 kB`**，所有新组件务必懒加载！）。
  6. **后端硬校验**：每次改动后端必须通过 `.venv/bin/ruff check <changed files>` 和 `.venv/bin/pytest -q <related tests>`。
  7. **数据安全**：严禁读取、打印或提交 `.env`、`data/llm_settings.json` 及任何真实企业数据或 API Key。

### Qoder 市场 Plugins 与内置能力绑定规范（供 Qoder 准确识别并调用）

| # | Plugin / 能力名称 | 归属阶段与 Agent | 具体使用方式与必须产出的实质成果 |
|---|---|---|---|
| 1 | **`Superpowers`**（@Jesse Vincent） | 全程 · Agent A/B/C/D | 强制执行 `explore → design → plan → TDD → review`：先定图与求解契约，再列边界测试，最后写实现 |
| 2 | **`Architecture Visualization`**（@Qoder） | 阶段 1B · Agent A | 升级生成「三层耦合交付 DAG + 跨系统契约漂移 + 冲击波推演与帕累托恢复求解器」架构/数据流图，嵌入 `01-prd-architecture.md` v2 |
| 3 | **`Design Review`**（@Qoder） / **`Chrome DevTools`**（@Google Chrome） | 阶段 3 · Agent C & 阶段 4 · Agent D | Agent C 对冲击波沙盘与恢复对比卡片执行 `Design Review`；Agent D 用 `Chrome DevTools` 实测页面渲染、网络与 Console 零报错 |
| 4 | **`PPT`**（@Qoder） | 阶段 5 · 路演收尾 | 读取 `docs/deliver/01~04`、耦合图与 `07-现场操作说明书.md` 的 5 页大纲，生成 3–5 页路演 PPT |
| 内置 | **`/code-review`** 智能体 | 阶段 4 · Agent D | 对 `baseline-pre-comp..HEAD` 的 Git diff 执行多维度代码审查，并将审查发现与修复闭环写入 `04-qa-delivery-report.md` |

---

## 二、本次赛事升级版核心主需求（Epic v2）

### 需求标题
**为 Mira 软硬件协同研发平台构建「耦合交付沙盘：变更冲击波推演 × 帕累托恢复求解器 × 契约漂移门禁」**

### 核心创新定位（为什么能打穿 40 分创新性，避开普通看板/ChatOps 陷阱）
> 借鉴「把复杂领域建模为可计算 DAG + 确定性求解与结算层」的标杆范式，拒绝对 Jira 看板和确认卡片做浅层换皮：
1. **三层耦合交付图（Coupled Delivery Graph）**：不再只是单一 Issue 进度条，而是将「硬件任务 `blocks` DAG × 软件侧 `Mock Software Jira` 工单依赖 × 三方方案会签门禁」统一建成可计算的软硬件耦合图。
2. **跨系统契约漂移门禁（Contract Drift Gate）**：方案签核锁定时，对 `(scheme_note + software_jira_snapshot + baseline_version)` 生成确定性指纹 `contract_hash`；一旦软件侧（Mock Jira）修改接口说明/推迟交期或方案文本变更，系统自动比对指纹触发 `Contract Drift`，精准定位漂移字段与受影响签核方并冻结错误转测。
3. **反事实变更冲击波推演 × 帕累托恢复求解器（What-If Blast-Radius & Pareto Recovery Solver）**：
   - 面对突发变更（如 *“软件驱动 SWJIRA-2048 接口改版延误 4 天，且电源方案需调整滤波电容”*），**LLM 仅负责把自然语言解析为结构化扰动向量（不触库）**；
   - **确定性图引擎**在内存 dry-run 计算完整冲击波（波及节点、失效签核、基线漂移天数）；
   - **确定性恢复求解器**自动计算并对比 **3 套量化恢复方案**（并行压缩、范围剥离到 `ongoing` 轨道以守住 `delivery` 不可变基线 0 延期、受控顺延），由 PM 选中后经 `simulation_token` + 乐观锁原子落地！
4. **双层 DELIVER 闭环（Meta-DELIVER）**：外层由 Qoder 4-Agent（含 v1→v2 需求演进与 QA 回流修复）协作交付，内层本身解决硬核制造业交付难题。

### 业务目标与详细规格（4 个可验收子目标）

#### 1. 耦合交付图、契约漂移门禁与反事实恢复引擎（Backend）
在保留 `01-prd-architecture.md` v1 既定安全边界的前提下，新增 `backend/services/delivery_graph.py` 与 `backend/services/delivery_loop.py`（及对应路由）：
- **接口 1：`GET /api/issues/{key}/delivery-loop` & `POST /api/issues/{key}/delivery-loop/advance`**（保留 v1 4 阶段纯投影与受权主动动作，并在 Stage 2/3 中注入 **`contract_drift`** 字段）：
  - 方案锁定时记录契约指纹（存在受控 JSON 元数据中：`scheme_digest`、`software_digest`、`baseline_version`、`recorded_at`）；
  - 当实时拉取的软件 Jira 快照或方案正文与已签核指纹不一致时，返回 `contract_drift: { drifted: true, changed_fields: [...], invalidated_roles: [...], summary: "..." }`，自动阻断误转测。
- **接口 2：`GET /api/projects/{key}/delivery-graph`**（受项目读权限保护）：
  - 返回该项目的耦合交付图 JSON：`nodes`（区分 `hardware_issue` / `software_jira` / `scheme_gate` 节点，含状态、截止日、基线偏差、是否发生契约漂移）、`edges`（`blocks` / `software_dep` / `gate_dep`）、`baseline`（版本号、目标日、`work_mode`）。
- **接口 3：`POST /api/projects/{key}/delivery-simulate`**（反事实冲击波推演，**严格只读不写库**）：
  - 入参支持结构化扰动（如 `shocks: [{ node_id, shift_days, scheme_patch?, software_status? }]`）或自然语言 `natural_change`（当传自然语言时，先调 LLM 解析成标准 `shocks` 向量并附带 `parsed_intent`；若 LLM 不可达或仅传结构化参数，直接走确定性求解，**保证离线也能 100% 推演**）；
  - 返回：
    - `parsed_shocks`：标准化扰动清单；
    - `blast_radius`：`impacted_nodes`（含原日期/推演新日期/超基线天数）、`broken_gates`、`invalidated_signers`、`contract_drifts`、`baseline_slip_days`；
    - `recovery_options`（确定性求解器生成 2~3 套可量化方案，每套含 `option_id`、`strategy`、`title`、`summary`、`recovered_days`、`resulting_slip_days`、`extra_signoffs_needed`、`actions` 动作预览）：
      1. `parallel_compress`（**并行压缩**）：识别不强依赖受阻软件节点或可提前并行的下游工艺/测试准备节点，计算可压缩天数；
      2. `scope_split_ongoing`（**范围剥离 · 保基线方案**）：将引发冲击的非核心变更拆分出衍生单据转入同工作区 `ongoing` 持续迭代项目（若无 `ongoing` 项目则标明建议新建/保留标记），**守住当前 `delivery` 不可变基线 0 延期**；
      3. `controlled_cascade`（**受控顺延**）：沿关键路径顺延受影响节点并生成待确认改期清单；
    - `simulation_token` + 各受影响单据的 `lock_versions` 快照（用于防并发脏写）。
    - `ongoing` 模式隔离：不计算交付基线超期天数，明确标注“持续运维模式不启用交付基线风控”，`scope_split_ongoing` 不适用。
- **接口 4：`POST /api/projects/{key}/delivery-recover`**（确定性原子落地层）：
  - 入参：`{ "simulation_token": "...", "option_id": "parallel_compress | scope_split_ongoing | controlled_cascade", "expected_lock_versions": { ... }, "target_ongoing_project_key": "..." }`；
  - 权限校验：仅项目管理员 / 全局管理员可执行排期重排与跨项目拆单；普通成员返回 403；
  - 并发校验：逐单核对 `lock_version` 与 `simulation_token` 有效性，任一单据已被他人修改则安全拒绝并返回 `stale: true`（不半吊子写库）；
  - 原子执行：在一个数据库事务内执行恢复动作（更新相关节点日期/状态、或拆单至 `ongoing` 项目并解除阻塞、写入 `ActivityLog` 与 `AgentAudit`），返回更新后的耦合图与交接审计 ID。
- **接口 5：`GET /api/projects/{key}/delivery-metrics`**（交付闭环效能聚合）：
  - 统计：`gate_blocks`（含契约漂移拦截数）、`ai_adoption`（确认采纳率）、`avg_handoff_hours`（阶段交接耗时）、`risk_resolution`（含恢复求解器落地处置率；`ongoing` 返回 `null`）。

#### 2. Mock 软件 Jira Relay 与一键竞赛沙箱（Backend / Demo Infra）
- `scripts/demo/mock_software_jira.py`（监听 `127.0.0.1:18787`，`X-Api-Key` 鉴权）：
  - 严格兼容 `backend/services/software_jira.py` 的 `GET /api/jira/relay?key=`；
  - 中文 Web 控制台（`GET /`）+ 控制 API（`POST /api/mock/issues/{key}`）支持 3 个一键演示态：
    1. **正常联调中**（`开发中`）；
    2. **一键模拟软件变更/延期（触发 Contract Drift）**：修改 `SWJIRA-2048` 摘要协议版本号并把交期推迟 `+4 天`，让 Mira 立刻检出跨系统契约漂移；
    3. **一键推至「待上机验证」**：解锁跨系统转测交接；并支持**一键重置**。
- `scripts/demo/seed_competition_sandbox.py`（复用 `seed_local_cases.py`，支持 `--reset`）：
  - 确保存在完整的耦合阻塞链、已锁定的初版方案契约指纹（使 Mock Jira 一变动就能立刻触发契约漂移）、目标 `ongoing` 持续迭代项目（供范围剥离方案一键拆单），以及可追溯的 `AgentAction` / `ScheduleRiskEvent` 演示数据。

#### 3. 前端「交付冲击波沙盘」与交接看板（Frontend）
- 懒加载组件 `web/src/components/DeliveryBlastSandbox.tsx`（接入项目摘要页或独立视图标签，保证入口 JS `<= 580 kB`）：
  - **SVG 耦合交付 DAG 图谱**：清晰区分硬件单据节点、外部软件 Jira 虚线节点、方案门禁徽标与关键依赖边；
  - **突发变更推演台**：支持点选预设突发场景 / 调整延期天数 / 输入自然语言变更描述 → 点击「沙盘推演（不改库）」后，DAG 上**受波及路径、失效签核与契约漂移节点瞬间高亮标红**，右侧并排展示 **2~3 套恢复方案对比卡**（标明恢复天数、最终基线偏差、需重签角色）；
  - **一键原子落地**：选中方案后点「按确定性引擎原子落地」，弹窗二次确认后执行并即时刷新图谱与效能指标。
- 懒加载组件 `web/src/components/DeliveryLoopPanel.tsx`（接入 `IssueDetail`）：
  - 紧凑展示 4 阶段交接状态、**`Contract Drift` 契约漂移 Diff 红框警报**、主动交接按钮（`remind_missing_signers` / `sync_software_and_handoff` / `advance_status`）与可折叠交接审计轨迹。
- 懒加载组件 `web/src/components/DeliveryMetricsCard.tsx`（接入 `Summary`）：
  - 展示 4 项量化指标 + `ongoing` 模式隔离说明。
- 全部中文文案补齐 `web/src/locales/en/` 英文翻译，通过 `i18n:check`、`typecheck`、`vitest`、`build`（`<= 580 kB`）。

#### 4. 专项边界测试、Playwright E2E 与 QA 回流闭环
- 后端专项测试 `tests/backend/test_delivery_loop.py` 必须覆盖 **10 类场景**：
  1. 耦合交付图构建（硬件 `blocks` + 软件 Jira 节点 + 方案门禁）；
  2. `Contract Drift` 跨系统契约漂移检测（Mock Jira 改接口/交期后自动标漂移并拦截误转测）；
  3. 反事实冲击波推演 `delivery-simulate`（绝对不写库验证 + 关键路径延期传播准确）；
  4. 确定性恢复求解器输出 `parallel_compress` / `scope_split_ongoing` / `controlled_cascade` 量化指标正确；
  5. `delivery-recover` 原子落地（含 `scope_split_ongoing` 跨项目拆单保基线 + `ActivityLog` 审计）；
  6. 并发乐观锁 `stale` 冲突保护（模拟他人抢先修改后 `delivery-recover` 整笔安全拒绝）；
  7. 权限越权拦截（非管理员调 `delivery-recover` 403、非测试角色强推「测试中」403）；
  8. 未完成三方会签拦截 + `remind_missing_signers` 催办与实质变更重签；
  9. `ongoing` 项目模式隔离（无交付基线偏差、不提供 `scope_split_ongoing` 误操作）；
  10. `delivery-metrics` 聚合准确性。
- Playwright E2E `web/e2e/competition-delivery-loop.spec.ts`：覆盖登录 → 打开耦合交付沙盘 → 触发变更冲击波推演 → 对比恢复方案并原子落地 → 验证交接面板与效能指标。
- **阶段 4B 回流修复闭环**：执行 `/code-review`（`baseline-pre-comp..HEAD`）+ `Chrome DevTools` 检查 + 排查基线既有 2 条单测差异，输出问题清单交回开发 Agent 修复后再由 QA 复测全绿。

---

## 三、Qoder 4-Agent 增量接力分工表

| 阶段 | Agent 角色 | 职责范围 | 产出交接文档 | 对应 Git Commit |
|---|---|---|---|---|
| 阶段 1A（已完成） | **Agent A** | 初版 4 阶段投影 PRD 与安全边界冻结 | `01-prd-architecture.md` v1 | `2cbe741`（保留不删） |
| 阶段 1B（本次起点） | **Agent A** | 增量升级 PRD 至 v2：记录方案升维决策、用 `Architecture Visualization` 补耦合 DAG & 恢复求解架构图、冻结 `delivery-graph/simulate/recover` 与 `contract_drift` 契约 | 更新 `docs/deliver/01-prd-architecture.md`（v2） | `docs(deliver): upgrade PRD with coupled DAG simulator and recovery solver (Agent A)` |
| 阶段 2 | **Agent B** | 按 `Superpowers` TDD 实现 `delivery_graph.py`、`delivery_loop.py`（含契约漂移、沙盘推演、恢复求解器、原子落地）、`mock_software_jira.py`、`seed_competition_sandbox.py` | `docs/deliver/02-backend-handoff.md` | `feat(deliver): add coupled delivery graph, simulator, recovery solver and mock jira (Agent B)` |
| 阶段 3 | **Agent C** | 实现懒加载 `DeliveryBlastSandbox.tsx`、`DeliveryLoopPanel.tsx`、`DeliveryMetricsCard.tsx`，过 `Design Review` 与前端 4 项硬检查（`<= 580 kB`） | `docs/deliver/03-frontend-handoff.md` | `feat(deliver): add blast-radius sandbox, handoff UI and metrics cards (Agent C)` |
| 阶段 4A & 4B | **Agent D → Dev → Agent D** | 编写 10 类后端单测 + Playwright E2E，跑 `/code-review` & `Chrome DevTools`，发现问题回流开发修复并复测全绿 | `docs/deliver/04-qa-delivery-report.md` | `test(deliver): ...` + `fix(deliver): ...` |

---

## 四、可直接复制发给 Qoder 的分阶段指令模板

### 指令 1B：让 Agent A 增量升级 PRD 至 v2（保留 `2cbe741` 成果）

```text
请以【Agent A：需求分析与架构师】角色执行阶段 1B 任务（仅升级架构与契约文档，暂不修改业务代码）。
本次阶段请启用 `Superpowers`（explore → design → plan）和 `Architecture Visualization`。

背景说明：
我们在完成 v1 PRD（commit 2cbe741）后经团队评审复盘：仅做“4 阶段状态条 + 催办/推进按钮”创新度不足，容易被视为普通工作流看板换皮。现决定保留 v1 已冻结的安全门禁、权限与无副作用投影底座，在此之上将核心需求升维为【方向 1：软硬件耦合交付沙盘（跨系统契约漂移门禁 × 反事实变更冲击波推演 × 帕累托最小代价恢复求解器）】。

请完整阅读：
1. mira-bundle/06-Qoder多Agent开发计划.md（最新 v2 规划）
2. mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md（你之前产出的 v1，请保留其中的基线证据与安全红线）
3. backend/services/schedule_cascade.py、backend/services/scheme.py、backend/services/software_jira.py

任务要求：
在保留 `docs/deliver/01-prd-architecture.md` 既有核心安全约束的前提下，增量升级该文档为 v2：
1. 在文档顶部新增「v1 → v2 需求升维变更记录」（说明为何从单纯状态投影升级为耦合图+冲击波推演+恢复求解器，保留完整可核验决策链）；
2. 使用 `Architecture Visualization` 更新/补充架构图与数据流图，清晰表达：三层耦合交付图、Contract Drift 指纹比对、LLM 仅做语义扰动解析、确定性图引擎推演与帕累托恢复求解器、乐观锁原子执行层；
3. 冻结并补全以下契约 JSON 规格（入参、出参、错误码与权限/隔离约束）：
   - `GET /api/issues/{key}/delivery-loop` 与 `POST /api/issues/{key}/delivery-loop/advance`（补充 `contract_drift` 结构）
   - `GET /api/projects/{key}/delivery-graph`
   - `POST /api/projects/{key}/delivery-simulate`（支持结构化扰动 + 可选自然语言解析 + 离线兜底；输出 blast_radius 与 3 套 recovery_options）
   - `POST /api/projects/{key}/delivery-recover`（原子落地 + `simulation_token` + `expected_lock_version` 防并发 stale）
   - Mock 软件 Jira 的「一键模拟协议变更/延期触发 Contract Drift」接口；
4. 列出移交给 Agent D 的 10 类必测边界用例清单。

完成后输出本次 v2 核心契约摘要，供我人工确认后进入 Agent B 阶段。
```

### 指令 2：交接给 Agent B（后端引擎 + Mock Jira + 沙箱）

```text
请以【Agent B：后端与联调工程师】角色承接升级后的 mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md，执行阶段 2 后端开发任务。
请严格遵循 `Superpowers`（plan → TDD → self-review）与 AGENTS.md 约束，严禁修改核心数据库表结构或绕过权限/硬门禁。

具体要求：
1. 按 v2 契约实现：
   - `backend/services/delivery_graph.py`（三层耦合交付图构建、`contract_drift` 指纹比对、不写库的反事实冲击波推演 `simulate`、确定性帕累托恢复求解器生成 `parallel_compress` / `scope_split_ongoing` / `controlled_cascade`、以及带乐观锁与事务原子性的 `recover` 执行层；LLM 仅用于可选的自然语言扰动向量提取，离线/无 LLM 时结构化推演必须 100% 可用）；
   - `backend/services/delivery_loop.py` 及路由（`delivery-loop`、`delivery-loop/advance`、`delivery-graph`、`delivery-simulate`、`delivery-recover`、`delivery-metrics`）；
   - `scripts/demo/mock_software_jira.py`（默认 127.0.0.1:18787，`X-Api-Key` 鉴权，中文控制台支持一键切换：正常开发中 / 模拟协议变更与延期 +4 天触发 Contract Drift / 推至待上机验证 / 重置）；
   - `scripts/demo/seed_competition_sandbox.py`（复用 `seed_local_cases.py` 并支持 `--reset`，播种完整耦合阻塞链、已锁定方案契约指纹、同工作区 `ongoing` 持续演进目标项目及效能样本数据）；
2. 自测验证：
   - 运行 `.venv/bin/ruff check` 确认修改与新增 Python 文件 0 报错；
   - 运行既有单测（test_scheme_confirmation / test_software_readiness / test_schedule_cascade / test_agent）及基础冒烟，确保零回归；
3. 创建交接文档 `mira-bundle/MET_Jira/docs/deliver/02-backend-handoff.md`，附上实测接口 JSON、Mock Jira 联调说明及移交给 Agent C / D 的注意事项。
```

### 指令 3：交接给 Agent C（前端冲击波沙盘 + 交接面板 + 效能看板）

```text
请以【Agent C：前端工程师】角色承接 mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md（v2）和 02-backend-handoff.md，执行阶段 3 前端开发任务。
请配合 `Superpowers` 与 `Design Review` 完成开发和界面审查。

具体要求：
1. 实现懒加载组件 `web/src/components/DeliveryBlastSandbox.tsx`（接入项目摘要页或时间线，严禁膨胀主包）：
   - 渲染清晰的 SVG 耦合交付图（区分硬件任务节点、外部软件 Jira 虚线节点、方案门禁徽标与依赖边）；
   - 提供「突发变更推演面板」（支持预设一键场景 / 调整节点延期天数 / 输入自然语言变更描述）；点击「沙盘推演」后实时在图上高亮红色冲击波节点与失效签核，右侧并排展示 2~3 套恢复方案对比卡（挽回天数、最终基线偏差、需重签数）；
   - 支持选中恢复方案并经确认后调用 `delivery-recover` 原子落地并刷新；
2. 实现懒加载组件 `web/src/components/DeliveryLoopPanel.tsx`（接入 `IssueDetail`）：
   - 展示 4 阶段交接状态条、醒目的 `Contract Drift` 跨系统契约漂移 Diff 提示、主动交接按钮与可折叠审计轨迹；
3. 实现懒加载组件 `web/src/components/DeliveryMetricsCard.tsx`（接入 `Summary`）：
   - 展示 4 项交付效能指标（门禁与契约漂移拦截、AI 采纳率、交接耗时、风险处置率），`ongoing` 模式清晰隔离提示；
4. 硬校验（全部必须通过）：
   - 补齐 `web/src/locales/en/` 精炼英文翻译；
   - 运行 `Design Review` 审查并修正 UI 问题；
   - 在 `web/` 运行 `npm run i18n:check && npm run typecheck && npm test && npm run build`，确认入口 JS 严格 `<= 580 kB`；
5. 创建交接文档 `mira-bundle/MET_Jira/docs/deliver/03-frontend-handoff.md`，记录包体数据、Design Review 结论及 E2E 选择器约定。
```

### 指令 4：交接给 Agent D（10 类边界单测 + E2E + 回流修复闭环）

```text
请以【Agent D：QA 测试与验收工程师】角色承接 `docs/deliver/01`、`02`、`03`，执行阶段 4 独立测试与回流修复闭环。
请配合 `Superpowers`、`Chrome DevTools`（验证前端运行态与 Console 零报错）及 Qoder 内置 `/code-review` 智能体（审查 `baseline-pre-comp..HEAD`）。

具体要求：
1. 编写后端专项测试 `mira-bundle/MET_Jira/tests/backend/test_delivery_loop.py`，覆盖全部 10 类边界场景（耦合图构建、Contract Drift 漂移检测与拦截、simulate 绝对不写库、恢复求解器 3 方案量化准确性、recover 原子落地与拆单到 ongoing、并发 stale token 冲突拒绝、权限 403 越权拦截、三方会签催办与重签、ongoing 隔离、delivery-metrics 聚合）。
2. 编写端到端 Playwright 测试 `mira-bundle/MET_Jira/web/e2e/competition-delivery-loop.spec.ts`（使用空闲端口 `PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820`），验证耦合图渲染、变更推演冲击波高亮、恢复方案落地、Issue 交接面板与效能指标。
3. 执行【阶段 4B：回流修复闭环】：
   - 运行 `/code-review` 审查 `baseline-pre-comp..HEAD`，并用 `Chrome DevTools` 检查本地运行页确认无 Console Error / 5xx；
   - 同步排查赛前基线遗留的 2 条测试差异（`test_help_kb.py`、`test_software_readiness.py::test_create_cannot_start_in_testing`）；
   - 将所有发现整理成问题单交回开发 Agent 修复（独立 fix commit），再由 QA 复测至全绿！
4. 创建最终验收报告 `mira-bundle/MET_Jira/docs/deliver/04-qa-delivery-report.md`，记录完整测试输出、回流修复前后对照表、赛前 vs 赛时边界说明与已知局限。
```

### 指令 5：调用 PPT Plugin 生成 3–5 页路演 PPT（12/3 08:30—09:15）

```text
请使用已安装的 `PPT` Plugin（@Qoder），基于以下真实工程材料生成一份 5 页以内的项目路演说明 PPT：
1. mira-bundle/01-报名提案填写稿.md
2. mira-bundle/07-现场操作说明书.md（第三部分 5 页大纲）
3. mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md（v2 耦合交付沙盘架构图）
4. mira-bundle/MET_Jira/docs/deliver/02-backend-handoff.md、03-frontend-handoff.md、04-qa-delivery-report.md

要求：严格 5 页内、少字多图，突出「三层耦合交付图 × Contract Drift 契约漂移 × 反事实冲击波与帕累托恢复求解器」创新点，如实展示 Qoder 4-Agent 交付（含 v1→v2 迭代与 QA 回流修复闭环）与实测结果，明确标注脱敏模拟数据与赛前/赛时边界。
```

---

## 五、全套验收标准（Definition of Done）

- [ ] `docs/deliver/01~04` 四份交接文档齐全（含 v1→v2 升级记录与 QA 回流修复闭环）；
- [ ] Qoder 多 Agent 分工、插件调用与 `/code-review` 关键截图已留存；
- [ ] `mock_software_jira.py` + `seed_competition_sandbox.py --reset` + Mira 主服务本地一键可复现；
- [ ] 后端 `ruff check` 0 报错、`test_delivery_loop.py`（10 类场景）全绿；
- [ ] 前端 `i18n:check` / `typecheck` / `vitest` / `build`（`<= 580 kB`）全绿；
- [ ] Playwright E2E `competition-delivery-loop.spec.ts` 全绿；
- [ ] 所有改动集中在 `feat/deliver-loop` 分支，与 `baseline-pre-comp` 差异清晰可核验。
