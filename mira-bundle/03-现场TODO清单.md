# Mira 参赛全流程 & 现场 Todo List（2026-12-02 ~ 12-03 实战版）

> 已对照《赛事解读（参赛者版）》03/04/05/08/09/10/11 节全面更新。
> - **挑战方向**：`DELIVER / 全流程交付`
> - **规定开发时段**：**12 月 2 日 14:00 — 12 月 3 日 10:30**（10:30 参评版本定稿 / 停码锁版，10:30—11:00 提交作品材料）
> - **次日官方日程（DAY 02）**：08:45 入场 → 09:00—10:30 继续开发调试测试 → 10:30 定稿 → 10:30—11:00 提交材料 → **11:00—12:50 午餐/候场** → **12:50—15:50 现场 Demo 路演** → 16:00—16:30 评分与技术复核 → 16:30—17:30 颁奖与点评
> - **核心铁律**：14:00 后多 Agent 协作开发**全部在 Qoder 内使用其内置能力完成**，不得接入外部 Agent 工具承担协作开发；保留完整「任务 — 过程 — 结果」证据链。
> - 配套文档：直接喂给 Qoder 请用 `06-Qoder多Agent开发计划.md`；人工现场逐项核对请用 `07-现场操作说明书.md`。

---

## 阶段一：赛前准备（12 月 2 日 14:00 前完成）

- [x] **下载并整理工程与文档**：`MET_Jira` 主工程、`MET_Jira-ops` 独立运维台及参赛文档已就位。
- [x] **完成本地基线部署**：PostgreSQL 16（Docker `127.0.0.1:5433`）+ Python `.venv` + Node v22 + 前端 `web/dist` 构建完成，`http://127.0.0.1:8800/api/health` 返回 200，`admin / MetJira123!` 登录正常。
- [x] **准备 LLM 双保险方案（主用 + 离线兜底）**：
  - [x] 已在 Settings（`/settings/llm`）新增模型配置页，支持本地 Ollama / Google Gemini / OpenAI 兼容接口一键切换与自动适配；
  - [x] 主用云端：Gemini API（`gemini-4-neon`，已验证 `reachable: true` + `tool_mode: native`）；
  - [x] 离线兜底：本地 Ollama（`qwen2.5:14b`，已验证 `reachable: true` + `tool_mode: native`）。
- [x] **生成本地演示沙箱初版数据**：`scripts/demo/seed_local_cases.py --reset` 已验证可用（4 个项目 + 5 个标杆 Case + 基线 v1 + 级联阻塞链 + 7 个多角色账号）。
- [x] **跑通赛前基线测试并记录现状**：
  - 前端：`i18n:check` / `typecheck` / `vitest` (33/33) / `build` (`579.9/580 kB`) 全绿；
  - 后端：`pytest` 326 passed / 8 skipped / 2 处赛前既有失败（`test_help_kb.py` 标题文本差异、`test_software_readiness.py` 初始状态校验，已如实记录，可在赛时由 QA Agent 一并排查验证）。
- [x] **确认 Playwright 浏览器就绪**：Chromium 已装入 `~/Library/Caches/ms-playwright/`，`e2e/login.spec.ts` 冒烟 3/3 通过（运行 E2E 时带 `PATH="../.venv/bin:$PATH"`）。
- [x] **打赛前基线 Git Tag**：`baseline-pre-comp`（`4e63712`）已打标并推送 GitHub，作为开赛核验起点。
- [x] **在 Qoder 中打开工程并安装 4 个核心 Plugin**：`Superpowers`、`Architecture Visualization`、`Design Review`（/ `Chrome DevTools`）、`PPT`，同时确认内置 Multiagent 与 `/code-review` 可用。
- [ ] **开赛前确认官方边界**：确认《05 节》中“参赛作品自身调用外部模型 API”的官方口径（如限海外 API，立即在 `/settings/llm` 秒切本地 Ollama 或百炼）。

---

## 阶段二：规定开发时段（12 月 2 日 14:00 — 12 月 3 日 10:30，全程 Qoder 内置多 Agent）

> **核心主需求（终版 · 查重校准）**：《Mira 可信交付控制面：机电软接口契约与矛盾拦截（I2-L0/L1）× 副作用预演回执（I1）× 反事实沙盘（I3a）× Meta-DELIVER 证据链（I5）》
> 详细指令与 4-Agent 分工契约见 `06-Qoder多Agent开发计划.md`。

### Milestone 1：开赛建分支 & Agent A 需求升级与架构拆解（12/2 14:00—15:20）
- [x] 拉出赛事开发分支：`git checkout -b feat/deliver-loop`（基线为 `baseline-pre-comp`）。
- [x] **Agent A v1 初版 PRD（`2cbe741`）已产出并保留历史**。
- [x] **Agent A v2 架构 PRD（`c086a0d`）已产出并含 `Architecture Visualization` 架构图**。
- [ ] 向技术组报备初始项目版本（`4e63712`）与本轮主需求。
- [ ] 截图留存 Qoder Agent A v1→v2 升级过程记录。

