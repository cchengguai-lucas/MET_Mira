# 阶段 4：QA 独立验收与回流修复报告

> 角色：Agent D（QA 测试与验收工程师）
> 分支：`feat/deliver-loop`　基线：`baseline-pre-comp`（4e63712）
> 上游：`docs/deliver/01-prd-architecture.md`（v2）、`02-backend-handoff.md`、`03-frontend-handoff.md`
> 修复提交：`3d6c7f0`（独立 Dev fix commit，未推送）

## 1. 验收范围与结论

| 验收项 | 环境 | 结果 |
| --- | --- | --- |
| 后端交付闭环专项测试（10 类冻结边界） | 源代码副本 + 合成 SQLite | 15 项通过 |
| I4 门禁差分矩阵（逐行破坏规则） | 同上 | 12 项通过（合计 27 项） |
| PostgreSQL I1 结算恰好一次 | 本地 PG 16 容器 | 1 项通过 |
| 全量后端回归 | 源代码副本（无 `.env`） | 396 passed, 12 skipped |
| Playwright 端到端（红卡 → 受权同步 → 绿卡交接） | 空闲端口 18820 / Mock 18821 | 1 项通过（5.8 s） |
| 全量 Playwright 套件 | 同上 | 28/30 通过（2 项为基线遗留规格漂移，见 7.6） |
| 前端 i18n / 类型 / 单测 / 构建预算 | 仓库工作树 | 全部通过 |
| 证据链校验 `/ledger/verify` | 合成沙箱 | 见第 5 节 |

E2E 全程监听 `console`、`pageerror` 与所有 `>=500` 响应，测试结束时断言为空；预演回执容器使用 `role="region"`、`aria-live="polite"`，并在出现时主动获得焦点。

```json meta-test-facts
[
  {"check": "backend-delivery-acceptance", "status": "passed", "summary": "10 类冻结边界共 15 项专项测试通过。"},
  {"check": "backend-gate-differential", "status": "passed", "summary": "I4 门禁差分矩阵 12 行逐条破坏并对齐真实 update_issue/advance 错误码。"},
  {"check": "backend-postgres-settlement", "status": "passed", "summary": "PostgreSQL I1 预演零写入与确认结算恰好一次实测通过。"},
  {"check": "backend-regression", "status": "passed", "summary": "源代码副本全量回归 396 passed, 12 skipped。"},
  {"check": "e2e-delivery-loop", "status": "passed", "summary": "Playwright 红卡不可确认、受权 sync_only、补标准后转测、证据链与时间线抽屉全部通过。"},
  {"check": "web-i18n", "status": "passed", "summary": "107 个文件、3005 条翻译校验通过，无未翻译 JSX 文案。"},
  {"check": "web-typecheck", "status": "passed", "summary": "tsc --noEmit 无错误。"},
  {"check": "web-unit", "status": "passed", "summary": "13 个测试文件 49 项单测通过（新增 sync_only 判定 3 项）。"},
  {"check": "web-bundle-budget", "status": "passed", "summary": "入口 JS 577.6/580 kB、全部 CSS 261.4/262 kB，均在预算内。"},
  {"check": "console-and-5xx", "status": "passed", "summary": "E2E 全程无 Console Error、无 5xx 响应。"},
  {"check": "ledger-verify", "status": "passed", "summary": "Meta-DELIVER 导入后哈希链校验通过，链头见第 5 节。"}
]
```

## 2. 后端专项测试

### 2.1 十类冻结边界（`tests/backend/test_delivery_loop.py`）

1. 预演为零写入：不受回执之外的任何表、账本、通知、AgentAction 影响，且不调用软件 Relay。
2. 红卡不可确认：门禁拒绝的回执确认返回 409，`gate_denied` 只审计一次，重放不产生新副作用。
3. 世界指纹漂移：任意世界变化使旧回执失效（409 `world_state_drifted`/`STALE_WRITE`），重新预演可恢复。
4. `advance` 与工作流隔离：交接推进不改动无关字段与流程边。
5. 单行 SQL 篡改：直接改一条账本记录后 `/ledger/verify` 在断点处报错。
6. Meta-DELIVER 交接链：A→B→C→D 四段证据依次入链，文档摘要与上游摘要闭合。
7. I2-L0 失败关闭：未配置 Relay 时返回 503 `RELAY_NOT_CONFIGURED`，不落任何快照。
8. I2-L1 方案冲突：矛盾方案在会签前返回 409 `scheme_conflict`。
9. I3a 反事实模拟零写入：`simulate-schedule` 不写问题、账本与通知。
10. 403 与 ongoing/模拟 Jira：视图/写入/账本范围 403 不泄漏旧数据；ongoing 模式不启用交付风控；Mock Relay 交接可用。

