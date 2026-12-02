# Mira × Qoder 多 Agent 全流程交付开发计划（终版定稿 · 先预演，再点头，后留证）

> **用途**：基于已锁定的赛前基线 `baseline-pre-comp`（`4e63712`）与阶段 1A 初版 PRD（`2cbe741`），在 `feat/deliver-loop` 分支上驱动 Qoder 内置 4-Agent 完成架构升维与全栈交付。
>
> **主线口号**：**先预演，再点头，后留证。**
> *Agent 动手之前，系统先在一次性回滚沙盒里把写操作完整预演一遍，把真实后果与世界状态指纹摆在确认卡上；人看着后果点头后，确定性规则层结算；每一次裁决、确认、交接、改期，连同 Qoder 四个 Agent 的交接记录，全部进入同一条可当场校验的 SHA-256 交付证据链。*
>
> **合规与变更留痕约束**：
> 1. 本次多 Agent 协作开发**仅使用 Qoder 及其内置能力**（内置 Multiagent / `/code-review` / Plugins），不引入外部 Agent 协作工具。
> 2. **保留 `2cbe741`（Agent A v1 PRD）历史，不删分支、不强推覆盖**：由 Agent A 增量升级 `docs/deliver/01-prd-architecture.md` 至 v2 并独立 `git commit`，如实呈现团队评审复盘与演进轨迹。
> 3. 严格区分**赛前基线**（Tag `baseline-pre-comp`）与**赛事新增成果**（分支 `feat/deliver-loop`），每阶段产出交接文档至 `mira-bundle/MET_Jira/docs/deliver/` 并独立 `git commit`。

---

## 一、仓库上下文与工程红线（给 Qoder 的系统说明）

- **主工程目录**：`mira-bundle/MET_Jira/`
- **独立只读运维台**：`mira-bundle/MET_Jira-ops/`（严禁导入 `MET_Jira` 业务代码）
- **必读前置上下文**：
  - `mira-bundle/02-技术清单.md`
  - `mira-bundle/MET_Jira/AGENTS.md`
  - `mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md`（保留其中已验证的权限与只读安全结论）
- **本地运行环境（已就绪）**：
  - Python 虚拟环境：`mira-bundle/MET_Jira/.venv/bin/python`（含 `pytest`、`ruff`、`uvicorn`、`alembic`）
  - 数据库：Docker PostgreSQL 16（`127.0.0.1:5433/met_jira`，`.env` 已配置，当前 Alembic head 为 `0032`）
  - 前端：`mira-bundle/MET_Jira/web/`（Node v22、`npm ci` 已完成）
  - LLM：已在 `/settings/llm` 支持云端 Gemini（`gemini-4-neon`）与本地 Ollama（`qwen2.5:14b`）无缝切换
- **不可违背的产品与工程红线**：
  1. `delivery` 项目与 `ongoing` 项目严格隔离（`ongoing` 无交付目标日、无排期基线、无项目级延期风险）。
  2. 已发布排期基线不可变且版本化；自动化改期必须经 PM 确认并通过乐观锁（`analysis_token` + `expected_lock_version`）执行。
  3. **严禁破坏既有核心业务表**；I5 交付证据链仅允许通过向后兼容的 Alembic `0033`（`down_revision = "0032"`）新增一张独立追加表 `delivery_ledger`。
  4. **回滚沙盒铁律**：预演绝不能真实写库、绝不能真实发出 `outbox_events`、绝不能写入 `delivery_ledger`；**必须排除内部含 `db.commit()` 的工具（如 `agent_tools.py` 中的 `apply_workflow`）与 `apply_cascade`**（它们走纯校验/只读预览，不进回滚沙盒）。
  5. **不放宽三方会签不变量（I2-L0 + L1）**：I2 本次主推 **L0 影响域标注 + L1 提交前接口矛盾拦截**（LLM 抽取接口事实并标明受影响专业；同一方案内接口描述自相矛盾时在发起会签前标红拦截），依然保留三方重签 fail-closed 兜底（L2 仅作为阶段 4 全绿后的余力可选开关）。
  6. **PostgreSQL 与 SQLite 双库真实可运行**：I1 预演与确认结算**不能只在 SQLite 开放**——在 PostgreSQL 16（`127.0.0.1:5433`）下必须通过行锁（`SELECT ... FOR UPDATE`）完成指纹复核与同事务入账，确保本地 `:8800` 演示端到端畅通。
  7. **前端硬校验**：每次改动前端必须通过 `npm run i18n:check`、`npm run typecheck`、`npm test`、`npm run build`（**入口包体预算 `<= 580 kB`**，所有新增组件必须懒加载！）。
  8. **后端硬校验**：每次改动后端必须通过 `.venv/bin/ruff check <changed files>` 和 `.venv/bin/pytest -q <related tests>`。
  9. **数据安全**：严禁读取、打印或提交 `.env`、`data/llm_settings.json` 及任何真实企业数据或 API Key。

### Qoder 市场 Plugins 与内置能力绑定规范

| # | Plugin / 能力名称 | 归属阶段与 Agent | 具体使用方式与必须产出的实质成果 |
|---|---|---|---|
| 1 | **`Superpowers`**（@Jesse Vincent） | 全程 · Agent A/B/C/D | 执行 `explore → design → plan → TDD → review`：先核验回滚沙盒与接口契约，再列测试矩阵，最后编码 |
| 2 | **`Architecture Visualization`**（@Qoder） | 阶段 1B · Agent A | 升级生成「先预演（SAVEPOINT 沙盒）→ 再点头（世界状态指纹结算）→ 后留证（SHA-256 证据链 + Meta-DELIVER）」架构图，嵌入 `01-prd-architecture.md` v2 |
| 3 | **`Design Review`**（@Qoder） / **`Chrome DevTools`**（@Google Chrome） | 阶段 3 · Agent C & 阶段 4 · Agent D | Agent C 对确认卡回执、证据链卡片、影响域徽标执行 `Design Review`；Agent D 用 `Chrome DevTools` 实测页面零报错 |
| 4 | **`PPT`**（@Qoder） | 阶段 5 · 路演收尾 | 读取 `docs/deliver/01~04`、架构图与 `07-现场操作说明书.md` 5 页大纲，生成 3–5 页路演 PPT |
| 内置 | **`/code-review`** 智能体 | 阶段 4 · Agent D | 对 `baseline-pre-comp..HEAD` 的 Git diff 执行多维度代码审查，并将审查发现与回流修复写入 `04-qa-delivery-report.md` |

