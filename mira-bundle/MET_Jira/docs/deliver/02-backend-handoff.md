# Agent B 后端交接 · DELIVER

分支 `feat/deliver-loop`；赛前基线 `4e6371223dd04c023dd5aa32f9d2cd6ee175bd14`；承接 [PRD v2](01-prd-architecture.md) `c086a0d555b2a1301ef0ee407e0cbe4688bd8ce5`。以下是后端实际行为和合成环境验证结果，不代表完整 v2 验收；未执行前端或独立交付 QA。本轮收口补丁打通 PostgreSQL I1 预演结算，并新增方案提交前的接口矛盾拦截（I2-L1）。

## 1. 接口和实现边界

| 接口 | 前端约定和权限 |
|---|---|
| `GET /api/agent/actions?state=pending` | 返回 `{actions}`，本人且重新具备项目和单据可见权限。受支持写卡附 `receipt`；导航卡 `receipt:null`。红卡 `blocked/false`，字段变更和预计通知为空；不支持的写入不给卡。 |
| `POST /api/agent/actions/{id}/{confirm,reject,repreview}` | 无请求体或 `{}`；不接前端回传指纹。确认成功重复提交返回同一真实结果，不重复写；漂移 `409 world_state_drifted`，使用 `repreview` 取得新卡。红卡如果仍是同一门禁，程序性确认返回 `409 gate_blocked` 并落一次裁决，不执行写工具。 |
| `GET /api/issues/{key}/delivery-loop` | 只读四阶段投影：分诊、方案、软件/测试交接、排期风险。返回 `issue_version`、`current_stage`、`stages` 和过滤后的 `recent_handoffs`。阶段是派生状态，不是 Jira 工作流状态。 |
| `POST /api/issues/{key}/delivery-loop/advance` | 三个 action：`remind_missing_signers`、`sync_software_and_handoff`、`advance_status`。先 `{action,dry_run:true}`，再用同一 action 提交 `{action,dry_run:false,expected_version,receipt_token}`；`expected_version` 取预检 `issue_version`，令牌 5 分钟有效。禁止把预检改成不同动作、不同范围或自动重试结算。 |
| `POST /api/projects/{key}/simulate-schedule` | 单据选择 `issue_key` 或 `software_jira_key`，变化选择非零 `shift_days` 或 `new_due_date`，各二选一。仅授权的可见开放图、同一评估时钟；`ongoing` 返回 `not_applicable`、日期和差值为空，不走排期引擎。Agent 同名工具是只读，不产生待确认卡。 |
| `GET /api/projects/{key}/delivery-metrics` | 项目可见性和单据可见性过滤后返回当下/保留历史门禁、Agent 采纳、风险处置和实际交接耗时的分子分母；无样本时比率/均值为 `null`，不能画成 0%。 |
| `GET /api/projects/{key}/ledger?limit=50`、`GET /api/projects/{key}/ledger/verify` | 查整条链和验链均需项目查看及管理权限。列表由新到旧，`limit` 1–100；翻页沿用 `next_cursor`，它绑定操作者、项目实例及原快照头。`verify` 展示 `valid`、`head_seq`、`head_hash` 和首个断裂位置，不能拿列表页代替验链。 |

