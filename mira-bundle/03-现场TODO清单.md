# Mira 参赛全流程 & 实时同步 Todo List（Mac + Windows 双端统一版）

> **最后同步时间**：2026-12-03 10:04（当前最新代码提交：`feat/deliver-loop` @ `ad44bd5`；对外主口径统一以 `docs/deliver/04-qa-delivery-report.md` 为准；`ad44bd5` 终检全绿：后端 129 passed、前端单测 73 passed、i18n 3019 条、Playwright E2E 2 passed、入口 JS 577.6/580 kB、CSS 260.9/262 kB、ruff 0 报错）
> - **挑战方向**：`DELIVER / 全流程交付`
> - **规定开发时段**：**12 月 2 日 14:00 — 12 月 3 日 10:30**（10:30 参评版本定稿 / 停码锁版，10:30—11:00 提交作品材料）
> - **次日官方日程（DAY 02）**：08:45 入场 → 09:00—10:30 继续开发调试测试 → 10:30 定稿 → 10:30—11:00 提交材料 → **11:00—12:50 午餐/候场** → **12:50—15:50 现场 Demo 路演（5 分钟/队）** → 16:00—16:30 评分与技术复核 → 16:30—17:30 颁奖与点评
> - **配套文档**：Qoder 指令库见 `06-Qoder多Agent开发计划.md`；现场手顺见 `07-现场操作说明书.md`；**Mac/Windows 双端验收、路演讲稿与 Qoder PPT Plugin 终版 Prompt 见 `08-人工验收与路演闭环讲解手册.md`**。

---

## 零、双端协作与 Cursor 访问统一规则（Mac + Windows 团队成员 & AI 必遵）

> 无论你（或你的 Cursor 助手）在 **macOS（Lukas）** 还是 **Windows（队友）** 打开本仓库或访问本文件，必须严格遵循以下 5 条统一规则（已同步固化至 `.cursor/rules/competition-collaboration.mdc`）：

1. **Qoder 唯一工程开发红线（严防违规）**：
   - `mira-bundle/MET_Jira/` 内**所有业务代码、测试代码、构建脚本与 `docs/deliver/01~04` 交接文档的修改，必须 100% 在 Qoder 内完成**。
   - **Cursor 仅限用于**：只读代码审查（Review）、运行本地测试/验证命令、梳理路演逻辑、阅读与勾选维护外层协同文档（`mira-bundle/03`、`06`、`07`、`08`）。**严禁使用 Cursor 直接改任何源码文件**；如发现问题，写成修复指令发回 Qoder 执行。
2. **本文件是唯一实时 Todo 真相源**：
   - 每次开始工作前先同步：`git pull --rebase origin feat/deliver-loop`；
   - 每完成一项验证或任务，在本文件对应项打 `[x]` 并标注 `[Mac ✅]` 或 `[Win ✅]`，按文件名精确提交推送：
     `git add mira-bundle/03-现场TODO清单.md && git commit -m "docs(todo): update <事项>" && git push origin feat/deliver-loop`（**严禁 `git add -A` 或 `git add .`**）。
3. **分支保护与 10:30 锁版**：
   - 唯一赛事分支：`feat/deliver-loop`；严禁触碰 `main` 与赛前基线标签 `baseline-pre-comp`（锁定在 `4e63712`）；**12/3 10:30 准时停码打标 `final-submission`**。
4. **Windows ↔ Mac 兼容铁律**：
   - **Windows 必做第 1 步**：执行 `git config core.autocrlf false`（保持工作区 `LF` 换行！否则 Windows 自动转 `CRLF` 会导致前端 `check-mira-theme.mjs` 上游文件 SHA-256 校验失败并污染 diff）；若克隆时已转成 CRLF，执行 `git checkout -- .` 恢复。
   - **解释器与回环代理**：Mac 用 `.venv/bin/python`，Windows PowerShell 用 `.venv\Scripts\python.exe`（跑 Playwright E2E 时在 `web/` 目录设 `$env:METJIRA_PYTHON = (Resolve-Path ..\.venv\Scripts\python.exe).Path`，**必须是绝对路径**：`playwright.config.ts` 会先 `cd ..` 再启动解释器，相对路径 `..\.venv\...` 会找不到）；联调本地 Mock Jira 时设置 `NO_PROXY=127.0.0.1,localhost`。