### Milestone 2：Agent B 预演沙盒/证据链引擎 + PostgreSQL 行锁补丁 + I2-L1 矛盾拦截（12/2 15:20—18:45 · 已完成 `aea8304`）
- [x] 由 **Agent B（后端开发 Agent）** 承接 `01-prd-architecture.md`（v2）并执行**指令 2B 补丁**，实现：
  - [x] I1 回滚沙盒预演器与世界状态指纹（`dry_run.py` + `agent_tools.py` + `routers/agent.py`；排除 `apply_workflow`/`apply_cascade`，门禁拦截出红卡，confirm 漂移返回 409，**同时打通 SQLite 与 PostgreSQL `SELECT ... FOR UPDATE` 结算**）；
  - [x] I5 交付证据链（Alembic `0033_delivery_ledger.py` + `ledger.py` + `/ledger/verify` + `scripts/demo/record_meta_handoff.py`；预演期间禁用写入）；
  - [x] I2-L0 + L1 跨专业接口影响域标注与**提交前自相矛盾探测拦截**（`scheme.py`，保持 fail-closed 与三方全清不变量）；
  - [x] I3a 只读反事实交期沙盘（`/simulate-schedule` + 只读 Agent 工具 `simulate_schedule`）；
  - [x] 底座：`delivery_loop.py`（4 阶段投影、`advance`、`delivery-metrics`）、`mock_software_jira.py`、`seed_competition_sandbox.py --reset`。
- [x] 跑通 `alembic upgrade head`、`ruff check`、PostgreSQL I1 实测（11 passed）与核心单测（126 passed），产出 `docs/deliver/02-backend-handoff.md` 并提交 `aea8304`（待补截图留存）。

### Milestone 3：Agent C 前端回执卡 + 证据链校验 + 交接与影响域/矛盾 UI（12/2 19:30—21:30 · 已完成 `05defa3`）
- [x] 由 **Agent C（前端开发 Agent）** 承接 `01`（v2）与 `02` 交接文档，实现（全部懒加载）：
  - [x] `ActionReceipt.tsx`（AI 确认卡红/绿副作用回执 + 世界状态指纹）；
  - [x] `DeliveryLedgerCard.tsx` + `DeliveryMetricsCard.tsx`（一键校验证据链绿/红断链提示 + Meta-DELIVER 视图 + 4 项效能指标）；
  - [x] `DeliveryLoopPanel.tsx` + `SchemeSign.tsx` 影响域徽标与 L1 矛盾拦截 409 冲突提示；
  - [x] 补齐 `web/src/locales/en/` 英文翻译，保持入口包体 `577.6 kB <= 580 kB`、全部 CSS `261.4 kB <= 262 kB`。
- [x] 产出交接文档 `docs/deliver/03-frontend-handoff.md`，完成 `Design Review` 审查并跑通 `npm run i18n:check && npm run typecheck && npm test && npm run build`，提交 `05defa3`（待补截图留存；真实浏览器视觉/键盘走查与 3 处查询刷新小问题转入 Milestone 4）。

### Milestone 4：Agent D 边界单测 + I4 门禁差分 + E2E + 回流修复 + Meta 链锚定（主体 + Windows 脚本兼容已完成 `3d6c7f0`..`d82648a` · 余 E2E 启动器与截图）
- [x] 由 **Agent D（测试与验收 Agent）** 承接全部交接产物，独立编写并执行：
  - [x] 后端专项 `pytest`（10 类边界 15 项 + PostgreSQL I1 结算 + **I2-L1 矛盾拦截 409** + **I4 门禁差分测试 12 项** + Windows 脚本兼容 3 项 + 全量回归 399 passed）；
  - [x] 全链路 Playwright E2E（`web/e2e/competition-delivery-loop.spec.ts` 5.8s 通过，0 console error / 5xx）；
  - [x] 完成阶段 4B 核心回流修复并提交 `3d6c7f0`（`isSyncOnlyResult` 文案、3 处缓存刷新、403 旧数据隐藏、`ongoing` 指标挂载、`SCHEDULE_*` 翻译、无障碍焦点、基线单测遗留修复）与 `d1a3100`（E2E 样本种子）；
  - [x] 执行 `record_meta_handoff.py` 把 4-Agent 交接记录写入证据链并校验全绿（`897ca3c`，`head_seq = 7`，`head_hash = fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1`）；
  - [x] 产出最终验收报告 `docs/deliver/04-qa-delivery-report.md`（`e1340fa`），并已 push 至 `origin/feat/deliver-loop` 供队友审核。