---

## 二、本次赛事终版核心主需求（查重校准版：M 档 I2-L0/L1 + I1 + I3a + I5 Meta）

### 需求标题
**Mira 可信交付控制面：机电软接口契约与矛盾拦截（I2-L0/L1）× 副作用预演回执（I1）× 反事实沙盘（I3a）× Meta-DELIVER 证据链（I5）**

### 为什么这套定位经得起查重与评委深挖
> **核心策略**：不把业界已有模式（plan/apply 预演、what-if、哈希链）吹成“机制首创”，而是**主动声明借鉴**，把创新落点压进冷门且高壁垒的**「机电软协同真实门禁」**与**「产品自证 Meta-DELIVER」**：
1. **I2-L0 + L1 跨专业接口契约与前置矛盾拦截（真正的主创新主张）**：通用 PM/Agent 工具不碰机电软物理接口。我们在 `scheme.py` 中抽取关键接口事实（信号/电平/协议/IO/节拍）：**L0** 在变更重签时标注受影响专业域（电气/工艺/软件）与变更要点；**L1** 在发起会签前检测同一方案内是否自相矛盾（如「24V NPN」与「按 PNP 逻辑」冲突）并直接标红拦截，既零破坏“三方全清”安全不变量，又解决真实工业盲签痛点。
2. **I1 副作用预演回执 + 世界状态指纹（核心工程亮点，含 PostgreSQL 实测）**：借鉴 Terraform 式 `plan/apply` 与 `Blastshield` 事务回滚思路，把它接进机电软交付门禁——把字段 Diff、门禁裁决（拦截出红卡）、预计 Outbox 通知、交期影响与 SHA-256 世界状态指纹贴在确认卡上，在 SQLite 与 PostgreSQL（`SELECT ... FOR UPDATE`）下均严格按指纹结算。
3. **I5 交付证据链 + Meta-DELIVER（差异化证明层）**：借鉴 `agent-audit` 可校验哈希链并**自己吃自己的狗粮**——把产品门禁/结算事件与 **Qoder 4-Agent 交接记录**导入同一条哈希链；将最终 `head_seq` 与 `head_hash` 写入 Git commit message 与 PPT 作外部防尾部截断锚点。
4. **I3a 反事实交期沙盘（高性价比工程亮点）**：复用 I1 回滚沙盒提供只读 `simulate_schedule`（接 Mira 基线与软件快照），零写库风险。
5. **底座完整履约 `01-报名提案`**：保留独立可交互的 **Mock 软件 Jira Relay（`127.0.0.1:18787`）**、一键重置竞赛沙箱脚本、4 阶段交接投影与交付效能指标，并由 QA Agent D 补充 **I4 门禁差分测试**。

---

### 详细规格（4 个可验收子目标）

#### 1. 后端核心能力（Agent B）
- **模块 1：回滚沙盒预演器 + 世界状态指纹（I1，`backend/services/dry_run.py` + `agent_tools.py` + `routers/agent.py`）**
  - **沙盒安全清单**：仅允许无隐藏 `commit()` 的写路径进入 `SAVEPOINT`（`create_issue`、`update_issue`、`transition_issue`、`assign_issue`、`add_comment`）；**显式排除 `apply_workflow`（内部有 `db.commit()`）和 `apply_cascade`**（它们走纯静态/只读预检，不进事务回滚）。
  - **回执结构 `receipt`**（存放在 `AgentAction.result["receipt"]` 或独立受控 JSON 字段，避免破坏旧字段）：
    - `simulated_at`、`can_confirm: bool`、`status: "ready" | "blocked"`；
    - `field_diffs: [{ field, label, old, new }]`（预演前后快照对比）；
    - `gate_verdict: { allowed, code, reason, missing_items: list[str] }`（被业务门禁拦住时依然允许出卡，但 `can_confirm = false`，前端置灰确认按钮并清晰展示为何撞墙！注意：权限越权与参数非法仍直接报错，不出无效卡）；
    - `planned_notifications: [{ recipient, channel, summary }]`（回滚前查询事务内新增的 `outbox_events` / `notifications`，回滚后**零新增落库**）；
    - `schedule_impact: { work_mode, target_before, target_after, slip_days, impacted_count }`（`delivery` 模式对比预演前后 `suggest_cascade`，`ongoing` 模式返回 `not_applicable`）；
    - `world_fingerprint`: 对规范化 JSON（`args` + `issue.lock_version` + `status` + `software_ready` + `software_jira_snapshot.status` + 三方签核位 + 当前基线版本）计算 SHA-256。
  - **确认结算复核**：`POST /api/agent/actions/{id}/confirm` 执行前校验 `can_confirm` 并重算 `world_fingerprint`；若世界状态已漂移，返回 HTTP 409（`code: "world_state_drifted"`），提示「现场状态已变，请重新预演」，绝不盲目执行。
- **模块 2：交付证据链 + Meta-DELIVER（I5，`backend/models/ledger.py` + `backend/services/ledger.py` + Alembic `0033`）**
  - 新增迁移 `backend/migrations/versions/0033_delivery_ledger.py`（`down_revision = "0032"`），创建仅追加表 `delivery_ledger`：`id`, `seq`, `project_key`, `issue_key`, `event_type`, `actor_name`, `payload_json`, `prev_hash`, `entry_hash`, `created_at`（SQLite 与 PostgreSQL 均可迁移）。
  - 提供 `ledger.append(...)`（支持上下文开关 `suspend_ledger()`，**I1/I3a 预演期间强制关闭写入**）；在门禁裁决、Agent 确认/拒绝、方案审查、软件快照就绪/转测、级联改期 apply 等出口追加链节点。
  - 提供接口：
    - `GET /api/projects/{key}/ledger`（分页查看最新链条）
    - `GET /api/projects/{key}/ledger/verify`（逐行重算校验，返回 `{ valid, total, head_hash, broken_seq, broken_reason }`；任意一行在 DB 被篡改后立即返回 `valid: false` 并精确指向 `broken_seq`！）
  - 提供脚本 `scripts/demo/record_meta_handoff.py`：把 `docs/deliver/01~04` 的文件 SHA-256、Git Commit SHA、测试结论摘要作为 `event_type="meta_agent_handoff"` 追加进同一条证据链，实现真正的 **Meta-DELIVER 自证闭环**。