5. **严防密钥与本地脏文件入库**：
   - 严禁读取或提交 `.env`、`data/`、`*.sqlite*`、任何个人 API Key，以及本地二进制模板 `mira-bundle/挑战赛-16-9-选手路演PPT模版.pptx`。

---

## 阶段一：赛前准备（12 月 2 日 14:00 前 · 已完成）

- [x] **工程、本地基线部署与双模型容灾就绪**：PostgreSQL 16（`127.0.0.1:5433`）+ Gemini（`gemini-4-neon`）/ 本地 Ollama（`qwen2.5:14b`）秒切 + Playwright Chromium。
- [x] **赛前基线 Git Tag 锁定**：`baseline-pre-comp`（`4e63712`）已推送 GitHub。
- [x] **Qoder 环境与 4 核心 Plugins 就绪**：`Superpowers`、`Architecture Visualization`、`Design Review`（/ `Chrome DevTools`）、`PPT` 及内置 `/code-review`。

---

## 阶段二：Qoder 4-Agent 核心研发与回流修复（12 月 2 日 14:00 — 22:05 · 已完成至 `7dcca59`）

### Milestone 1：Agent A 架构拆解与 PRD v1→v2 升维（已完成）
- [x] 拉出 `feat/deliver-loop`，保留 v1 初版 PRD（`2cbe741`），增量升级至 v2「先预演，再点头，后留证」架构并含 `Architecture Visualization` 架构图（`c086a0d`）。

### Milestone 2：Agent B 预演沙盒/证据链引擎 + PG 行锁 + I2-L1 矛盾拦截（已完成 `aea8304`）
- [x] 实现 I1 回滚沙盒与世界指纹（SQLite + PostgreSQL `SELECT ... FOR UPDATE` 结算）、I5 交付证据链（Alembic `0033` + `/ledger/verify` + `record_meta_handoff.py`）、I2-L0/L1 影响域与接口矛盾 409 拦截、I3a 反事实交期沙盘、`mock_software_jira.py`、`seed_competition_sandbox.py`，产出 `docs/deliver/02-backend-handoff.md`（Agent B 阶段自测集：13 个相关模块文件 126 passed + PG 11 passed；最终对外口径统一以阶段 4 的 `04-qa-delivery-report.md` 为准）。

### Milestone 3：Agent C 前端回执卡 + 证据链校验 + 交接与矛盾 UI（已完成 `05defa3`）
- [x] 全部懒加载实现 `ActionReceipt.tsx`、`DeliveryLedgerCard.tsx`、`DeliveryMetricsCard.tsx`、`DeliveryLoopPanel.tsx`、`SchemeSign.tsx` 增量及英文翻译，产出 `docs/deliver/03-frontend-handoff.md`（入口 JS `577.6/580 kB`，全站 CSS `261.4/262 kB`）。

### Milestone 4：Agent D 独立验收 + I4 门禁差分 + E2E + 多轮 4B/4D 回流修复 + Meta 链锚定（已完成至 `7dcca59`）
- [x] 后端交付验收（统一按 `docs/deliver/04-qa-delivery-report.md` 对外主口径）：**交付闭环专项 27 项通过**（10 类冻结边界 15 项 + I4 门禁差分 12 项）、**PG 16 I1 结算 1 项通过**、**全量后端回归 396 passed, 12 skipped**、**Windows 脚本兼容 3 项通过**，`ruff check` 0 报错 `[Mac ✅]`；
  - 锁证后双端补充实测（不混入对外主口径）：入链锁证（`e1340fa`）后 4B/4D 双端兼容回流仅增量补充防回归单测；Windows 端交付相关 10 个测试文件实测 **83 passed + 2 skipped**（2 项为 POSIX 权限位条件跳过，0 failed；14 项全量回归失败均为 Windows 权限/POSIX 模式断言，与交付环无关）；