### 2.2 门禁差分矩阵（`tests/backend/test_delivery_gate_matrix.py`）

声明 12 行“规则 → 期望错误码”，每行只破坏一条规则，与真实 `update_issue` / `advance` 返回码逐行比对，防止文档与实现漂移。

### 2.3 PostgreSQL I1 结算

在 PG 16 容器上使用 `postgresql+psycopg://` 驱动，验证预演零写入、确认行锁下结算恰好一次（并发重复确认不产生第二条链记录）。

### 2.4 Windows 本机脚本兼容（4B）

`seed_competition_sandbox.py` / `record_meta_handoff.py` 按 `os.name` 选用 `fcntl.flock` 或 `msvcrt.locking`（锁首字节、非阻塞），`O_NOFOLLOW` 经 `getattr` 降级，`st_uid` / `0o077` 校验仅在 POSIX 执行；Windows 仍校验 tempdir 归属、存在、非 symlink、常规文件/目录。`tests/backend/test_demo_scripts_windows.py` 以替身模拟非 POSIX 分支（3 项），无 `.env` scratch 冒烟 seed 通过，UTF-8 manifest 0600、run 目录 0700。

## 3. 端到端流程（`web/e2e/competition-delivery-loop.spec.ts`）

固定端口 `PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820`，`webServer` 同时拉起后端与 loopback Mock Relay，并将 `NO_PROXY` 收紧为 `127.0.0.1,localhost`（httpx 会把 `[::1]` 条目当作 URL 模式而报 `Invalid port`）。Windows PowerShell 等价启动：`$env:PATH = "$PWD\..\.venv\Scripts;$env:PATH"; $env:METJIRA_E2E_PORT="18820"; npx playwright test e2e/competition-delivery-loop.spec.ts`；无 `.env` 沙箱重建示例：`$env:MIRA_MOCK_JIRA_TOKEN="<synthetic>"; $env:MIRA_SANDBOX_PASSWORD="synthetic-pass"; .venv\Scripts\python.exe scripts/demo/seed_competition_sandbox.py --reset --sandbox-dir $env:TEMP\mira-sandbox --mock-url http://127.0.0.1:18821`（脚本不再依赖 bash 或 POSIX 独占 API）。

流程与断言：

1. 合成项目 + 需求（缺验证标准），方案会签后进入研发中。
2. Mock 置“待上机验证”，刷新快照并流转到开发完成。
3. 首次预演：门禁拒绝（`SOFTWARE_NOT_READY` / `TEST_FIELDS_REQUIRED` / `verify_criteria`），确认按钮禁用 —— 红卡。
4. 更新 Mock 交期产生新快照：预演“可安全确认”，仅提示“请补齐测试资料”；确认后提示“仅同步软件快照，未转测”，状态仍为开发完成。
5. 快照已同步且仍缺标准：再次预演回到红卡且不可确认（不存在可执行副作用）。
6. 补齐验证标准后预演转绿，本人确认进入测试中，阶段 3 显示已完成并记录“状态已流转”。
7. Summary 页：交付效能指标、证据链校验（盾牌 + “证据链校验通过”）、产品交付记录；时间线链接进入 `?cascade=1` 抽屉。

> 说明：PRD §490 把“已授权同步拿到有效快照但仍缺测试资料”定义为**可执行的仅同步**，因此红卡出现在“快照已同步、仍缺标准”的状态，而不是同步之前；这与“完整转测始终 blocked、reasons 说明剩余阻塞”一致。

## 4. 回流修复（修复前 → 修复后）

| 问题 | 修复前 | 修复后 |
| --- | --- | --- |
| 仅同步文案不可达 | 确认返回 `preview_intent=null`，`sync_only` 永远走 “交接部分执行” | 新增 `isSyncOnlyResult`，按 `outcome=partial + snapshot_saved + !status_changed` 判定，显示“仅同步软件快照，未转测” |
| 缓存失效联动 | AI 确认后交付闭环/指标/账本不刷新；方案解锁后闭环不刷新 | `AiPanel` 确认、`SchemeCard` 成功回调补齐 `delivery-loop` / `delivery-metrics` / `ledger` 失效 |
| 403 旧数据 | 指标/账本/闭环在 403 时仍渲染旧数据 | 三个组件隐藏旧数据并给出 403 callout |
| ongoing 指标不可达 | Summary 仅在 delivery 模式挂载指标/账本 | 两种工作模式同位置挂载，ongoing 显示不参与评估说明 |
| SCHEDULE_* 英文缺失 | 服务端错误码无翻译 | `deliveryServer` 补齐 6 条 |
| 预演可访问性 | 回执出现无焦点、无 live region | `tabIndex=-1` 主动聚焦，`role=region` + `aria-live=polite` |
| 赛前基线遗留 | `test_help_kb` 模板文案过期；迁移头仍断言 0032；文档 `no_op` | 更新为当前模板/head 0033/`noop` |