- **模块 3：跨专业接口影响域标注与提交前矛盾拦截（I2-L0 + L1，`backend/services/scheme.py`）**
  - **L0 影响域标注**：扩展 `SchemeReview` 的 `affected_domains` 与 `interface_changes`，在方案变更重签审计与详情中提示重点复核专业，LLM 失败保持 fail-closed 并保留既有三方全清规则；
  - **L1 提交前接口矛盾拦截**：在发起/锁定方案确认（`apply_action(submit)` 或对应校验入口）前，检测同一方案文本内部是否存在互相矛盾的接口描述（如电平/协议/IO 极性自相矛盾）；命中冲突时返回结构化 409 错误（含冲突点列表）标红阻止提交会签；LLM 不可用时对结构化矛盾做确定性兜底提示或不放宽原有门禁。
- **模块 4：反事实交期沙盘只读工具（I3a，`backend/services/delivery_sim.py` + `agent_tools.py`）**
  - 复用 I1 回滚沙盒，提供只读接口 `POST /api/projects/{key}/simulate-schedule` 与只读 Agent 工具 `simulate_schedule`（入参：`issue_key` 或 `software_jira_key` + `shift_days` 或 `new_due_date`）；
  - 在 `SAVEPOINT` 内偏移日期 → 调 `suggest_cascade` → 算出 `target_before` / `target_after` / `delta_days` / `impacted_issues` / 建议优先提前的关键节点 → 立即回滚（零副作用，`ongoing` 模式明确返回不适用）。
- **模块 5：4 阶段交接投影 + 效能指标 + Mock 软件 Jira + 竞赛沙箱（保留底座）**
  - `GET /api/issues/{key}/delivery-loop` & `POST /api/issues/{key}/delivery-loop/advance`（保留 v1 4 阶段纯投影与受权主动动作，其中 `dry_run=true` 复用 I1 预演回执语义）；
  - `GET /api/projects/{key}/delivery-metrics`（门禁拦截统计、AI 采纳率、阶段交接耗时、排期风险处置率，`ongoing` 隔离）；
  - `scripts/demo/mock_software_jira.py`（监听 `127.0.0.1:18787`，`X-Api-Key` 鉴权，中文控制台支持一键将 `SWJIRA-2048` 推至「待上机验证」、推迟截止日 `+3 天` 及重置）；
  - `scripts/demo/seed_competition_sandbox.py --reset`（复用 `seed_local_cases.py`，播种完整演示 Case 并写入初始合规账本条目，让交付证据链与效能指标开箱即饱满）。

#### 2. 前端懒加载视图（Agent C）
- **组件 1：确认卡「副作用预演回执」**（在 `AiPanel` 确认卡中按需懒加载 `web/src/components/ActionReceipt.tsx`）：
  - 红/黄/绿三态展示：字段 Diff、门禁裁决与缺失项、预计通知收件人、交期影响天数、世界状态指纹短码；
  - `can_confirm === false` 时置灰「确认执行」并清晰标出拦截原因；确认遇 `world_state_drifted` 时引导一键重新预演。
- **组件 2：项目摘要页「交付证据链校验卡 + 效能指标卡」**（懒加载 `DeliveryLedgerCard.tsx` + `DeliveryMetricsCard.tsx`）：
  - 一键点击「立即校验证据链」→ 实时调 `/ledger/verify`，正常显示绿盾 `✓ N 条 · 末端哈希`，一旦 DB 被篡改立即亮红并标出断裂序号 `seq`；下方可切换查看产品交付记录与 **Meta-DELIVER（Qoder 4-Agent 交接）**记录。
- **组件 3：问题详情页「4 阶段交接面板 + 跨专业影响域徽标」**（懒加载 `DeliveryLoopPanel.tsx` + `SchemeSign.tsx` 增量徽标）：
  - 展示 4 阶段状态、主动交接按钮与审计轨迹；
  - 方案变更重签时高亮显示 `本次影响专业：电气 / 软件` 等影响域标签与接口变更摘要。
- **硬校验**：全部中文补齐 `web/src/locales/en/`，跑过 `Design Review` 与 `i18n:check` / `typecheck` / `vitest` / `build`（入口 JS `<= 580 kB`）。

#### 3. QA 专项测试、Playwright E2E 与回流修复闭环（Agent D）
- **后端专项测试 `tests/backend/test_delivery_loop.py` 必测 10 类边界场景**：
  1. I1 正常预演回执（字段 Diff + 门禁通过 + 预计 Outbox 通知 + 交期影响 + 指纹）与**断言回滚后 DB / `outbox_events` / `delivery_ledger` 均零增量**；
  2. I1 门禁拦截预演（如软件未达「待上机验证」强推「测试中」→ 出红卡、`can_confirm=false`、调用 confirm 拒绝）；
  3. I1 世界状态漂移保护（提议后后台改了 `lock_version` 或软件状态 → confirm 返回 409 `world_state_drifted`）；
  4. I1 危险工具隔离（`apply_workflow` 不进事务回滚沙盒、不误提交）；
  5. I5 交付证据链追加、全链校验通过，以及**模拟直接 SQL 篡改一行后 `/ledger/verify` 精准检出 `valid=false` 与 `broken_seq`**；
  6. I5 Meta-DELIVER 交接记录写入与校验；
  7. I2-L0 方案变更抽取 `affected_domains` 写入审计，且 LLM 失败时 fail-closed 仍安全清空三方签核；
  8. I3a 反事实交期沙盘 `simulate_schedule` 计算出准确目标日偏移，且**断言零写库**；
  9. 权限与模式隔离（非测试角色强推「测试中」403、`ongoing` 项目不报交付基线延期风险）；
  10. Mock 软件 Jira 推进至「待上机验证」解锁转测交接 + `delivery-metrics` 聚合准确。