- [x] Playwright E2E `competition-delivery-loop.spec.ts` 全绿（5.8s，0 console error / 5xx；全量套件 28/30，2 项为基线未改动页面规格漂移）`[Mac ✅]`；
- [x] 多轮 QA→Dev 回流修复完成：
  - [x] `3d6c7f0`：`isSyncOnlyResult` 文案、3 处前端缓存刷新、403 旧数据隐藏、`ongoing` 挂载、`SCHEDULE_*` 英文翻译、无障碍焦点、基线单测更新；
  - [x] `90e3f09` + `d82648a`：演示脚本移除顶层 `fcntl` 强依赖（Windows `msvcrt.locking`）并补 PowerShell 说明；
  - [x] `e22ba36`：修复 `record_meta_handoff.py` `_private()` 漏 `return`（P0）、`playwright.config.ts` 支持 `METJIRA_PYTHON` 与 `win32` 自动选 `python`、补齐 `02` PowerShell 示例、清零测试 lint；
  - [x] `9cf857f`：加固无阻塞项 `no_op` 门禁拒绝审计码兜底、POSIX 专属单测条件跳过与 E2E Python 路径引号保护；
- [x] Meta-DELIVER 四角色交接记录已入链并校验全绿（`897ca3c`，`head_seq = 7`，`head_hash = fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1`），产出 `docs/deliver/04-qa-delivery-report.md`（`e1340fa`）`[Mac ✅]`。

---

## 今晚必做 Todo List（12 月 2 日 19:00 — 23:30 · Mac & Windows 双机分工）

### Todo 1：Windows 前端构建脚本微补丁（Mac 在 Qoder 内 2 分钟执行）
- [x] `[Win ✅]` **已由 Windows 队友在本机 Qoder 执行并经 Cursor 复核**（`2fc6e88`，含 `check-bundle.mjs` 两处 `assetsDir.pathname` 遗漏项与 `.gitattributes`；Windows 实跑 `npm run i18n:check && typecheck && test && build` 全绿）。原指令：投喂 `06` 或 `08` 中的 **【指令 4C-WinBuild】**：将基线遗留的 `web/scripts/*.mjs`（`check-i18n.mjs`、`check-mira-theme.mjs`、`check-bundle.mjs`、`prune-old-assets.mjs`）4 处 `new URL(..., import.meta.url).pathname` 改为 `fileURLToPath(...)`（避免 Windows Node 生成 `\C:\...` 导致 `npm run i18n:check` 和 `npm run build` 报错），并补 `.gitattributes`（`* text=auto eol=lf`）强制双端 LF，commit 后 `git push origin feat/deliver-loop`。

### Todo 2：Windows 同事机实机验证与只读审查（队友在 Windows 执行）
- [ ] **[Win · 队友执行]** 拉取最新 `feat/deliver-loop`（先配 `git config core.autocrlf false`），对照 `08-人工验收与路演闭环讲解手册.md` 第三节在 Windows PowerShell 实测：
  - [x] `[Win ✅]` 后端交付相关 10 个测试文件 `pytest` 补充实测通过（Windows 实测 **83 passed / 2 skipped**，2 项为 POSIX 专属条件跳过，0 failed；14 项全量回归失败均为 Windows 权限/POSIX 模式断言，与交付环无关；对外主口径统一以 `04` 为准）；
  - [x] `[Win ✅]` 前端校验与构建通过（`npm run i18n:check && npm run typecheck && npm test && npm run build`；Vitest 49 passed；入口 JS `577.6/580 kB`、CSS `261.4/262 kB`）；
  - [x] `[Win ✅]` 启动 Mock Jira `:18787` + 本机 Mira 服务，浏览器亲测「I1 红卡拦停 → Mock 待上机验证 → 绿卡推进 → I2-L1 方案矛盾 409 → I5 证据链校验」5 步闭环全部通过（含篡改 `seq=2` 后验链 `valid=false, broken_seq=2`）；沙箱未配 LLM，I2-L0 影响域显示全量属预期；Playwright E2E 1 passed；
  - [ ] 用 Cursor 只读核查 `docs/deliver/01~04` 与关键代码，确认无误后勾选本清单标注 `[Win ✅]` 并 push。

### Todo 2B：Windows 端 Cursor 只读审查结论（2026-12-02 20:50，`feat/deliver-loop` @ `9fa30b0`）与待 Qoder 修复项
> 以下为 Windows 机实测事实（未改任何源码），Todo 1 修复推送后已在 Windows 重跑并全部通过（见下方勾选）；Todo 2 仅「只读核查 `docs/deliver/01~04`」一项仍待队友与 Lukas 确认后再勾。

