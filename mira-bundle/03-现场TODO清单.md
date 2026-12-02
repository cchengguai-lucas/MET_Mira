# Mira 参赛全流程 & 现场 Todo List（2026-12-02 ~ 12-03 实战版）

> 已对照《赛事解读（参赛者版）》03/04/05/08/09/10/11 节全面更新。
> - **挑战方向**：`DELIVER / 全流程交付`
> - **规定开发时段**：**12 月 2 日 14:00 — 12 月 3 日 10:30**（10:30 统一停码锁版，10:30—11:00 仅上传材料）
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

> **核心主需求（Epic v2 · 方向 1 升级版）**：《为 Mira 软硬件协同研发平台构建「耦合交付沙盘：变更冲击波推演 × 帕累托恢复求解器 × 契约漂移门禁」》
> 详细指令与 4-Agent 分工契约见 `06-Qoder多Agent开发计划.md`。

### Milestone 1：开赛建分支 & Agent A 需求升级与架构拆解（12/2 14:00—15:10）
- [x] 拉出赛事开发分支：`git checkout -b feat/deliver-loop`（基线为 `baseline-pre-comp`）。
- [x] **Agent A v1 初版 PRD（`2cbe741`）已产出并保留历史**。
- [ ] 向技术组报备初始项目版本（`4e63712`）与升级后主需求。
- [ ] 在 Qoder 中喂入更新后的 `06-Qoder多Agent开发计划.md`（**指令 1B**），由 **Agent A** 配合 `Superpowers` + `Architecture Visualization` 将 `docs/deliver/01-prd-architecture.md` **增量升级至 v2**（补充耦合图、`Contract Drift`、`delivery-simulate` / `delivery-recover` 契约与 10 类边界用例），`git commit` 留痕。
- [ ] 截图留存 Qoder Agent A v1→v2 升级过程记录。

### Milestone 2：Agent B 耦合交付图/求解器引擎 + Mock Jira + 效能统计（12/2 15:10—18:45）
- [ ] 由 **Agent B（后端开发 Agent）** 承接 `01-prd-architecture.md`（v2），实现：
  - [ ] `backend/services/delivery_graph.py` & `delivery_loop.py`（三层耦合图、`Contract Drift` 契约漂移比对、反事实推演 `delivery-simulate`（不写库 + 离线可用）、3 方案帕累托恢复求解器、乐观锁原子落地 `delivery-recover`、交接投影与主动动作）；
  - [ ] `scripts/demo/mock_software_jira.py`（`/api/jira/relay?key=` + 一键「模拟协议变更/延期触发 Contract Drift」+ 一键推至「待上机验证」+ 重置）；
  - [ ] `scripts/demo/seed_competition_sandbox.py --reset`（耦合阻塞链 + 已锁定契约指纹 + `ongoing` 剥离目标项目 + 效能样本）；
  - [ ] `GET /api/projects/{key}/delivery-metrics`（含契约漂移拦截统计）。
- [ ] 产出交接文档 `docs/deliver/02-backend-handoff.md`，跑通 `ruff check` 与基础接口冒烟，截图留存，`git commit`。

### Milestone 3：Agent C 前端冲击波沙盘 + 交接面板 + 效能看板（12/2 19:30—21:30）
- [ ] 由 **Agent C（前端开发 Agent）** 承接 `01`（v2）与 `02` 交接文档，实现（全部懒加载）：
  - [ ] `DeliveryBlastSandbox.tsx`（SVG 耦合图 + 突发变更推演高亮冲击波 + 3 套恢复方案对比与一键原子落地）；
  - [ ] `DeliveryLoopPanel.tsx`（4 阶段交接状态 + `Contract Drift` Diff 警报 + 主动动作 + 审计轨迹）；
  - [ ] `DeliveryMetricsCard.tsx`（4 项量化指标 + `ongoing` 隔离提示）；
  - [ ] 补齐 `web/src/locales/en/` 英文翻译，保持入口包体 `<= 580 kB`。
- [ ] 产出交接文档 `docs/deliver/03-frontend-handoff.md`，调用 `Design Review` 完成 UI 审查，跑通 `npm run i18n:check && npm run typecheck && npm test && npm run build`，截图留存，`git commit`。

### Milestone 4：Agent D 10 类边界单测 + Playwright E2E + 回流修复（12/2 21:30—23:30，次日 07:30—08:30 收尾）
- [ ] 由 **Agent D（测试与验收 Agent）** 承接全部交接产物，独立编写并执行：
  - [ ] 后端专项 `pytest`（覆盖 10 类场景：耦合图、契约漂移检测、simulate 不写库、求解器 3 方案、recover 原子落地与拆单、并发 `stale` 冲突、越权 403、会签催办/重签、`ongoing` 隔离、指标聚合）；
  - [ ] 全链路 Playwright E2E（`web/e2e/competition-delivery-loop.spec.ts`）；
  - [ ] 执行 `/code-review` + `Chrome DevTools` 实测 + 排查基线 2 条遗留单测，将问题交回 Dev 修复并复测全绿。
- [ ] 产出最终验收报告 `docs/deliver/04-qa-delivery-report.md`（含回流修复前后对照、已知局限与适用条件），全绿后 `git commit` 并 push 分支备份。

---

## 阶段三：材料整理、彩排与锁版（12 月 3 日 08:30 — 10:30 停码）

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
- [ ] **10:30 严格停码锁版**：
  - `git tag final-submission && git push origin feat/deliver-loop --tags`
  - 记录最终 Commit SHA；**10:30 后不再改动任何代码、配置或影响核心结果的内容**。

---

## 阶段四：材料上传与 5 分钟路演（12 月 3 日 10:30 以后）

- [ ] **10:30—11:00**：通过指定钉钉表单上传全部 6 件套材料，核对附件可正常打开。
- [ ] **路演 5 分钟分配（对照 09 节）**：
  - `0:00—1:00` 核心问题与目标（明确区分赛前基线与赛时主需求，不夸大模拟数据）；
  - `1:00—3:00` 2 分钟高能可运行 Demo（三方门禁/变更重签 → Mock 软件 Jira 自动转测交接 → 不可变基线级联改期建议 → 效能指标）；
  - `3:00—4:00` 技术实现与 Qoder 多 Agent 分工交接过程 + 测试验收结果；
  - `4:00—5:00` 评委问答（备好 5 秒 `git diff --stat` 与测试验证命令）。