- **Playwright E2E `web/e2e/competition-delivery-loop.spec.ts`**：覆盖登录 → 对 `ELEC-94` 触发带回执确认卡（先红后绿）→ 查看交接面板与影响域 → 在摘要页点击「校验证据链」全绿并核对效能指标。
- **阶段 4B 回流修复闭环**：运行 `/code-review`（`baseline-pre-comp..HEAD`）+ `Chrome DevTools` 实测 + 核查赛前基线 2 条既有单测差异（`test_help_kb.py`、`test_software_readiness.py::test_create_cannot_start_in_testing`），交回 Dev 修复并由 QA 复测全绿。

---

## 三、Qoder 4-Agent 增量接力分工表

| 阶段 | Agent 角色 | 核心交付物 | 交接文档 | 对应 Git Commit |
|---|---|---|---|---|
| 阶段 1A（已完成） | **Agent A** | 初版 4 阶段投影 PRD 与安全边界冻结 | `01-prd-architecture.md` v1 | `2cbe741`（保留不删） |
| 阶段 1B（已完成） | **Agent A** | 增量升级 PRD 至 v2：冻结 I1 回执与指纹、I5 `0033` 哈希链+Meta-DELIVER、I2-L0/L1、I3a 反事实沙盘与 Mock Jira 契约 | 更新 `docs/deliver/01-prd-architecture.md`（v2） | `c086a0d` |
| 阶段 2（已完成） | **Agent B** | 按 `Superpowers` TDD 实现 I1（含 PG 行锁结算）/I5/I2-L0/I2-L1/I3a + `0033` + `delivery_loop` + Mock Jira + 沙箱 + Meta 脚本 | `docs/deliver/02-backend-handoff.md` | `aea8304` |
| 阶段 3（已完成） | **Agent C** | 实现懒加载 `ActionReceipt`、`DeliveryLedgerCard`、`DeliveryLoopPanel`、`DeliveryMetricsCard` 与影响域/L1 冲突 UI，过 `Design Review` 与四道门 | `docs/deliver/03-frontend-handoff.md` | `05defa3` |
| 阶段 4A（已完成） | **Agent D** | 边界单测（15）+ I4 门禁差分（12）+ PG I1 结算 + E2E + 验收报告 | `docs/deliver/04-qa-delivery-report.md` | `e1340fa`、`d1a3100` |
| 阶段 4B（主体已完成至 `9cf857f` · 仅余前端 `.mjs` Windows 路径微补丁与 PPT） | **Dev → Agent D** | 已完成 3 处缓存联动、`sync_only`、403 隐藏、`ongoing` 挂载、翻译、Windows 双平台锁、`_private` 返回修复、`playwright.config.ts` Windows Python 适配、`no_op` 审计码加固并锚定 Meta-DELIVER（`head_seq=7`）；仅余基线 `web/scripts/*.mjs` 的 `fileURLToPath` 兼容微补丁 + Windows 同事机实测 + PPT 生成 | `04-qa-delivery-report.md`（已同步） | `3d6c7f0`、`897ca3c`、`90e3f09`、`d82648a`、`e22ba36`、`9cf857f` |

---

## 四、可直接复制发给 Qoder 的分阶段指令模板

### 指令 1B：让 Agent A 增量升级 PRD 至 v2（现在立刻投喂）

```text
请以【Agent A：需求分析与架构师】角色执行阶段 1B 任务（仅升级架构与契约文档，暂不修改业务代码）。
请启用已安装的 `Superpowers`（explore → design → plan）和 `Architecture Visualization`。

背景说明：
完成 v1 PRD（commit 2cbe741）后经团队复盘：仅做 4 阶段交接状态条 + 推进按钮创新深度不足，容易被归类为普通工作流看板与 HITL 卡片。现决定在保留 v1 安全红线与 Mock Jira 底座的前提下，升级为团队共识的「先预演，再点头，后留证」架构（M 档 + I3a）：
- I1：副作用预演回执（SQLAlchemy SAVEPOINT 回滚沙盒）+ 世界状态 SHA-256 指纹
- I5：SHA-256 交付证据链（Alembic 0033 追加表 + `/ledger/verify` 防篡改校验 + Meta-DELIVER 导入 Qoder 4-Agent 交接记录）
- I2-L0：跨专业接口影响域标注（扩展 `scheme.compare_notes`，不放宽三方全清不变量）
- I3a：复用 I1 沙盒的只读反事实交期预演工具 `simulate_schedule`
（明确不做 I2-L2 精准豁免重签、不做 I3b 概率图，严控工期与风险。）

请先核查源码并阅读：
1. mira-bundle/06-Qoder多Agent开发计划.md（最新终版）
2. mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md（保留你的 v1 基线证据与安全红线）
3. backend/services/agent_tools.py（重点核查 prepare/propose/execute_action 与 apply_workflow 内部 commit）、backend/services/issues.py、backend/services/scheme.py、backend/services/schedule_cascade.py、backend/models/outbox.py

任务要求：
在保留 `docs/deliver/01-prd-architecture.md` 既有核心结论的基础上增量升级至 v2：
1. 文档顶部新增「v1 → v2 需求升维变更说明」；
2. 明确写出回滚沙盒源码级可行性结论与避坑清单（例如：显式排除内部带 `db.commit()` 的 `apply_workflow` 与 `apply_cascade`；区分硬权限/参数错误 vs 门禁拦截红卡；预演期间禁用 `ledger.append()` 且保证 `outbox_events` 回滚零残留；处理 `software_jira_key` 变更的只读抓取超时）；
3. 用 `Architecture Visualization` 更新架构图与数据流图（展示「预演沙盒 → 世界指纹结算 → 哈希证据链 + Meta-DELIVER」）；
4. 冻结 I1 回执 JSON 与指纹字段、I5 `0033` 表结构与校验接口、I2-L0 `affected_domains` 格式、I3a `simulate_schedule` 接口、Mock 软件 Jira 与 4 阶段交接/效能接口契约；
5. 冻结移交给 Agent D 的 10 类必测边界用例清单（特别包含「预演零副作用断言」「世界状态漂移 409」「SQL 篡改一行校验变红」「apply_workflow 安全隔离」）。

完成后输出 v2 关键设计摘要供我人工确认，确认后再启动 Agent B。
```

### 指令 2：交接给 Agent B（后端核心引擎 + 0033 迁移 + Mock Jira + 沙箱）