- 原生交接只走原规则的「方案讨论 → 研发中」或「开发完成 → 测试中」，不直接「研发中 → 测试中」，不冒充后台调度器。区分 `preview`、`applied`、`partial`、`blocked`、`noop`。只有 `status_changed:true` 才刷新为已推进；`partial` 仅保存有效变化的快照/就绪证据。`preview_intent:sync_only` 的确认不能升级成整步推进。`planned_notifications` 仅是预计，`outbox_enqueued` 不是送达。留空的可选请求字段应省略，而不是显式传 `null`。
- I1 已支持 SQLite 与 PostgreSQL 的 `add_comment`、`assign_issue` 和受限 `transition_issue`。独立物理事务和 SAVEPOINT 涵盖准备及执行；回滚业务行、日志、通知、outbox，并禁止预演账本写入及业务发布。退出隔离后才单独存卡。SQLite 结算在 `BEGIN IMMEDIATE` 内重授权、重算指纹并比对真实业务效果。PostgreSQL 结算使用 `READ COMMITTED` 根事务，按「项目行 → 目标 Issue 行 → AgentAction 行」顺序 `SELECT ... FOR UPDATE` 串行化；等待锁后重读并重授权，再重算世界指纹、比对效果摘要，业务实写与 `delivery_ledger` 同事务提交。PostgreSQL 的 `40001`、`40P01`、`55P03` 不自动重放，统一映射为 `409 world_state_drifted`。项目存在可比较的基线且具备可见性时，受支持变体可展示排期预测。
- I2-L0 使用 `affected_domains`（`electrical/process/software`）及短 `interface_changes` 作为注释。实质变化或无法可靠比对时清空全部旧票和签人；仅可信措辞变化（模型判 `wording` 且新旧文本去除首尾空白后仅在句末标点（。！？）上有差异）保留，其余任何文本差异（含错别字、同义改写）一律清空全部旧票和签人；纯硬件不需要软件签票。没有按影响域免签的 I2-L2。不得将标注、预测或 UI 状态当作门禁依据。
- I2-L1 在提交会签（`scheme_action=submit`，即锁定方案说明）前检查同一文本内的显式互斥接口：`NPN/PNP`、`源型/漏型`、`Modbus TCP/Modbus RTU`、`Profinet/Profibus`，以及多个不同波特率（支持「波特率 9600」和「9600 bps」两种写法）。命中直接返回 `409 scheme_conflict`，`conflicts[]` 每项含 `field`、`summary`、`values`，不写入单据、不锁方案、不发通知；用 `/`、`或`、`、`、`兼容` 明确并列的选择不算冲突。该规则是保守文本检测，不能替代工程评审，也不会改变既有 fail-closed 和电气/工艺/软件三方确认规则。
- I3a 用生产级联建议引擎对同一可见图作前后计算，不保存计划、风险事件或账本；重用 SAVEPOINT，恢复内存日期。新路径限制可见图 800 节点 / 4,000 边，不代表旧排期路径有同样限制。`target_before/after` 是预测日，`project_target_date` 才是项目承诺目标，`delta_days` 是工作日差。没有 I3b 概率图。
- I5 按 `(project_id,project_created_at)` 分链，以 `mira-cjson-v1` 生成规范字节，哈希为 `SHA256(hex_decode(prev_hash) || "mira.ledger/v1\0" || CJSON(row))`。事件只追加，项目重建不继承旧项目实例。未经结算的预演、漂移、失败回滚不算裁决。此链可检测链内不一致，不能单独证明末尾没被整段删掉或特权方未重算全链。

## 2. 合成实测节选

实际运行本机 Uvicorn Mock Jira，Mira 通过 FastAPI `TestClient` 调用真实 API 和隔离 SQLite。两次 `--reset` 各创建 5 条单据和新数据库，先前数据库仍保留；两次 `/ledger/verify` 都是 3 条有效证据。默认播种执行过真实 PM 级联应用、一次 Agent 确认和一次 Agent 拒绝。没有调用外部 LLM 或真实 Jira。

同一套 API 和 `add_comment` 写卡在隔离 PostgreSQL 16（独立合成 schema，非业务库）上自动实测：提议后评论为空；确认后出现 1 条评论、1 条 `agent_confirmed`，`ledger/verify` 为 `valid:true,total:1`。两个并发确认返回同一结果且只写 1 条评论/1 条入账；预演后修改 Issue 标题再确认返回 `409 world_state_drifted`，评论和账本均为空。

`GET /api/projects/DELIVER/delivery-metrics`，第二次播种节选：

```json
{
  "project_key": "DELIVER",
  "visible_issue_count": 5,
  "gate_blocks": {"current": {"numerator": 2, "denominator": 3}, "blocked_issue_keys": ["DELIVER-1", "DELIVER-3"]},
  "ai_adoption": {"numerator": 1, "denominator": 2, "rate": 0.5},
  "risk_resolution": {"numerator": 1, "denominator": 3, "rate": 0.3333}
}
```

另一次独立实测中，向 Agent 写工具提议入口直接注入 `DELIVER-1` 推进意图（不用 LLM）；`GET /api/agent/actions?state=pending` 返回回执，程序性确认得到 `409 gate_blocked`：