- [ ] **阶段 4B 尾项收口（发 `06` 中【指令 4B-Win】给 Qoder）**：
  - [x] 补齐 **Windows 演示脚本兼容**（`seed_competition_sandbox.py`、`record_meta_handoff.py` 条件 `fcntl`/`msvcrt.locking`、`getattr(os, "O_NOFOLLOW", 0)`、POSIX-only uid/mode 校验）并复测（`90e3f09`，3 项单测 + 无 `.env` 冒烟；`d82648a` 补 PowerShell 示例）；
  - [ ] 补 `playwright.config.ts` 的 `python3` → 平台自适应（`METJIRA_PYTHON`）与 `02-backend-handoff.md` Windows 说明；
  - [ ] Windows 实机复测并补跑 `/code-review`，截齐 Qoder 4-Agent / Plugin / Review 过程截图。

---

## 阶段三：DAY 02 官方日程（12 月 3 日）

| 时间 | 官方安排 | 我方动作 |
|---|---|---|
| **08:45—09:00** | 选手入场 | 到场、通电、确认 Docker / Mira `:8800` / Mock Jira `:18787` / Ollama |
| **09:00—10:30** | 继续开发、调试及测试 | Agent D 收尾 + 6 件套整理 + PPT + Demo 彩排与兜底录屏 |
| **10:30** | 参评版本定稿 | 打 `final-submission` 标签，停码 |
| **10:30—11:00** | 提交作品材料 | 钉钉表单上传 6 件套 |
| **11:00—12:50** | （日程空档） | **午餐 + 候场**；设备保持待命，不再改代码 |
| **12:50—15:50** | 现场 Demo 路演 | 5 分钟路演（按上场顺序）；严格用锁定版本 |
| **16:00—16:30** | 评分与技术复核 | 待命应答技术组抽查 |
| **16:30—17:30** | 颁奖与点评 | 听点评、记录反馈 |

### 09:00—10:30 收尾清单
- [ ] **准备提交 6 件套（严格对照 08 节）**：
  1. 可运行 Demo（本地启动脚本 + 一键重置沙箱脚本 + Mock 软件 Jira）；
  2. 源码与锁定版本（`baseline-pre-comp..final-submission` 变更清单）；
  3. 3–5 页项目说明 PPT（调用 Qoder `PPT` Plugin 生成并微调）；
  4. Qoder 工具使用记录（关键对话、执行截图、所用 Skills 说明）；
  5. 测试结果报告（实测输出 + 如实说明已知局限与适用条件）；
  6. DELIVER 专项证据（`docs/deliver/01~04` 多 Agent 分工与任务交接记录）。
- [ ] **2 分钟 Demo 掐表彩排 + 录兜底视频**：
  - 完整执行一次沙箱重置，掐表在 **2 分钟内** 跑通核心闭环；
  - 录制一段 2 分钟无剪辑实操兜底视频；
  - 备好多角色浏览器窗口（PM/admin、Mock Jira 控制台、验证终端）。
- [ ] **10:30 严格停码锁版（参评版本定稿）**：
  - `git commit -m "chore(deliver): lock final submission (ledger head_seq=<N>, head_hash=<hash>)" && git tag final-submission && git push origin feat/deliver-loop --tags`
  - 记录最终 Commit SHA 与证据链 `head_seq`/`head_hash`；**10:30 后不再改动任何代码、配置或影响核心结果的内容**。

---

## 阶段四：材料上传、午餐候场与路演（12 月 3 日 10:30 以后）

- [ ] **10:30—11:00**：通过指定钉钉表单上传全部 6 件套材料，核对附件可正常打开。
- [ ] **11:00—12:50**：午餐 + 候场；确认笔记本电量、投屏线、Demo 窗口与兜底视频仍可用。
- [ ] **12:50—15:50 现场 Demo 路演**（5 分钟分配，对照 09 节）：
  - `0:00—1:00` 核心问题与目标（明确区分赛前基线与赛时主需求、主动声明借鉴业界范式、锚定机电软门禁与 Meta-DELIVER 创新）；
  - `1:00—3:00` 2 分钟高能可运行 Demo（I1 回执先红后绿 + Mock Jira → I2-L0/L1 接口矛盾拦截与影响域 → I3a 反事实沙盘 → I5 当场篡改 DB 校验断红）；
  - `3:00—4:00` 技术实现与 Qoder 多 Agent 分工交接过程（含 I4 门禁差分 & 回流修复）+ 测试验收结果；
  - `4:00—5:00` 评委问答（备好 5 秒 `git diff --stat` 与诚实边界速答）。
- [ ] **16:00—16:30**：评分与技术复核待命。
- [ ] **16:30—17:30**：颁奖与点评。