```text
请以【Agent B：后端与联调工程师】角色承接 mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md（v2），执行阶段 2 后端开发任务。
请遵循 `Superpowers`（plan → TDD → self-review）与 AGENTS.md 约束，严禁读取或泄露 `.env` / `data/llm_settings.json`。

具体要求：
1. 严格按 v2 契约实现：
   - I1 副作用预演回执与世界状态指纹（`backend/services/dry_run.py` + 集成 `agent_tools.py` 与 `routers/agent.py`）：
     * 使用 SQLAlchemy SAVEPOINT 预演允许清单内的写工具，产出字段 Diff、门禁裁决、预计通知、交期影响与 SHA-256 世界状态指纹；
     * 严格排除 `apply_workflow` 与 `apply_cascade` 不进回滚沙盒；门禁拦截生成 `can_confirm=false` 红卡；confirm 时重算指纹防漂移（409）；
   - I5 交付证据链与 Meta-DELIVER（Alembic `0033_delivery_ledger.py`，`down_revision="0032"` + `backend/services/ledger.py` + 路由 `/api/projects/{key}/ledger` & `/ledger/verify` + `scripts/demo/record_meta_handoff.py`），确保预演期间强制暂停账本写入；
   - I2-L0 跨专业影响域标注（扩展 `backend/services/scheme.py` 的 `compare_notes` 与 `SchemeReview`，保持 fail-closed 与三方全清不变量）；
   - I3a 反事实交期沙盘（`POST /api/projects/{key}/simulate-schedule` + 只读 Agent 工具 `simulate_schedule`，复用回滚沙盒且零写库）；
   - 保留底座：`delivery_loop.py`（4 阶段纯投影、`advance`、`delivery-metrics`）、`scripts/demo/mock_software_jira.py`（127.0.0.1:18787 中文控制台支持推至待上机验证/推迟交期/重置）、`scripts/demo/seed_competition_sandbox.py --reset`；
2. 本地执行 `.venv/bin/python -m alembic upgrade head` 验证迁移通过（SQLite 与 PostgreSQL 均兼容）；
3. 自测验证：
   - `.venv/bin/ruff check` 覆盖全部新增与修改 Python 文件，0 报错；
   - 运行既有核心单测（`test_agent` / `test_scheme_confirmation` / `test_software_readiness` / `test_schedule_cascade`）确认零回归；
4. 产出交接文档 `mira-bundle/MET_Jira/docs/deliver/02-backend-handoff.md`，附上实测接口 JSON、迁移结果、Mock Jira 启动方式及移交给 Agent C/D 的注意事项。
```

### 指令 2B：Agent B 收尾补丁（在提交阶段 2 前发给当前 Agent B，补齐 PostgreSQL 结算 + I2-L1）

```text
请继续以【Agent B：后端与联调工程师】角色，在当前未提交的阶段 2 成果上做两处关键收口补丁（完成后再统一 commit 并进入 Agent C）：

1. 打通 PostgreSQL 下的 I1 预演与确认结算（关键）：
   - 核查 `02-backend-handoff.md` 中“I1 目前仅支持 SQLite、PostgreSQL 保持 fail-closed”的限制：我们本地运行环境（:8800）连接的是 Docker PostgreSQL 16（127.0.0.1:5433）。
   - 请补齐 PostgreSQL 分支的预演隔离与确认结算：确认结算时对目标 Issue（及同项目必要记录）使用 `SELECT ... FOR UPDATE` 行锁串行化重授权、世界状态指纹复核、真实写库与 `delivery_ledger` 同事务追加（避免并发写错乱），并用本地 PostgreSQL 实测验证 I1 预演与确认全链路通过。
2. 补上 I2-L1 方案提交前自相矛盾探测拦截（`backend/services/scheme.py`）：
   - 在方案发起会签（submit/lock）前增加接口一致性检测：若同一方案说明内部存在互相矛盾的技术接口描述（例如前面写 24V NPN 后面写 PNP 逻辑、波特率/协议冲突等），直接返回结构化 409（含冲突字段/摘要 `conflicts`）拦截发起，不让带病方案流入会签；
   - 保持现有 fail-closed 与三方全清安全规则不动；在 `seed_competition_sandbox.py` 可顺手说明一条矛盾示例文本供演示测试。
3. 跑通 `.venv/bin/ruff check` 与核心单测，同步更新 `docs/deliver/02-backend-handoff.md` 后再做阶段 2 commit。
```

### 指令 3：交接给 Agent C（前端回执卡 + 证据链校验 + 交接与影响域/矛盾 UI）

```text
请以【Agent C：前端工程师】角色承接 docs/deliver/01-prd-architecture.md（v2）和 02-backend-handoff.md，执行阶段 3 前端开发任务。
请配合 `Superpowers` 与 `Design Review` 执行开发与界面审查。

具体要求（所有新增大组件务必懒加载，严守入口 JS <= 580 kB）：
1. 确认卡副作用预演回执（`web/src/components/ActionReceipt.tsx`，接入 `AiPanel` 确认卡）：
   - 红/黄/绿三态展示字段 Diff、门禁裁决与缺失项、预计通知收件人、交期影响天数与世界状态指纹短码；
   - `can_confirm === false` 时禁用「确认」按钮并清晰展示阻塞原因；遇 `world_state_drifted` 提示重新预演；
2. 交付证据链校验卡与效能指标卡（`DeliveryLedgerCard.tsx` + `DeliveryMetricsCard.tsx`，接入项目 `Summary` 页）：
   - 点击「校验证据链」调用 `/ledger/verify`，实时展示绿盾校验通过或红警精确断裂行号 `broken_seq`，支持切换查看「产品交付记录」与「Meta-DELIVER（Qoder 多 Agent 交接）」；
   - 展示 4 项量化效能指标，`ongoing` 模式明确提示不启用交付基线风控；
3. 问题详情页交接面板与影响域/矛盾徽标（`DeliveryLoopPanel.tsx` + `SchemeSign.tsx` 增量）：
   - 展示 4 阶段交接状态、主动交接按钮、审计轨迹；
   - 在 `SchemeSign.tsx` 中高亮受影响专业域（L0 重点复核提示）与接口变更要点；当发起会签触发 L1 自相矛盾拦截（409 `conflicts`）时，在界面清晰标红冲突细节阻止提交；
4. 质量硬校验（全部必须通过）：
   - 补齐 `web/src/locales/en/` 精炼英文翻译；
   - 执行 `Design Review` 审查并修正 UI 问题；
   - 在 `web/` 目录运行 `npm run i18n:check && npm run typecheck && npm test && npm run build`（验证入口 JS <= 580 kB）；
5. 产出交接文档 `mira-bundle/MET_Jira/docs/deliver/03-frontend-handoff.md`，记录包体数据、Design Review 结论及 E2E 选择器。
```