**实测结果**
- 交付专项后端（9 个测试文件）**67 passed、2 skipped、0 failed**；`ruff` 对今日改动文件 0 报错（27 条 E501 均在赛前基线文件）。
- 全量后端回归 387 passed / 14 failed：14 项均为 Windows 专属（`0o700`/`0o600` 权限断言、`data/avatars|imports|attachments` 目录创建被拒，涉及 `test_avatar`、`test_excel`、`test_project_purge`、`test_edge_topology` 等），`storage.py` 等不在今日 diff，**与交付环无关**，Mac 端不受影响。
- 前端：`typecheck` ✅、Vitest 49 passed ✅；`vite build` ✅，入口 JS 577.6/580 kB、全站 CSS 261.4/262 kB ✅；`i18n:check` 与 `npm run build` 整条命令在 Windows 仍报 `E:\E:\...`（等 Todo 1）；用临时修补脚本验证 i18n 为 107 文件/3005 条通过。
- Playwright E2E `competition-delivery-loop.spec.ts`：1 passed（17.3s），**须用绝对路径设置 `METJIRA_PYTHON`**。
- PG 16 结算测试：Windows 机无 `127.0.0.1:5433`，未跑，以 Mac 结果为准。
- 本机 `core.autocrlf` 曾为 `true`，三个主题文件被检出为 CRLF 导致 `Mira theme drift`；转 LF 后 SHA-256 与期望值一致，确认仅为换行符问题。

**待 Qoder 修复项（发给 Qoder，Cursor 不改源码）**
- [x] `[Win ✅]` 【指令 4D-Review】已由 Windows 队友在本机 Qoder 执行，Cursor 逐条核对 diff 并复测：`2fc6e88`（WinBuild）、`f43f165`（`01/02/04` 定义可信措辞 + 新增 `test_wording_review_only_trusts_terminal_punctuation`，`scheme.py` 未改）、`ff29146`（`02` 绝对路径 + `04` 局限 7–9）。
- [x] `[Win ✅]` 额外发现并修复：系统代理会让 Python 的 `NO_PROXY` 被沙箱脚本清空，种子步骤 `PATCH DELIVER-3` 报 409 `software_pending`；Qoder `7dcca59` 在 `seed_competition_sandbox.py::_configure` 保留回环 `NO_PROXY` 并新增 `test_configure_keeps_loopback_no_proxy`，Windows 无 shell 级 `NO_PROXY` 下复验通过。
- 下方为当时发给 Qoder 的【指令 4D-Review】原文（留档）：