```json
{
  "fingerprint_version": "mira-world-v1",
  "world_fingerprint": "c683668d85d4baec9724643fb4b0789a5df3baeab1c1bfa0776494d1717c176d",
  "status": "blocked",
  "can_confirm": false,
  "field_diffs": [],
  "gate_verdict": {"allowed": false, "code": "TRANSITION_FIELDS_REQUIRED", "reason": "流转前需补齐必填项", "missing_items": ["software_scheme_ok"]},
  "planned_notifications": []
}
```

`GET /api/issues/DELIVER-3/delivery-loop` 节选：

```json
{
  "current_stage": "stage_3_software_handoff",
  "stages": [
    {"id": "stage_1_intake", "status": "done"},
    {"id": "stage_2_scheme", "status": "done"},
    {"id": "stage_3_software_handoff", "status": "blocked"},
    {"id": "stage_4_schedule_risk", "status": "ready"}
  ]
}
```

`POST /api/projects/DELIVER/simulate-schedule`，输入 `{"issue_key":"DELIVER-3","shift_days":3}`，返回节选：

```json
{
  "status": "simulated",
  "baseline_mode": "locked",
  "target_before": "2026-12-18",
  "target_after": "2026-12-21",
  "delta_days": 3,
  "impacted_issues": [
    {"issue_key": "DELIVER-4", "forecast_before": "2026-12-15", "forecast_after": "2026-12-18", "delta_days": 3},
    {"issue_key": "DELIVER-5", "forecast_before": "2026-12-18", "forecast_after": "2026-12-21", "delta_days": 3}
  ]
}
```

清空 `DELIVER-3.verify_criteria` → 预检 → 把真实本机 Mock `SWJIRA-2048` 改为「待上机验证」→ 用旧令牌确认得到 `409 world_state_drifted` → 重预检并确认。`POST /api/issues/DELIVER-3/delivery-loop/advance` 部分成功节选：

```json
{
  "outcome": "partial",
  "resulting_status_id": 5,
  "effects": {"snapshot_saved": true, "software_ready_changed": true, "status_changed": false, "comment_id": null, "notified_user_ids": [2], "outbox_enqueued": false},
  "reasons": [{"code": "TEST_FIELDS_REQUIRED", "message": "请补齐测试资料", "fields": ["verify_criteria"]}]
}
```

填回测试标准、重新预检再确认，返回 `{"outcome":"applied","resulting_status_id":6}`，`effects.status_changed:true`。5、6 是此次合成库分配的 ID，界面不可硬编码。随后 `GET /api/projects/DELIVER/ledger/verify`：

```json
{
  "valid": true,
  "total": 7,
  "head_seq": 7,
  "head_hash": "af9a39379e9805b528363ddb1a2c2105c64842773d1cda7bffef6b83de166320",
  "broken_seq": null,
  "broken_reason": null
}
```

I2-L1 把 `scheme_note` 设为「主站输出按 24V NPN 设计，现场备用通道却要求 PNP 逻辑；串口波特率 9600，另一路仪表波特率 115200。」后提交会签，返回：

```json
{
  "detail": "方案说明存在互相矛盾的接口描述，请先修正后再发起会签",
  "code": "scheme_conflict",
  "conflicts": [
    {"field": "接口电平", "summary": "同时出现 NPN 与 PNP", "values": ["NPN", "PNP"]},
    {"field": "通信参数", "summary": "同时出现 9600 与 115200 波特率", "values": [9600, 115200]}
  ]
}
```

同一请求后单据仍为 `scheme_locked:false`、`scheme_confirmed_note:""`；一致文本「24V NPN，RS485 Modbus RTU，波特率 9600」仍可正常锁定并发起会签。

## 3. 本机启动与迁移

仅在不含 `.env`、`data/`、真实企业配置的源码副本操作。用现有虚拟环境解释器 `MIRA_PY`（绝对路径）；选定本机测试端口。两个终端都从这个源码副本根目录运行，第二个终端使用和第一个相同的临时 Mock token。下面为掩码，使用前自行替换为合成值，禁止用真实凭据。

```sh
# 终端 1：仅绑定 127.0.0.1，中文控制台和 Mock Relay 共用端口。
MIRA_MOCK_JIRA_TOKEN='<synthetic-token>' \
  "$MIRA_PY" scripts/demo/mock_software_jira.py --port 18787
```

浏览器打开 `http://127.0.0.1:18787/`，填同一合成 token。已在应用内浏览器验证控制台：设置「待上机验证」、交期 +3 天、重置；写入受当前 generation/version 保护。服务仅供本机演示。