### 指令 4：交接给 Agent D（10 类边界单测 + Playwright E2E + 回流修复 + Meta-DELIVER 写入 · **主体已完成 `3d6c7f0`/`e1340fa`/`897ca3c`/`d1a3100`**）

> **当前进展同步（2026-12-02 23:35 / 对外口径统一为 `04`）**：Agent D 已完成 10 类边界单测（15 项）+ I4 门禁差分（12 项，合计 27 项）+ PG 16 I1 结算（1 项）+ 全量后端回归（396 passed, 12 skipped）+ Playwright 交付闭环 E2E（`competition-delivery-loop.spec.ts` 5.8s，全套 28/30）+ 阶段 4B 核心回流修复（`3d6c7f0`）+ Meta-DELIVER 入链（`897ca3c`，`head_seq=7`，`head_hash=fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1`）+ Windows 脚本兼容（`90e3f09`，3 项非 POSIX 单测；`d82648a` 补 PowerShell 示例）。余：过程截图归档与 PPT 生成。
> **如已跑完上述阶段，请勿重复重做指令 4，直接投喂下方「指令 4B-Win」补齐 Windows 兼容与 `/code-review` 收尾即可。**

```text
请以【Agent D：QA 测试与验收工程师】角色承接 docs/deliver/01、02、03，执行阶段 4 独立验收与回流修复闭环。
请配合 `Superpowers`、`Chrome DevTools`（实测前端无 Console Error / 5xx）及 Qoder 内置 `/code-review`（审查 `baseline-pre-comp..HEAD`）。

具体要求：
1. 编写后端专项测试 `mira-bundle/MET_Jira/tests/backend/test_delivery_loop.py`（及配套单测），完整覆盖 v2 PRD 冻结的 10 类边界场景（含预演后 DB/outbox/ledger 零增量、红卡不可确认、世界指纹漂移 409、`apply_workflow` 隔离、SQL 篡改一行 `/ledger/verify` 精准断红、Meta-DELIVER 链校验、I2-L0 fail-closed 与 **I2-L1 接口矛盾拦截 409**、I3a 反事实零写库、越权 403、`ongoing` 隔离与 Mock Jira 转测），同时补充 **PostgreSQL I1 结算实测** 与 **I4 门禁差分测试**（声明门禁规则矩阵，逐条生成“只违反这一条”的状态并与真实 `update_issue` / `advance` 返回码做差分校验，抓出不一致）。
2. 编写端到端 Playwright 测试 `mira-bundle/MET_Jira/web/e2e/competition-delivery-loop.spec.ts`（空闲端口 `PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820`）。
3. 执行【阶段 4B：回流修复闭环】：
   - 用 `/code-review` 审查 `baseline-pre-comp..HEAD`，结合 I4 门禁差分测试发现与 `Chrome DevTools` 实机浏览器抽查（含 `03-frontend-handoff.md` 留下的键盘可达性、可视布局与第 4 节选择器验证）；
   - 重点复核并回流修复已排查到的 3 处前端缓存失效联动细节（修复时注意全站 CSS 剩余余量仅约 `0.6 kB` / `262,000 B`、入口 JS 仅约 `2.4 kB` / `580,000 B`，勿破坏包体预算）：
     * `DeliveryLoopPanel.tsx` 失效键名 `['delivery-ledger', currentProject]` 与 `DeliveryLedgerCard.tsx` 查询键 `['ledger', projectKey]` 不一致，导致弹窗确认交接后 `Summary` 证据链不自动刷新；
     * `IssueDetail.tsx`（`SchemeCard` 通过 `usePatchIssue` 提交方案会签后）未同步失效 `['delivery-loop', issue.key]`，导致 L0 影响域提示 `SchemeReviewNotice` 不立即显示；
     * `AiPanel.tsx` 确认写操作后仅调 `useInvalidateIssues()`，未同步失效 `delivery-loop` / `delivery-metrics` / `ledger`；
   - **Windows 本机脚本兼容性补齐（必修）**：`scripts/demo/seed_competition_sandbox.py` 与 `scripts/demo/record_meta_handoff.py` 当前直接 `import fcntl` 并使用 `os.getuid()`、`st_mode & 0o077`、`os.O_NOFOLLOW`（Windows Python 不支持，运行直接报错）。需改为：仅在 POSIX（`os.name == "posix"`）走 `fcntl` + uid/mode 校验，Windows 下改用 `msvcrt.locking`（或线程/文件锁）并跳过 `getuid` / `O_NOFOLLOW`（`getattr(os, "O_NOFOLLOW", 0)`），同时保留路径位于系统 `tempdir` 内且非 symlink 校验；并在 `02-backend-handoff.md` / `04` 注明 Windows PowerShell 启动命令（`.venv\Scripts\python.exe`）。
   - 同步排查赛前基线遗留差异（如 `test_help_kb.py`；并确认 `02-backend-handoff.md` 中 `no_op` 文案与后端实际 `"noop"` 字段一致）；
   - 将所有真实缺陷整理为问题单交回 Dev 修复（独立 fix commit），再由 QA 复测至全绿！
4. 执行 `scripts/demo/record_meta_handoff.py` 将本次 4 个 Agent 的交接文档哈希、Commit SHA 与测试结论写入交付证据链，验证 `/ledger/verify` 全绿，并将最终 `head_seq` 与 `head_hash` 记入交接报告与最终 commit message（防尾部截断外部锚点）。
5. 创建最终验收报告 `mira-bundle/MET_Jira/docs/deliver/04-qa-delivery-report.md`，记录测试汇总、回流修复前后对照、赛前 vs 赛时边界说明以及诚实的已知局限（主动声明参考先例、哈希链为“篡改可察觉”而非物理不可改、演示为脱敏模拟数据）。
```