```text
请以【Dev → QA】角色在当前 `feat/deliver-loop` 上处理 Windows 端 Cursor 只读审查的 3 项发现。只做最小改动，不触碰包体预算，改完每项独立 commit，最后 `git push origin feat/deliver-loop`。严禁读取或提交 `.env`、`data/`。

1. 【先执行 4C-WinBuild，并补一处遗漏】`web/scripts/` 下 `check-i18n.mjs`、`check-mira-theme.mjs`、`check-bundle.mjs`、`prune-old-assets.mjs` 全部 `new URL(..., import.meta.url).pathname` 用 `fileURLToPath(...)` 替换；注意 `check-bundle.mjs` 里还有两处 `assetsDir.pathname`（`join(assetsDir.pathname, name)`，读取与 stat 各一处）同样要改成 `fileURLToPath(assetsDir)`，否则 `npm run build` 在 Windows 的 `bundle:check` 仍会报 `C:\C:\...`。同时在仓库根新增 `.gitattributes`（`* text=auto eol=lf`）。在 `web/` 复测 `npm run i18n:check && npm run typecheck && npm test && npm run build`，确认入口 JS 577.6/580 kB、CSS 261.4/262 kB 不变。

2. 【`backend/services/scheme.py` · `compare_notes`】保持现有代码逻辑不变（模型判为 wording 但新旧文本不只是句末标点差异时，按 failed 处理并清空三方签核，这是有意的 fail-closed 设计，不得放宽）。请只做文档与测试对齐，不要改动 `scheme.py`：
   - 在 `docs/deliver/01-prd-architecture.md`（约第 346 行附近）与 `docs/deliver/02-backend-handoff.md`（第 19 行）把“可信措辞”明确定义为：模型判 wording，且新旧文本仅在句末标点（。！？）上有差异；其余任何文本差异，包括错别字和同义改写，一律按实质变更清空三方签核。
   - 在 `docs/deliver/04-qa-delivery-report.md` 的“诚实局限”里补一条：为保证三方会签不变量，系统不信任模型对“仅措辞”的判断，错别字也会触发重签。
   - 先检查 `tests/backend/test_scheme_confirmation.py` 是否已有覆盖该行为的单测；没有再补一条，固定“仅句末标点差异保留签核、同义改写/错别字清票”两种结果；已有则不要重复添加。

3. 【文档与局限补记，仅 `docs/deliver/`】
   - `02-backend-handoff.md` 第 160–163 行：`$env:METJIRA_PYTHON = "..\.venv\Scripts\python.exe"` 路径无效（`playwright.config.ts` 先 `cd ..` 再启动解释器，相对路径会解析到 `mira-bundle\.venv`）。改为绝对路径写法：`$env:METJIRA_PYTHON = (Resolve-Path ..\.venv\Scripts\python.exe).Path`（在 `web/` 目录执行）。
   - `04-qa-delivery-report.md` 局限一节补两条：① I2-L1 为关键词/正则匹配，“由 PNP 改为 NPN”“原 9600 改为 115200 波特率”这类变更说明会被误判为自相矛盾而 409（演示请使用 `DELIVER-2` 预置文本）；② `/api/projects/{key}/ledger*` 需要项目 `admin` 权限，非管理员账号在摘要页验链卡会因 403 被隐藏，演示账号必须是项目管理员。

提交规范：只提交你修改的文件，按文件名 `git add`，严禁 `git add -A` / `git add .`；不要提交 `mira-bundle/03-*.md`、`08-*.md`；提交后先 `git pull --rebase origin feat/deliver-loop` 再 `git push origin feat/deliver-loop`，不得 `--force`，不得动 `main` 与 `baseline-pre-comp`；不要重跑 `record_meta_handoff.py`（会改变 `head_seq=7` / `head_hash`）。

完成后输出每项的 commit SHA 与复测结果，供我人工确认。
```

### Todo 3：过程截图归档 + Qoder `PPT` Plugin 生成路演 PPT（Mac 主演机执行）
- [ ] **[Mac · Lukas 执行]** 确认初始版本报备（`4e63712`）与外部模型 API 官方口径（若限海外 API，在 `/settings/llm` 5 秒切本地 Ollama `qwen2.5:14b`）。
- [ ] **[Mac · Lukas 执行]** 归档 Qoder 工具过程截图（存桌面独立目录如 `~/Desktop/mira-submission/04-qoder-records/`，不入 Git）：
  - [ ] Agent A（`Architecture Visualization` 架构图 & v1→v2 PRD）截图；
  - [ ] Agent B（后端预演 + PG 行锁 + Mock Jira）截图；
  - [ ] Agent C（`Design Review` + 包体预算通过）截图；
  - [ ] Agent D（`/code-review` → 发现问题 → Dev 修复 `3d6c7f0`/`e22ba36`/`9cf857f` → QA 复测全绿）闭环截图。
- [ ] **[Mac · Lukas 在 Qoder 执行]** 复制 `08`（或 `06`）中的 **【终版指令 5：Qoder `PPT` Plugin 自动生成 5 页路演 PPT】** 发给 Qoder，自动生成严格 **≤ 5 页** 的路演 PPT 初稿。

### Todo 4：睡前 15 分钟双人联排（Mac + Windows 碰头）
- [ ] **[双人联排]** 对照 `08-人工验收与路演闭环讲解手册.md` 第四节 5 分钟逐分钟讲稿与 2 分钟点击路线，掐表顺 **1 遍完整路演**（确认谁主讲、谁切窗口/敲篡改 SQL，Demo 严控 ≤ 2:00）。

---

## 阶段三：DAY 02 次日日程与 10:30 锁版清单（12 月 3 日）