```sh
# 终端 2：保留 SANDBOX 变量，以同一目录重复命令验证 reset。
SANDBOX=$(mktemp -d "${TMPDIR:-/tmp}/mira-competition.XXXXXXXX")
export MIRA_MOCK_JIRA_TOKEN='<synthetic-token>'
export MIRA_SANDBOX_PASSWORD='<synthetic-local-password-8+>'
"$MIRA_PY" scripts/demo/seed_competition_sandbox.py --reset \
  --sandbox-dir "$SANDBOX" --mock-url http://127.0.0.1:18787
```

脚本要求操作者拥有的系统临时目录（0700）和精确回环 origin。合成管理员登录名为 `admin`，密码由操作者指定、脚本不打印；数据库位置以 `mira-competition.json` 的 `database`、`data_dir` 为准。每次 reset 创建新 SQLite 文件并原子切换清单，不删除旧库；本机 Mock reset 与写清单不是跨进程原子事务，失败可用同一目录重跑。5 个 Case 对应缺软件签、已签后改方案、软件交接、分诊/依赖、返工演示起点；Case 5 还未预置真实 reopen 历史。

Windows PowerShell 使用 `.venv\Scripts\python.exe`（Mock 与沙箱共用同一合成 token；沙箱位于 `%TEMP%` 下）：

```powershell
$MIRA_PY = ".venv\Scripts\python.exe"
$env:MIRA_MOCK_JIRA_TOKEN = "<synthetic-token>"
Start-Process $MIRA_PY -ArgumentList "scripts/demo/mock_software_jira.py --port 18787"
$env:MIRA_SANDBOX_PASSWORD = "<synthetic-local-password-8+>"
$SANDBOX = Join-Path $env:TEMP "mira-competition"
New-Item -ItemType Directory -Force $SANDBOX | Out-Null
& $MIRA_PY scripts/demo/seed_competition_sandbox.py --reset --sandbox-dir $SANDBOX --mock-url http://127.0.0.1:18787
```

`web/` 下的 E2E 由 `playwright.config.ts` 按平台选择解释器（Windows `python`，其他 `python3`），可用 `METJIRA_PYTHON` 覆盖（在 `web/` 目录执行，必须解析为绝对路径）：

```powershell
$env:METJIRA_PYTHON = (Resolve-Path ..\.venv\Scripts\python.exe).Path
$env:METJIRA_E2E_PORT = "18820"
npx playwright test e2e/competition-delivery-loop.spec.ts
```

迁移使用相同源码隔离方式，`METJIRA_DATABASE_URL` 明确指向合成库：

| 验证环境 | `python -m alembic upgrade head` 结果 |
|---|---|
| PostgreSQL 16，独立合成库，从空库运行既有全部版本 | 到达 `0033`，`to_regclass('delivery_ledger')` 返回该表。该行只验证迁移；PostgreSQL I1 预演/结算另由隔离 schema 的并发、漂移和全桥测试验证。 |
| SQLite，独立库 `stamp 0032` 后升级 | 到达 `0033`，`sqlite_master` 中存在 `delivery_ledger`；证明 0033 增量兼容。 |
| SQLite，空库从 `0001` 开始 | 旧 `0001_initial_schema.py` 的 PostgreSQL DDL 阻塞全量迁移。未改写旧历史；演示用隔离应用的建表路径，不能把它当成从空库完整 Alembic 升级通过。 |

## 4. 后续交接与未完成项