### 指令 4B-Win & 4D-Review：双端兼容与文档局限收口（已完成 `90e3f09` → `9cf857f` → `2fc6e88` → `7dcca59`）

> **双端收口已完成同步（2026-12-02 23:35）**：demo 脚本双平台锁、`record_meta_handoff.py` `_private()` 返回修复、`playwright.config.ts` 平台自适应 `METJIRA_PYTHON`、`delivery_advance.py` 无阻塞项 `no_op` 审计码兜底、`web/scripts/*.mjs` `fileURLToPath` + `.gitattributes`、`seed_competition_sandbox.py` 回环 `NO_PROXY` 保护及 `01`/`02`/`04` 文档局限补记均已合入（`9cf857f` → `2fc6e88` → `f43f165` → `ff29146` → `7dcca59`）；所有对外测试口径已统一为 `docs/deliver/04-qa-delivery-report.md`。
> **下方「指令 4C-WinBuild」已于 `2fc6e88` 完成留档；接下来直接投喂「终版指令 5」生成路演 PPT 即可。**

### 指令 4C-WinBuild：修复 Windows 下 `npm run i18n:check` 与 `npm run build` 的 `URL.pathname` 报错 + `.gitattributes`（2 分钟收口）

```text
请以【Dev → QA】角色在当前 `feat/deliver-loop`（`9cf857f`）上做一个最小跨平台构建补丁（不触碰任何业务组件与包体预算）：

背景：队友在 Windows 上执行 `npm run i18n:check` 和 `npm run build` 时，赛前基线遗留的 4 个 Node 脚本使用了 `new URL(..., import.meta.url).pathname`，在 Windows Node 下会生成 `/C:/Users/...`，经 `path.win32.resolve/join` 后变成非法的 `\C:\Users\...`（触发 ENOENT/EINVAL）；同时 Windows 默认 `core.autocrlf=true` 会把 `login.css`/`tokens.css`/`trace-background.js` 检出为 CRLF，导致 `check-mira-theme.mjs` 的 SHA-256 校验报 `Mira theme drift`。

请修改：
1. 在以下 4 个构建检查脚本中引入 `import { fileURLToPath } from 'node:url'`，把所有 `new URL(..., import.meta.url).pathname` 替换为 `fileURLToPath(new URL(..., import.meta.url))`：
   - `mira-bundle/MET_Jira/web/scripts/check-i18n.mjs`
   - `mira-bundle/MET_Jira/web/scripts/check-mira-theme.mjs`
   - `mira-bundle/MET_Jira/web/scripts/check-bundle.mjs`
   - `mira-bundle/MET_Jira/web/scripts/prune-old-assets.mjs`
2. 在仓库根目录新增 `.gitattributes`（内容：`* text=auto eol=lf`），确保 Windows 与 macOS 检出一致的 LF 行尾，保护上游主题文件 SHA-256 稳定。
3. 在 `web/` 复测 `npm run i18n:check && npm run typecheck && npm test && npm run build`，确认全部通过且包体预算不变（入口 JS 577.6/580 kB，全站 CSS 261.4/262 kB）。
4. 独立提交：`fix(web): use fileURLToPath in build checks and enforce LF for Windows compatibility`。
```

### 终版指令 5：调用 Qoder `PPT` Plugin 自动生成 3–5 页路演 PPT（直接复制投喂）