| 时间 | 官方安排 | 我方动作 |
|---|---|---|
| **08:45—09:00** | 选手入场 | 到场通电，确认 Docker PG `:5433`、Mira `:8800`、Mock Jira `:18787`、Ollama 在线 |
| **09:00—10:15** | 继续开发、调试及测试 | PPT 终稿定版 + 重置干净沙箱数据 + 录 **2 分钟无剪辑兜底实操视频** + 打包 6 件套 |
| **10:15—10:30** | 定稿锁定 | 核验 `git status` 干净、测试全绿，打 `final-submission` 标签并 push |
| **10:30** | **参评版本定稿（硬红线）** | **准时停码！10:30 后不再改动任何代码、配置或影响核心结果的内容** |
| **10:30—11:00** | 提交作品材料 | 钉钉表单上传 6 件套并逐一打开验证 |
| **11:00—12:50** | （日程空档） | **午餐 + 候场**；保持笔记本充电、演示窗口与兜底视频就绪 |
| **12:50—15:50** | 现场 Demo 路演 | 5 分钟路演（按上场顺序）；严格使用 `final-submission` 锁定版本 |
| **16:00—16:30** | 评分与技术复核 | 待命应答技术组抽查（5 秒可跑 `git diff --stat` 与 `pytest`） |
| **16:30—17:30** | 颁奖与点评 | 听点评、记录反馈 |

### 明早 09:00—10:30 必勾收尾项
- [x] **全局终检与双机互联沙盒部署（`ad44bd5`）** `[Mac ✅]`：已完成 `e489c4f`（AI `simulate_schedule` 路由接线）与 `ad44bd5`（固定「当前阶段待办」区）全门禁回归（后端 129 passed、Vitest 73 passed、i18n 3019 条、Playwright E2E 2 passed、ruff 0 报错）；双机隔离沙盒已重置并运行在 `http://10.0.44.49:18800`（IP 白名单仅放行本机与 `10.0.44.49`/`10.0.44.50`）+ Mock Jira `127.0.0.1:18787`。
- [x] **桌面 6 件套分类提交包与演示 SOP 归档** `[Mac ✅]`：已整理至 `/Users/Lukas/Desktop/Mira-DELIVER-最终提交包/`（含 `00-提交总览与操作SOP.md`、`01`~`07` 分类目录，零密钥/零脏文件扫描通过；待人工补齐 `04-AI工具使用记录/screenshots/` 剩余截图与 `07-兜底演示视频`）。
- [ ] **录制 2 分钟一镜到底兜底视频**（放桌面 `07-兜底演示视频（待录放入）/`，防投屏/网络异常）。
- [x] **10:30 准时停码锁版** `[Mac ✅]`（已于 10:23 停码并打 `final-submission` 标签推送至 `origin`）：
  ```bash
  git -C /Users/Lukas/MET_Mira status -sb
  git -C /Users/Lukas/MET_Mira tag -a final-submission -m "Final submission @ ad44bd5 (Meta-DELIVER head_seq=7, head_hash=fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1)"
  git -C /Users/Lukas/MET_Mira push origin feat/deliver-loop --tags
  ```
- [ ] **10:30—11:00 钉钉上传提交 6 件套**（按桌面 `/Users/Lukas/Desktop/Mira-DELIVER-最终提交包/01~06` 逐项上传并打开抽检）：
  - [x] ① 可运行 Demo（`01-可运行Demo说明与启动指南/` 已就绪）`[Mac ✅]`；
  - [x] ② 源码或工程材料（`02-源码与工程材料/` 已就绪，`baseline-pre-comp` `4e63712` → `final-submission`）`[Mac ✅]`；
  - [x] ③ 路演说明 PPT（`03-路演PPT/Mira-DELIVER-路演故事版-主需求增强版.pptx` 已就绪）`[Mac ✅]`；
  - [x] ④ AI 工具使用记录（`04-AI工具使用记录/` 文字 + 5 张 Qoder 过程截图已就绪）`[Mac ✅]`；
  - [x] ⑤ 测试结果报告（`05-测试结果报告/` 含 `04-qa-delivery-report.md` 与终验汇总）`[Mac ✅]`；
  - [x] ⑥ DELIVER 专项证据（`06-DELIVER专项交付证据/` 含 `01~04` 交接文档 + Meta-DELIVER `head_seq=7` + 分阶段 Git 记录）`[Mac ✅]`。