- **Agent C**：接以上实际响应。不把红卡渲染成可确认，不做乐观流转；将 `partial` 和真正推进明显区分，冲突时刷新后由用户再预检。证据链 403 时不展示记录或伪造验链结果；保留 `null` 和不可比较语义。保留既有页面和人类 PM/工作流入口。
- **Agent D**：优先复查预演前后业务行、通知/outbox、账本不变，卡/预演元数据单独计数；覆盖红卡门禁、撤权、漂移、并发确认、实际转测、可见图、`ongoing` 短路、账本篡改首断点、SQLite 增量、PG 迁移和 PG 行锁结算。测试过的后台软件刷新并发不覆盖更新快照，但不意味着所有旧 PATCH/GET、后台写者已加入同一 PostgreSQL 串行化约定。本轮未运行独立 Agent D 验收、全库测试或前端构建。
- **I1 仍未覆盖完整允许清单**：`create_issue`、通用 `update_issue`、依赖实时 Relay 的 Agent 绿卡，以及未纳入 I1 适配器的 PostgreSQL 写卡变体保持 fail-closed。`apply_workflow`、`apply_cascade` 按规格禁止进入预演，不提供兼容写回退。PostgreSQL 的 `add_comment`、`assign_issue`、受限 `transition_issue` 已按项目/Issue/Action 行锁串行化并与账本同事务；这只是对遵循同一项目围栏的写者成立，不能证明所有旧 PATCH/GET、级联、调度器或策略写者与结算全序。原生「同步并交接」的实时 Relay 已实测，但不应拿它替代 I1；外部采样只能证明最后一次成功取样，不提供分布式锁。原生回执在交付项目的排期影响目前为 `unavailable`；演示真实排期变动请用独立 I3a。
- **Meta-DELIVER**：`scripts/demo/record_meta_handoff.py --sandbox-dir "$SANDBOX" --repo "$REPO" --contest-ref refs/heads/feat/deliver-loop "$A" "$B" "$C" "$D"`，只在 A–D 真实交付文档均已提交且按序可达后运行；`A/B/C/D` 取完整 commit SHA，C/D 和本文件各有一块 `meta-test-facts`。脚本只从 Git 提取已提交 blob 的原始字节做 SHA-256，不读工作区草稿；校验来源、一次性导入、同一批重放不加行。隔离 Git/SQLite 测试已覆盖，真实 A–D 全链未导入。声明块是交接人实测自证，不是 CI 签名。
- 核心回归包含旧 Agent 与软件就绪用例。4 条旧断言按已确认的 v2 改为验证禁用工作流 Agent 写入、重复确认幂等、旧建单变体不给卡、软件门禁红卡且旧缓存不放行。赛前已有的创建测试误把不可信的 `status_id` 被忽略当成应报 400；改断言为确认默认「待评估」并从 DB 再读，未放宽禁止直建测试中的业务规则。

## 5. 验证事实

13 个核心测试文件在无 `.env` / `data/` 的源码副本运行：**126 passed**。包含 `test_agent`、`test_scheme_confirmation`、`test_software_readiness`、`test_schedule_cascade`，以及交接、验链、预演、排期模拟、Mock、播种、Meta、基线与开发完成；保留一条上游 `StarletteDeprecationWarning`（TestClient / httpx）。PostgreSQL 16 隔离 schema 测试文件 **11 passed**，含迁移、并发、I1 预演/结算/漂移和账本；其中两条基线断言按现有「样例项目 opt-in」与 `schedule_risk_events.lock_version` 修正。变更 Python 文件的 Ruff 与 `git diff --check` 均通过。

```json meta-test-facts
[
  {"check":"alembic-postgresql","status":"passed","summary":"隔离 PostgreSQL 16 全量升级到 0033 并找到 delivery_ledger。"},
  {"check":"alembic-sqlite-empty","status":"failed","summary":"空 SQLite 全历史升级被旧 0001 的 PostgreSQL DDL 阻断。"},
  {"check":"alembic-sqlite-increment","status":"passed","summary":"隔离 SQLite 从 0032 stamp 升级到 0033 并找到 delivery_ledger。"},
  {"check":"core-pytest","status":"passed","summary":"13 个隔离核心测试文件共 126 项通过，1 条上游警告。"},
  {"check":"full-meta-import","status":"not_run","summary":"C、D 未执行；缺真实已提交的 C、D 交付文档。"},
  {"check":"mock-seed-handoff","status":"passed","summary":"真实回环 Mock 重置两次，另实测漂移、部分同步、转测和 7 条验链。"},
  {"check":"postgresql-i1","status":"passed","summary":"隔离 PG16 schema 验证预演无副作用、确认入账、并发只写一次及漂移拒绝。"},
  {"check":"postgresql-suite","status":"passed","summary":"PG 测试文件 11 项通过，含迁移、并发、I1 和账本；修正两条基线断言。"},
  {"check":"ruff","status":"passed","summary":"新增和修改的后端、测试及演示 Python 文件零报错。"},
  {"check":"scheme-conflict-guard","status":"passed","summary":"三类接口矛盾提交均返回 409，一致方案仍可锁定并发起会签。"}
]
```