```text
请调用已安装的 Qoder `PPT` Plugin（@Qoder），读取仓库内的真实工程交付物，为我们自动生成一份参加「DELIVER / 全流程交付」赛道的路演说明 PPT（16:9 比例，严格控制在 **5 页以内**，少字多图、信息密度清晰、可直接上台演示）。

请严格依据以下仓库真实文件与实测数据生成（严禁编造未经实测的数据）：
1. `mira-bundle/01-报名提案填写稿.md`
2. `mira-bundle/MET_Jira/docs/deliver/01-prd-architecture.md`（v2「先预演，再点头，后留证」架构与 Mermaid 图）
3. `mira-bundle/MET_Jira/docs/deliver/02-backend-handoff.md`、`03-frontend-handoff.md`、`04-qa-delivery-report.md`
4. `mira-bundle/08-人工验收与路演闭环讲解手册.md`

### 5 页逐页结构与核心内容要求（严格 5 页，不超页）：

- **第 1 页｜封面 + 核心痛点与诚实定位**
  - 主标题：`Mira：机电软协同研发的可信 AI 交付控制面`
  - 副标题：`先预演，再点头，后留证 —— 跨专业接口契约 × 回滚沙盒回执 × Meta-DELIVER 证据链`
  - 赛道：`DELIVER / 全流程交付`
  - 三大工业研发真实痛点：① 机电软跨专业方案“带病盲签”（NPN/PNP、波特率前后打架）；② AI 写操作 HITL“只看意图不看后果”（不知撞什么门禁、通知谁、拖慢几天）；③ 交付审计“只记日志难验篡改”。
  - 诚实基线声明：明确区分赛前基线 `baseline-pre-comp`（`4e63712`）与赛时 `feat/deliver-loop` 增量成果；主动声明借鉴业界 `plan/apply` 预演、what-if 与哈希链工程范式，演示采用本地脱敏合成数据。

- **第 2 页｜核心创新架构（对应 40% 创新性）**
  - 嵌入/重绘「先预演（SAVEPOINT 沙盒）→ 再点头（世界指纹 + PG 行锁结算）→ 后留证（SHA-256 哈希链）」闭环架构图，突出 4 个耦合机制：
    1. **I2-L0/L1 机电软接口契约与前置矛盾拦截（垂直主创新）**：提交会签前 NFKC 归一化拦截电平/协议/波特率自相矛盾（409 `scheme_conflict`）；变更重签标注受影响专业域（电气/工艺/软件）并严守“三方全清”安全不变量。
    2. **I1 一次性回滚沙盒预演回执 + 世界状态指纹**：在 `SAVEPOINT` 内真跑门禁与副作用（显式隔离含内部 `commit` 的工具）后零残留回滚，产出红/黄/绿回执卡；确认时用 PostgreSQL `SELECT ... FOR UPDATE` 行锁复核 `cjson` SHA-256 指纹，现场漂移立即 409 拒执行。
    3. **I3a 共用沙盒的反事实交期沙盘**：模拟软件单延期 N 天对项目目标日与下游单据的级联冲击，100% 零写库。
    4. **I5 SHA-256 交付证据链 + Meta-DELIVER**：业务裁决事件与 Qoder 4-Agent 研发交接同入一条仅追加哈希链，篡改任意一行 `/ledger/verify` 精准报出断裂 `broken_seq`。

- **第 3 页｜Qoder 内置 4-Agent 接力、Plugin 协同与阶段 4B 回流闭环（对应 30% 生态应用 + DELIVER 专项证据）**
  - 展示 Qoder 内置多 Agent 职责隔离与契约交接链：
    * `Agent A`（架构师）：v1（`2cbe741`）复盘升维至 v2（`c086a0d`），调用 `Architecture Visualization` 冻结契约与 10 类边界；
    * `Agent B`（后端）：`Superpowers` TDD 落地 I1/I2/I3a/I5、Alembic `0033`、PG 16 行锁结算与回环 Mock Jira（`aea8304`）；
    * `Agent C`（前端）：全懒加载实现回执卡/验链盾牌/闭环面板，过 `Design Review` 严控包体预算（`05defa3`）；
    * `Agent D ↔ Dev`（QA 验收与阶段 4B 回流修复闭环）：独立编写 I4 门禁差分矩阵 + E2E + `/code-review`，真实抓出并回流修复 `sync_only` 判定、前端缓存失效联动、`_private()` 漏返回、`no_op` 审计码兜底及 Mac/Windows 双端兼容（`3d6c7f0` → `e22ba36` → `9cf857f`）。
  - 点明 **Meta-DELIVER 自证**：`01~04` 四份已提交 Git blob 原字节 SHA-256 与声明测试事实已写入同一条产品证据链（`897ca3c`）。

- **第 4 页｜硬核工程验证数据与包体/双端表现（对应 30% 工程实现）**
  - 关键实测指标卡片展示（所有数字必须逐字取自 `docs/deliver/04-qa-delivery-report.md`，严禁混用其他统计口径）：
    * 后端交付验收：**交付闭环专项 27 项通过**（10 类冻结边界 **15 项** + I4 门禁差分矩阵 **12 项**）、**PostgreSQL 16 I1 结算 1 项通过**、**Windows 脚本兼容 3 项通过**；全量后端回归 **396 passed, 12 skipped**，`ruff check` **0 error**；
    * 前端与端到端：**107 文件 / 3005 条 i18n 校验通过**、`tsc --noEmit` 0 错误、Vitest **13 文件 / 49 项单测通过**、Playwright 交付闭环专项 **1 项通过（5.8s）**（全量套件 28/30，2 项为基线未改动页面规格漂移；全程 0 Console Error / 0 5xx）；
    * 严苛包体预算（全懒加载）：入口 JS **`577.6 / 580 kB`**，全站 CSS **`261.4 / 262 kB`**，零新增第三方运行时依赖；
    * 双端与容灾：支持 macOS + Windows 本地一键复现沙箱与 Mock 软件 Jira（`127.0.0.1:18787`），内置云端模型与本地 Ollama（`qwen2.5:14b`）5 秒热切换。

- **第 5 页｜2 分钟 Demo 动线、防截断外部锚点与诚实边界**
  - 现场 2 分钟一镜到底路线：① `DELIVER-3` 预演红卡拦停 → Mock Jira 切「待上机验证」→ 回执转绿指纹结算；② `DELIVER-2` NPN/PNP 矛盾 409 拦截 + L0 影响域；③ `SWJIRA-2048` 延期反事实推演零写库；④ Summary 验链绿盾 → 当场改库一行瞬间断红定位 `seq`。
  - **防尾部截断外部锚点（真实链头）**：`project = DELIVER` · `head_seq = 7` · `head_hash = fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1`。
  - **诚实已知局限与适用条件**：① 哈希链提供“篡改可察觉与断点定位”，非区块链物理防删改（靠 Git commit/PPT 外部锚点防整链重写）；② I1 当前开放受控写入集（评论/指派/受限流转/交接），其余复杂写工具保持 fail-closed；③ 跨系统联调采用契约对齐的本地回环 Mock Relay 与脱敏合成数据。
```

---

## 五、全套验收标准（Definition of Done）

- [x] `docs/deliver/01~04` 四份交接文档齐全（含 v1→v2 演进记录与阶段 4B 多轮 QA→Dev 回流修复闭环）；
- [ ] Qoder 多 Agent 分工、4 个 Plugin 调用与 `/code-review` 关键截图已归档留存；
- [x] `alembic upgrade head`（`0033`）、`mock_software_jira.py`、`seed_competition_sandbox.py --reset`、`record_meta_handoff.py` 本地一键可复现（macOS + Windows 双端均已实测跑通至 `7dcca59`）；
- [x] 后端 `ruff check` 0 报错、交付验收专项 **27 项通过**（10 类边界 15 项 + I4 门禁差分 12 项）+ **PG 16 I1 结算 1 项** + **Windows 脚本兼容 3 项** + **全量回归 396 passed, 12 skipped**（对外口径统一取自 `04`；Windows 端 10 文件补充实测 83 passed + 2 skipped）；
- [x] 前端 `i18n:check` / `typecheck` / `vitest`（13 文件 49 项）/ `build`（`577.6/580 kB`）双端全绿；
- [x] Playwright E2E `competition-delivery-loop.spec.ts` 双端全绿（Mac 5.8s，0 console error / 5xx；全量套件 28/30）；
- [x] Meta-DELIVER 证据链已入链并校验通过（`head_seq = 7`，`head_hash = fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1`）；
- [x] 已完成【指令 4C-WinBuild】（`2fc6e88`）+ 4D-Review 收口（`f43f165`/`ff29146`/`7dcca59`）+ Windows 同事机全链路实测；
- [ ] 执行【终版指令 5】调用 Qoder `PPT` Plugin 生成 3–5 页路演 PPT；
- [ ] 现场可 2 分钟内一镜到底演示「确认卡先红后绿 + 接口矛盾拦截 + 反事实推演 + 手改 DB 一行证据链当场断红」；
- [x] 所有改动集中在 `feat/deliver-loop` 分支，与 `baseline-pre-comp` 差异清晰可核验。