预算影响：入口 JS 577.6 kB（余量 2.4 kB）、全部 CSS 261.4 kB（余量 0.6 kB），未新增第三方依赖。

## 5. Meta-DELIVER 交接证据

- 四个角色文档均以提交对象入链：A `01-prd-architecture.md`（c086a0d）、B `02-backend-handoff.md`（aea8304）、C `03-frontend-handoff.md`（05defa3）、D 本报告（e1340fa）。
- 每条记录包含：阶段、角色、提交 SHA、上游 SHA、文档 SHA-256、上游文档 SHA-256、声明测试事实。
- 导入使用源代码副本 + 合成沙箱（0700 私有目录、无 `.env`、合成口令），不触碰真实企业数据或密钥。
- 导入结果：`imported = 4`，链上总记录 7 条（3 条沙箱种子 + 4 条交接），`/api/projects/DELIVER/ledger/verify` 返回 `valid: true`。
- **入链时的本报告 SHA-256**：`9e5971a557140095b300e77fbc044453f9fbce5d07e22df93332806e8f85f2af`（提交 e1340fa）。
- **链头（导入后）**：`head_seq = 7`，`head_hash = fdda769300eee9383b22d2dc22e821447dfd59f77aaa81d389e96586123a31a1`。
- 本节链头值在入链后追加；追加不改变已入链记录的摘要与链头，最终提交信息同步记录同一组值。后续补充的基线遗留说明同属修订内容，不影响链上摘要。

## 6. 赛前 vs 现场边界

**赛前（本分支已固化）**

- 代码、测试、E2E、文档全部提交；未部署、未推送、未合并。
- 验收在源代码副本与合成数据上完成；仓库 `.env`、`data/llm_settings.json`、真实数据与 API Key 全程未读取、未打印、未提交。
- PostgreSQL、Mock Relay 均为本地/回环，端口固定可复现。

**现场（未在本次执行）**

- 真实演示库初始化、演示账号与投影环境。
- 现场网络下的 Relay/邮件通知真实投递；本次验收只验证到 outbox/通知行为，不发送真实邮件。

## 7. 已知局限（诚实声明）

1. **参考先例**：交付闭环的“预演—回执—确认”范式参考了业界 dry-run/两阶段提交实践；本项目在其上叠加世界指纹与证据链，但仍属于工程实现而非全新理论。
2. **哈希链是防篡改，不是不可变**：`/ledger/verify` 能定位被改动的位置，但拥有数据库写权限的人可以整链重写；它不是区块链，也不提供外部时间戳或公证。
3. **演示数据为脱敏合成**：E2E 与沙箱中的项目、人员、Jira 单号、交期均为本地合成；Mock Relay 为内存实现，不代表真实 Jira 的字段完整性与延迟。
4. **测试面**：浏览器验收通过 Playwright 的 console/pageerror/response 监听与焦点断言完成，未额外使用独立 Chrome DevTools 会话逐帧检查布局。
5. **并发**：PostgreSQL 结算测试覆盖了行锁下的重复确认，但未做多机分布式压测；SQLite 场景依赖单写者。
6. **基线遗留的 E2E 规格漂移（非本分支引入）**：全量 Playwright 套件 28/30 通过；`portfolio.spec.ts` 断言的 `.control-summary-grid` 等选择器在当前首页实现中已不存在（基线 `baseline-pre-comp` 同样不存在），`tri-color.spec.ts` 对看板“创建”按钮的 `getByRole` 在含多列新增按钮时触发 strict mode 冲突。二者均涉及本分支未改动的页面（`Board.tsx` 在 `baseline-pre-comp..HEAD` 无差异），修复需重写过时断言，留作后续测试维护项，不影响交付闭环功能。
7. **措辞判定失败关闭**：为保证三方会签不变量，系统不信任模型对“仅措辞”的判断；除句末标点外，任何文本差异（含错别字、同义改写）都会触发重签。
8. **I2-L1 保守文本检测**：该规则为关键词/正则匹配，“由 PNP 改为 NPN”“原 9600 改为 115200 波特率”这类变更说明会被误判为自相矛盾而返回 409；演示请使用 `DELIVER-2` 预置文本。
9. **证据链接口权限**：`/api/projects/{key}/ledger*` 需要项目 `admin` 权限，非管理员账号在摘要页的验链卡会因 403 被隐藏；演示账号必须是项目管理员。
