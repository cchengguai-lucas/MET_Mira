# Mira 主动交接闭环：PRD、架构与 API 契约

## 0. 阶段 1 交接

| 项 | 内容 |
|---|---|
| 负责角色／时间 | Agent A：需求分析与架构师；2026-12-02（本地日期） |
| 赛前基线 | 分支 `feat/deliver-loop`；`baseline-pre-comp` 与阶段 1 开始时的 HEAD 均为 `4e6371223dd04c023dd5aa32f9d2cd6ee175bd14` |
| 承接输入 | 完整阅读 [06 多 Agent 开发计划](../../../06-Qoder多Agent开发计划.md#L129-L153)、[02 技术清单](../../../02-技术清单.md)、[工程约束](../../AGENTS.md)，以正本源码核对实际行为 |
| 本阶段唯一产出 | `docs/deliver/01-prd-architecture.md`：需求边界、两张 Mermaid 目标图、四组契约、交接与验收；待人工确认，不代表功能已实现 |
| Qoder Plugin 实质产出 | Superpowers `brainstorming`：按 explore → design → plan 边界，先定位基线副作用，再比较方案和冻结契约，保留人工审批门；Architecture Visualization `flow-visualizer`：据调用路径画目标架构及可回退状态机，区分同步调用、事务及异步通知。按要求只用文内 Markdown Mermaid，未生成独立图件。 |
| 实际验证 | 核对 `git status -sb`、`git tag -l`、`git rev-parse 'baseline-pre-comp^{commit}'`、`git rev-parse HEAD` 与 `git branch --show-current`；静态核对路由、服务、模型、前端构建配置、JSON 示例及图的引用关系。未运行应用、数据库、Mock、测试、构建或 Mermaid 渲染；未启动下一 Agent。 |
| 移交 | 人工确认后，B 按本文实现并以 `02-backend-handoff.md` 交实测契约；C 据本文和 `02` 接 UI、产出 `03-frontend-handoff.md`；D 据 `01–03` 独立验收与组织回流，见第 8 节。 |
| 遗留风险 | 存量自动转测路径、定制工作流缺锚点、历史审计覆盖与统计偏差、跨进程写竞争和包体均需后续验收；两条基线测试差异只是计划列出的待复核项，本阶段未测量。 |

## 1. 目标、边界与选型

需求方补齐输入，专业签核人完成方案会签，测试方取得最新软件就绪证据并在自己的权限下转测，项目管理员审查可能影响交期的改期建议。成功标准是能演示「拦截及其原因 → 人工消除阻塞 → 真流转 → 可追溯排期风控」，且项目摘要的数字可追溯到真实沙箱记录。四阶段是同一单据的**即时投影**，不是新的 Issue 状态字段，不是必须按顺序推进的审批流。`ongoing` 完整保留业务交接，不计算交付承诺、基线或项目延期风险；项目交期与单据截止日、排期紧急度与业务优先级各自独立。

| 方案 | 取舍 |
|---|---|
| **选用：薄编排 + 纯投影 + 复用真实写路径** | 权限、表单、工作流和历史仍由现有模块拥有；需提取可共享的无副作用校验及定向通知接口，避免复刻或依赖回滚预检。 |
| 前端拼装现有接口 | 接入快，但计算和权限会分散；现有问题详情 GET 会吸收快照并可能写库，直接复用刷新接口也不能提供真正预检。 |
| 持久化四阶段工作流／事件库 | 能保留编排历史，但引入第二状态源、迁移及跨事务恢复问题，容易与真实回退、会签重置及项目模式产生漂移；本期不做。 |

新增服务 `backend/services/delivery_loop.py`、三条 Mira 路由、独立沙箱及 UI。复用 Issue、Comment、ActivityLog、AgentAudit、AgentAction、ScheduleRiskEvent、Notification 与 Outbox；仅新增受控 JSON 元数据和事件类型，不改核心表结构、不迁移或补造历史。不代签、不推断审核通过、不新增成员、角色或 watcher；不扩展生产 Jira 写权限，不改现有 PM 风控接口的协议，不重写调度器，不触及 Ops。LLM 仍只参与基线的语义功能；门禁、动作选择和建议计算是确定性的。

### 基线证据与待补边界（静态）

| 基线已证实 | 本期设计补足 |
|---|---|
| [方案模块](../../backend/services/scheme.py#L40-L117) 按 profile 适用；方案说明、电气及工艺通过必需，涉及软件时还要指定软件负责人并由其签核；`submitted` 与 `locked` 不等价。已有发布稿时解锁、编辑、再发起才比较旧稿；实质变更或比对失败清票，`scheme_review` 留理由、`kind`、`changed`；[回到待评估／驳回的清空](../../backend/services/scheme.py#L187-L207) 不是 LLM 审查。 | 用安全投影披露缺签、锁与最近审查；不新增 LLM 调用或代签入口。 |
| [Issue PATCH](../../backend/routers/issues.py#L325-L345) 与 [update_issue](../../backend/services/issues.py#L551-L668) 负责写守卫；[approvals](../../backend/services/approvals.py#L81-L202) 内有会改 wait flag 的检查；PATCH 对 `software_pending` 特意提交。[Issue GET](../../backend/routers/issues.py#L295-L303) 也可能吸收快照并提交。 | GET 不委托详情端点；预检和新写入口提取共用纯判定，绝不复制上述隐式延迟入测行为。 |
| [Relay 客户端和协议](../../backend/services/software_jira.py#L71-L151) 只读；[吸收快照](../../backend/services/software_jira.py#L249-L297) 会加 watcher、改就绪、发通知及截止冲突；[调度入测](../../backend/services/software_jira.py#L429-L503) 直接以系统身份改状态，无用户工作流边和 RBAC 判定。 | 分开只读 fetch、纯模拟、受权落库；**禁止新 API 整体调用 `sync_snapshot`、`absorb_snapshot` 或调度入测路径**。 |
| [级联建议](../../backend/services/schedule_cascade.py#L290-L562) 对同项目开放工作单建图、隔离环并按工作日传播；[建议 GET](../../backend/routers/reports.py#L88-L101) 不写，`POST /schedule/analysis` 会同步风险事件；[发布基线](../../backend/routers/projects.py#L325-L368) 新建版本而非改快照。 | 第 4 阶段只切片读取、不登记风险、不自动改期；保留管理员确认及双版本检查。 |
| [Agent 审计服务](../../backend/services/agent.py#L129-L167) 记录及清理审计，[分诊](../../backend/services/agent.py#L752-L786) 与[草稿](../../backend/routers/agent.py#L468-L530) 不保证审计关联到落库单据；[确认路由](../../backend/routers/agent.py#L422-L465) 按卡片所有者执行冻结参数，[工具准备和执行](../../backend/services/agent_tools.py#L888-L954) 在确认重跑准备。 | 无可靠引用显示“未关联可核验证据”，不靠标题、先后时间或人名猜；新 API 不向 Agent 暴露无确认写工具。 |

## 2. 目标架构与状态机（均为提案，非运行证据）

第一张图追踪谁发起、在哪里拦截、谁收到结果。图中基线能力的证据见上表及第 3–7 节；新增编排、定向写、联调中继与面板是目标。持久化所有者是 Mira DB，外部 Jira 只向 Mira 提供快照，异步渠道不承诺已送达。

```mermaid
flowchart TB
  actor([需求方、签核人、测试方])
  pm([项目管理员／PM])
  card["Agent 待确认卡：冻结目标与参数"]
  relay["外部只读 Relay／独立回环 Mock"]
  subgraph mira["Mira 信任边界"]
    ui["UI：问题详情 / 项目摘要"]
    auth{"认证、项目可读、单据可见"}
    proj["只读交接投影／效能统计"]
    stage_1_intake["1 分诊人：核对输入"]
    stage_2_scheme["2 签核人：提交、签核、锁定"]
    stage_3_software_handoff["3 测试方：同步并受权转测"]
    stage_4_schedule_risk["4 PM：读基线偏差与单据级建议"]
    preview["主动动作：纯预检，确认后重查"]
    guards{"本人权限和硬门禁通过？"}
    preview_result["预检回传条件与拟议效果，不写库"]
    reject["结构化拒绝／业务拦截，不伪造转测"]
    apply_pm["既有级联抽屉：另行 PM 确认和双版本检查"]
    tx["事务：定向变更与可追溯审计"]
    db[("Mira：问题、基线与审计")]
    queue[("事务 Outbox（可用渠道）")]
    worker["异步投递：重试／死信"]
  end
  actor --> ui
  ui -->|同步 GET／POST| auth
  auth -->|GET| proj
  proj -->|读本地数据| db
  proj --> stage_1_intake & stage_2_scheme & stage_3_software_handoff
  proj -->|仅 delivery| stage_4_schedule_risk
  auth -->|POST| preview
  card -->|本人确认后走既有受权入口| guards
  preview -->|仅获准的同步动作：GET，带超时| relay
  relay -->|规范化快照或错误| preview
  preview --> guards
  guards -->|已授权的 dry run| preview_result
  guards -->|拒绝，或真实业务阻塞| reject
  guards -->|真实动作通过，或受权的部分同步| tx
  stage_4_schedule_risk -->|只读深链| apply_pm
  pm -->|确认后再执行| apply_pm
  apply_pm --> tx
  tx -->|同事务持久化| db
  tx -->|同事务入队| queue
  queue -.->|提交后消费| worker
```

第二张图表示**每个阶段都要重新投影**。决策按下表的首条匹配；非适用项目的 S4 使用独立展示枚举。`done` 不吸收后续事件，签核撤销、重新打开、软件状态与基线的变化均可逆转展示状态。并行复算，不要求先把其他三个阶段全部做完才计算风险。

```mermaid
stateDiagram-v2
  direction LR
  state "读取当前事实、重算四阶段" as evaluate
  state "pending · 未到窗口／证据不足" as pending
  state "blocked · 缺条件或配置无效" as blocked
  state "ready · 已有下一步，但未完成" as ready
  state "done · 已达成／明确跳过" as done
  state "not_applicable · 仅 ongoing 的 S4" as not_applicable
  [*] --> evaluate
  evaluate --> pending : 尚未到时点或无可核验证据
  evaluate --> blocked : 缺签、软件未就绪、测试缺项等
  evaluate --> ready : 可尝试催办以外的推进或查看建议
  evaluate --> done : 已达成或 S2/S3 明确跳过
  evaluate --> not_applicable : S4 且 work_mode 为 ongoing
  pending --> evaluate : 状态、模板或证据更新
  blocked --> evaluate : 补字段、会签、同步或重新分析
  ready --> evaluate : 人工确认动作或并发更新
  done --> evaluate : 退回、解锁、重开或风险变化
  not_applicable --> evaluate : 重新读取项目模式
```

## 3. 阶段判定与权限

### 3.1 工作流锚点、完成证据与优先级

以同项目 `Status.id` 比较。先按项目/类型的 `workflow.transition_rules`、`flow_statuses` 及 [模板和有效边](../../backend/services/workflow.py#L323-L387) 解析。`S` = 基线方案讨论（`scheme.STATUS`），`D` = 研发中（`scheme.DEV_STATUS`），`C` = `workflow.dev_complete_name(project)`，`T` = `settings.test_status`（缺省「测试中」）。锚点必须唯一、在该类型 flow 内；要求 `S → D`、`C → T` 为显式配置边（包含模板默认边），并通过 `workflow.can_transition`。不取排序的下一项，不猜同类状态，不自动跨 `C`；缺 `C` 却有 `T` 的旧/自定义图只展示不支持主动推进（可继续用既有工作流）。非方案类型不要求 S/D；其他动作不接受客户端 `status_id`。`D → C` 由人用**现有带门禁**的状态操作标记开发完成，不由新 API 自动代做；`D` 若按既有规则不能到 `C`，明确报告配置不支持。

“已跨越”只用当前锚点及可靠、连续的 `ActivityLog` `transition/status_id` 引用（`old_ref/new_ref`；规则见 6.2），不按状态排序、标题、创建时间或测试备注猜测。方案：当前 `D`，或沿当前连续历史后缀可证 `S → D`、之后没有返回 `S`、`待评估`、`已驳回`，才可认定已跨方案阶段。转测：当前 `T`，或连续后缀证实进入 `T` 后沿当前流转到通过/完成且未进入 `workflow.is_fail_status`、`重新打开`、`D`、`C` 或 `S`，才可认定已交接；`workflow.is_completed` 排除驳回。进入测试后的软件快照可以变化，不倒填历史；测试失败/重开则重新判断当前轮。没有证据时保持 `pending`，不虚报 `done`；缺状态、锚点重名或当前状态不在对应 flow 都是 `FLOW_UNSUPPORTED`，优先于依赖该配置的完成判断。

下表自上而下先命中为准。`blockers` 可并列，顺序按表中顺序，去重；`pending` 的原因也可在 `blockers`，跳过或完成则为空。阶段只反映**单据事实与规则**，不因查看者不是测试人员就把项目变成业务阻塞；用户权限进入 `next_action.allowed/reason`，并在 POST 重查。

| 阶段／优先规则 | 结果、原因与下一步 |
|---|---|
| `stage_1_intake`：`title`、`description` 去空白非空；`assignee_id` 指向启用人员；`delivery` 要 `due_date`，`ongoing` 可没有单据截止日；只有 profile 的有效表单含 `update_scope` 时，至少一个非空 `update_scope` 项（机台与标签不替代影响范围）。源：[Issue 字段](../../backend/models/issue.py#L43-L99)、[profile](../../backend/services/profiles.py#L125-L164)。 | 任一不满足 `blocked`，依序 `INTAKE_TITLE_REQUIRED`、`INTAKE_DESCRIPTION_REQUIRED`、`INTAKE_ASSIGNEE_REQUIRED`、`INTAKE_DUE_REQUIRED`、`INTAKE_SCOPE_REQUIRED`，补资料走既有编辑入口，`next_action=null`；否则 `done`。本项是观察质量，不叠加到原工作流硬门禁。AI 查重/起草证据可缺失，不影响状态。 |
| `stage_2_scheme`：`scheme.applies=false`。 | `applicable=false, done`，表示跳过，无按钮。否则 `applicable=true`。 |
| S2：锚点或边无效；或不在 `S` 且无已跨越证据。 | 前者 `blocked/FLOW_UNSUPPORTED`；后者 `pending/SCHEME_WINDOW_NOT_REACHED`（若存在后续状态但审计不足，注明不可判断，不显示催办）。 |
| S2：在 `S`，或有已跨越证据但条件已失效。 | 检查空 `scheme_note`、`scheme.submitted`、`scheme_locked`、电气票、工艺票、涉及软件时软件负责人和票；依序为 `SCHEME_NOTE_REQUIRED`、`SCHEME_NOT_SUBMITTED`、`SCHEME_UNLOCKED`、`SCHEME_ELECTRICAL_UNSIGNED`、`SCHEME_PROCESS_UNSIGNED`、`SCHEME_SOFTWARE_OWNER_REQUIRED`、`SCHEME_SOFTWARE_UNSIGNED`。任一为 `blocked`；仅已发起、锁定、当前 `S` 且缺签才提供 `remind_missing_signers`。在 `S` 时另合并 `S → D` 的工作流字段与审批缺口（`TRANSITION_FIELDS_REQUIRED`、`APPROVAL_REQUIRED`）；有可修复业务门禁时仍可在 UI 展开预检理由。 |
| S2：以上条件齐备。 | 当前 `S`：`ready`，`advance_status`；已跨越且方案证据仍有效：`done`。解锁、重签及状态重置都会触发重新判定；比较原因只来自同单 `scheme_review`，不会把 `status_reset` 标为 AI。 |
| `stage_3_software_handoff`：本类型无可用 `T` 且既未标记涉及软件，也无待判定的软件表单。 | 确认模板/规则无测试步骤才 `applicable=false, done`；若规则引用配置的测试锚点但状态不存在，或涉及软件却缺测试锚点，则为 `applicable=true, blocked/FLOW_UNSUPPORTED`，不是跳过。正常进入测试但不涉软件者仍评估测试资料。 |
| S3：适用但 `C/T`、显式 `C → T` 或起点配置无效。 | `blocked/FLOW_UNSUPPORTED`。有效图且按 3.1 已证本轮进入测试：`done`，不依靠缓存“就绪”倒推。 |
| S3：未在 `C` 或 `D`（更早、回退、失败、重开，或历史不足）；`D` 但没有显式有效 `D → C`。 | 非窗口 `pending/TEST_WINDOW_NOT_REACHED`；`D → C` 无有效边时 `blocked/FLOW_UNSUPPORTED`。 |
| S3：在 `D` 或 `C`。 | 若适用 `involves_software` 表单而值未填写：`SOFTWARE_SCOPE_UNSET`。若涉及软件，依次检查关联键、规范化快照缺失/错误/未到「待上机验证」、适用的 `software_ready` 是否为 `true`，报 `SOFTWARE_LINK_REQUIRED`、`SOFTWARE_SNAPSHOT_MISSING` / `SOFTWARE_SNAPSHOT_ERROR` / `SOFTWARE_NOT_READY`（三选一）、`SOFTWARE_READY_REQUIRED`；用既有 `test_entry_gaps` 和目标门禁补 `TEST_FIELDS_REQUIRED`（测试人、验证方式/标准、软件负责人等非就绪项）、`TRANSITION_FIELDS_REQUIRED` 与 `APPROVAL_REQUIRED`，稳定字段名见 `reason.fields` 和 `details.missing_fields`。有缺项 `blocked`。`D` 且资料齐仍是 `pending/DEVELOPMENT_NOT_COMPLETE`，必须先走原流程到 `C`；`C` 且齐是 `ready`。`D/C` 涉软件默认展示 `sync_software_and_handoff`，缺键或无权限则禁用；不涉软件的 `C` 用 `advance_status`。未选用 `software_ready` 字段的类型不伪造它。 |
| `stage_4_schedule_risk`：`ongoing`。 | `applicable=false, not_applicable`，无排期调用、无按钮；显示“持续运维模式不启用交付基线风控”。 |
| S4：`delivery` 且不在级联分析样本（史诗、结束单据）、本单参与循环，或无可用本单 forecast。 | 分别 `pending/SCHEDULE_OUT_OF_SCOPE`、`blocked/SCHEDULE_CYCLE`、`pending/SCHEDULE_DATES_MISSING`。不承诺“无风险”。 |
| S4：本单有可查看的改期建议（本单是建议对象、延误源或实际起约束的前置），且该行 `suggested_due != null`。 | `ready`，`view_schedule_cascade`；影子建议也可查看，但标“参考”，不视为发布偏差。 |
| S4：无改期建议，但本单来源/影响、正偏差或本单目标日影响有风险证据；否则基线不存在或没有本单的有效 baseline due。 | 前者 `blocked/SCHEDULE_RISK_DETECTED`；后者 `pending/SCHEDULE_BASELINE_MISSING`（未发布）或 `pending/SCHEDULE_BASELINE_ISSUE_MISSING`（未纳入或无本单基线日）。仅剩的情形 `done`：有可核对日期且无当前本单风险。 |

S4 的日期与计数来自同一次 [纯级联计算](../../backend/services/schedule_cascade.py#L318-L485)：可提取内部 per-issue 投影以取得未生成建议行的预测日期、真实约束及本单目标日影响，**不改变既有公共建议契约**。`baseline_due` 只来自已发布版本内本单的有效截止日，未纳入、无日期或 `shadow` 一律 `null`。`variance_workdays` = 工作日距离（本单 `baseline_due` → 本单 forecast），可负；缺任一日期或分析排除则为 `null`，不用引擎“当前日期当基线”的回退值。已发布基线仅可读。`target_impact_workdays` 为本单预测相对目标日的正向工作日差，无可比日期则 `null`；`is_delay_source` 独立来自本单记录。`blocked_downstream_count` 只数有延期归因于本单的去重下游：本单为该下游的 `delay_sources` 或实际促成预测后移的直接 `constraining_predecessors`，不含自身。`suggestion_count` 数同一归因规则或目标为本单且真正建议改 `due_date` 的去重行；仅风险观察/优先级提示不计，不能返回项目全量 `suggestion_count`、`edge_count` 或项目目标偏差作为本单指标。无法分析本单时两计数及 `is_delay_source` 均为 `null`，否则无命中是 `0`/`false`。

### 3.2 授权及通知边界

- 三个接口先认证启用用户。Issue GET/POST 同时要求项目 `view` 与 `get_issue/check_issue`；有私有项目单据参与权但没有项目读权限时，仍可按原规则访问原单据，本面板返回 403（含项目风险信息）。项目指标只用 `get_project(..., need="view")` 后的可见样本；关联记录再检查同项目、单据可见性。项目公开不是成员权限；参与人能看单不等于能读项目；项目归档可读、不可推进。[访问检查](../../backend/deps.py#L90-L156) 与 [权限服务](../../backend/services/permissions.py#L43-L95)。
- POST 催办复用评论的 `require_writable_issue`；转测/推进再检查 `forbidden_fields(...,{"status_id"})`、真实工作流与角色。转测角色采用 `may_enter_verification`：已指定测试人、profile 给 `tester_id` 的真实项目角色（电气默认 `tester`）、或 `admin`（含项目 lead / 系统管理员），不是凭名称判断。同步即使只会保存快照，也要求转测角色及可改状态的权限，禁止先部分写再报 403。不为自动就绪开通手填 `software_ready` 权限；权威 Relay 的受控写仅限该字段在 profile 适用且精确匹配，普通字段编辑仍守原校验。电气、工艺真实角色是 `electrical`、`process`；软件签核责任是 `software_owner_id`，不是新增 `software` 项目角色；PM 操作用 `admin` 而非新增 `pm`。[角色和字段规则](../../backend/services/permissions.py#L17-L35)、[验证及字段权限](../../backend/services/permissions.py#L133-L186)、[评论守卫](../../backend/routers/comments.py#L31-L39)。
- **新路径通知**：只选择仍启用、在同一项目有成员身份（含该项目 lead）、且单据可见并具备该事件所需职责的对象；按用户 ID 去重且去掉 actor，按既有偏好生成站内通知/Outbox。不从 Jira 人名授予权限、不新增 watcher、不复用评论默认自动订阅及泛通知。为 `add_comment`、`update_issue` 提取定向通知策略，默认旧调用行为不变；新动作禁用泛 watcher 广播、旧自动吸收和旧截止冲突通知副作用，保留原状态审计、SLA、既有工作流必要联动。站内通知不能发送给主动关闭该渠道者；邮件/Outbox 仅在渠道配置且目标符合偏好时入队，描述为“已入队”而非“已送达”（[通知](../../backend/services/issues.py#L171-L187)、[评论副作用](../../backend/services/issues.py#L944-L964)、[邮件生成](../../backend/services/reminders.py#L65-L89)）。

## 4. 冻结接口通用约定与交接投影

以下都是目标契约。JSON 中表列字段必出现，除标记 `?`（可省略的请求字段）外不靠缺键表示未知；`T|null` 表示必出现但可为空。空数组为 `[]`；时间 UTC RFC 3339，日期 `YYYY-MM-DD`；数值不返回 NaN。展示文本不是业务判据；原因用稳定代码。`{key}` 为项目或问题键，项目匹配 `^[A-Za-z][A-Za-z0-9]{1,9}$`（[现有建项校验](../../backend/schemas.py#L124)），问题由项目键、`-` 和不带前导零的正整数构成（总长不超过 32）；接受大小写并返回数据库规范键，不开放数字 ID 寻址；空白、不合规键/请求由路由返回 422；存在但无权不回显业务对象。新 Mira 接口响应 `Cache-Control: private, no-store`。新接口错误为 `{ "detail": string, "code": string, "fields": string[], "result": AdvanceResult|null }`；路由内统一依赖/校验错误映射，不改其他 API 全局错误格式。只有已获授权的 POST 业务 409 携带 `result`，上游失败、冲突、401/403/404/422 均为 `null`。500 用通用 `INTERNAL_ERROR`，不暴露异常和密钥。

### 4.1 `GET /api/issues/{key}/delivery-loop`

无 query/body，200 `DeliveryLoop`。独立读取缓存快照、证据、workflow/profile 与纯排期投影；不调用 Relay、LLM、详情 GET handler、风险同步、通知或提交。返回模型：

| 对象 | 字段（除枚举外，无额外键） |
|---|---|
| `DeliveryLoop` | `issue_key, project_key: string`；`issue_version: int`（`lock_version`）；`work_mode: delivery\|ongoing`；`current_stage: StageID|null`；`overall_status: done\|ready\|blocked\|pending`；`stages: [S1,S2,S3,S4]`；`recent_handoffs: HandoffEvent[]` |
| `Stage` | `id: StageID`（第 3 节四个固定 ID）；`title: string`；`applicable: bool`；`status: done\|ready\|blocked\|pending\|not_applicable`；`owner_role, owner_name: string|null`；`blockers: string[]`（代码）；`evidence: string[]`（短文本，不回显原方案/原日志）；`next_action: NextAction|null`；`details`：各阶段如下 |
| `NextAction` | `action: remind_missing_signers\|sync_software_and_handoff\|advance_status\|view_schedule_cascade`；`label: string`；`allowed: bool`；`reason: Reason|null`；`href: string|null`（仅级联；其他为空） |
| `Reason` | `code: string`，`message: string`，`fields: string[]`（稳定字段键，去重后按字典序）；403 优先于可见业务阻塞；`allowed=true` 时 `reason=null`（仅说明可发起，真实结果需预检）。 |
| S1 `details` | `due_required, scope_required: bool`；`ai_evidence: verified\|unverified`（仅当前操作者可见的归因成功 AI 证据） |
| S2 `details` | `submitted, locked: bool`；`missing_roles: string[]`（责任键 `electrical`、`process`、`software_owner_id`，依次列）；`votes: { electrical:bool|null, process:bool|null, software:bool|null }`；`review: SchemeReview|null`；跳过时布尔均 `false`、票均 `null`、空列表、审查 `null` |
| `SchemeReview` | `source: llm_compare\|workflow_reset`；`kind: wording\|scheme\|logic\|failed\|status_reset`；`changed: bool|null`（状态重置为 `null`）；`reason: string`（纯文本，上限 200 字符）；`at: datetime` |
| S3 `details` | `involves_software, software_ready: bool|null`；`software_jira_key: string|null`；`snapshot_status, snapshot_due_date, snapshot_fetched_at: string|null`（日期/时间按上文）；`snapshot_available: bool`（有无有效无错误快照）；`due_conflict: bool|null`（仅日期可比且开放涉软件时用 `due_conflict`；否则 `null`）；`test_status_id: int|null`；`missing_fields: string[]`；`legacy_wait: bool` |
| S4 `details` | `baseline_mode: locked\|shadow\|disabled`；`baseline_version: int|null`；`baseline_due, forecast_due: date|null`；`variance_workdays, target_impact_workdays, blocked_downstream_count, suggestion_count: int|null`；`is_delay_source: bool|null`。`ongoing` 为 `disabled` 且其余全 `null`。 |
| `HandoffEvent` | `source: activity\|agent`；`id: int`（以 `source:id` 作唯一键）；`at: datetime`；`kind: status_transition\|scheme_submit_or_unlock\|scheme_review\|scheme_vote\|software_ready\|gate_block\|signers_reminded\|software_sync\|status_advanced\|cascade_applied\|schedule_risk_decision\|ai_draft\|ai_triage`；`actor_name: string|null`；`code: string|null`；`message: string`（限定映射模板或已过滤的审查理由）；`from_status_id, to_status_id: int|null` |

`current_stage` 为顺序第一条 `applicable=true` 且不是 `done` 的阶段，`overall_status` 与该阶段一致；没有则 `null/done`。后续风险/阻塞仍显示，不被第一个阻塞遮住。责任：S1 `owner_role=null`、负责人名（没有则报告人）；S2 优先第一个缺签的角色，软件项用 `owner_role=null` ＋软件负责人名；电气/工艺候选不唯一则名字 `null`；无缺签时 `owner_role=null` ＋负责人；S3 欠软件证据时软件负责人，否则测试人，`owner_role` 为该 profile 唯一可核验的测试项目角色（否则 `null`）；S4 `admin` ＋项目 lead。跳过时两字段均 `null`。只显示本单人员或启用且同项目可见的候选；不表示授予权限。S2 可补充第二个“预检并推进”入口：在 `S` 且有可信锚点时使用同一 POST `advance_status`，并依 GET 的授权/结构化预检呈现门禁，不能用这个入口代替提交方案。

**最近 10 条事件**：先按白名单和可见性过滤，再跨源按 `created_at DESC, source ASC（activity 在前）, id DESC` 排序并截断；不用通用 `issue_detail` 历史。ActivityLog 只取 `issue_id` 精确相等的 `transition/status_id`、`updated` 的 `scheme_locked` / `scheme_review` / 三票 / `software_ready`、本契约 `delivery_handoff`、现有 `cascade_apply` / `schedule_risk_decision`。分别映射为上表事件；状态 ID 未可靠识别则为 `null`，不回显历史字符串。`ongoing` 不读出两个排期事件种类。AgentAudit 只纳入 kind `draft` / `triage` 且 `tool_calls` 有服务端写入的 `{ "name":"delivery_scope", "project_id":int, "issue_id":int }`、双引用同单且当前请求者就是 `user_id` 的记录，`ok=true` 才算 S1 已验证；没可靠 binding 便没有该证据。v1 不要求改造起草/分诊入口来生成这类记录。不解释 `exclude_key` 为主体，不用 `prompt`、`result` 或候选相似单作关联。审查取最近同单 `scheme_review`，只接收已知 `kind`/`changed` 或 `meta.reason=status_reset`；状态重置显示固定文案；其他理由以纯文本白名单过滤、截断并遮蔽敏感串，不安全则用对应 `kind` 的通用理由，不返回任何旧/新说明、LLM 原话或原 prompt。关联引用无效或不可见不输出；事件 ID 不跨接口提供寻址。

## 5. `POST /api/issues/{key}/delivery-loop/advance`

### 5.1 请求、响应与动作边界

严格 JSON：`{"action":"remind_missing_signers"|"sync_software_and_handoff"|"advance_status", "dry_run":bool, "expected_version"?:int}`。`action`、`dry_run` 必填；`expected_version` 若提供必须为正整数（JSON `null` 不接受），兼容计划的两字段 body；拒绝未知字段／action。UI 的真实提交带预检回传的 `issue_version`，包括预检后变更拒绝（409 `STALE_WRITE`）；不携带版本的客户端仍以服务器当前状态校验，按单次所选动作至多推进一步。不支持传角色、接收人、Relay URL、卡片参数或跳过门禁开关。

| `AdvanceResult` 字段 | 语义 |
|---|---|
| `action, dry_run, issue_version` | 回显动作；`bool`；当前单据 `int`（真实改变后为提交的版本） |
| `outcome` | `preview\|applied\|partial\|blocked\|noop`；业务阻塞时 `blocked=true`，否则 `false`；`partial` 只用于真实同步已改快照/就绪但没转测且被业务阻塞；`preview` 无实际变更。 |
| `reasons: Reason[]` | 主要原因在首位，去重；业务原因遵循第 3 节顺序，`noop` 可返回 `ALREADY_COMPLETE` / `REMINDER_DEDUPED`；成功空数组。 |
| `from_status_id, target_status_id, resulting_status_id: int|null` | 实际起点、计算的目标、现存结果；无适用目标为 `null`，预检/部分同步不把建议目标当实际结果。`from_status_id` 与 `resulting_status_id` 在存在有效当前状态时均非空。 |
| `effects: { snapshot_saved:bool, software_ready_changed:bool, status_changed:bool, comment_id:int|null, notified_user_ids:int[], outbox_enqueued:bool }` | 只报告已提交效果；`notified_user_ids` 仅站内通知实际写入的启用用户 ID，按 ID 升序；`outbox_enqueued` 不是送达（若无配置/偏好为 `false`）。预检、no-op 与无业务变更的 409 均全空。 |
| `preview: { relay_status:string|null, would_save_snapshot:bool, would_set_software_ready:bool, would_transition:bool, reminder_recipient_count:int }|null` | 仅 dry run 非空；接收人数为预计站内通知数，不返回收件人标识。Relay 结果仅是预览数据，不合成已写的投影。 |
| `delivery_loop: DeliveryLoop` | 预检时真实本地数据；真实动作返回提交后重新授权读取的投影；已授权业务失败 409 一并返回刷新视图。 |

| 动作 | 精确行为 |
|---|---|
| `remind_missing_signers` | 只对处于 `S`、已发起且锁定的适用方案提醒；未提交/已解锁报相应方案原因。签核齐 `noop/ALREADY_COMPLETE`。仅向缺票的 `electrical`/`process` 同项目职能成员或已指定且合格的软件负责人发送；无合格站内接收人 `NO_ELIGIBLE_SIGNERS`（即使还有缺签也不凭空造人）。写一条结构化评论（单号、缺签职责、仅合格人的 `@username`、下一步）和对应站内通知、审计；不投票、不广播。按单据、方案提交轮次（最近一次有效锁定事件 ID，无 ID 则使用稳定的当前发布稿指纹，只存不含正文的服务端派生摘要）、未签职责和接收用户逐人去重；另设同单同用户 24 小时冷却，防止反复重提。并发时在单据锁内先查已成功投递记录；全重复 `noop/REMINDER_DEDUPED` 且不再记一笔。一个人兼任两角色只提醒一次。 |
| `sync_software_and_handoff` | 仅开放且涉软件、有 `C/T` 有效锚点、处 `D/C`、有单号、满足转测 actor 权限的单据；本轮已转测且有权限则 `noop`，不再拉取。使用注入的 `SoftwareJiraClient.fetch` 仅 GET；返回成功时标准化、只写当前单，不改关联键、测试人、截止日、基线、优先级。只有去空白精确等于 `待上机验证` 才可自动标记适用的 `software_ready=true`，不因非就绪快照主动清除已有手填标记，但非就绪快照自身仍阻挡本接口转测。仅 `C → T` 可转测；`D` 即使软件已就绪，也只允许同步并提示先经现有流程标记开发完成。测试资料读 `test_entry_gaps` 与模板门禁；证据不齐不降级为系统入测。截止冲突只作为单据提示（两模式均可），不自动推迟 Mira 截止日期、发截止冲突邮件或制造项目风险事件。演示级联用经授权的 Mira 计划变更触发，不把 Mock 改日等同于 Mira 基线偏差。 |
| `advance_status` | 在 `S` 仅可 `S → D`，在 `C` 仅可 `C → T`（涉软件时必须有已缓存的有效就绪证据及既有硬门禁，当前入口不拉 Relay）；在 `D` 无下一跳由本动作负责，返回 `noop/ALREADY_COMPLETE`（研发入口已经到达，不宣称开发完成）；在已证转测的状态也为 `noop/ALREADY_COMPLETE`。其他状态 `NO_SUPPORTED_TRANSITION`；已到锚点不能被重复请求重写，进到下一锚点须新的意图和预检。未配置所需显式边 `FLOW_UNSUPPORTED`，绝不改用管理员绕过或选其他边。 |

**预检与原子性**

1. 先查认证、作用域、归档、动作权限，再做业务校验和可选 Relay fetch；`GET` 永不外呼。`dry_run=true` 只有合格同步动作可做一次只读 Relay GET（沿用客户端 8 秒超时），其余只查本库。预检用纯函数取即将生效的快照与字段值，不变更 ORM、不要 autoflush 脏对象、不要开写锁、写审计、Call LLM、创建 job/outbox 或先执行再回滚。将 [现有 `check_fields`](../../backend/services/approvals.py#L162-L202)／[update_issue 守卫](../../backend/services/issues.py#L582-L668) 中可复用的校验提为无副作用判定，参数化拟议快照、必填、状态边和审批；既有 PATCH 的 `software_pending` 设标/提交是旧入口适配策略，不进入纯函数。任何 `enforce=False`、跳审批/测试权限、自动创建审批、直接写 `status_id` 都不允许在新接口使用。
2. 真实同步先在无写锁时取外部快照，进事务重新载入有效用户、项目模式/归档、成员权限、Issue、关联键和工作流配置；并用 [版本锁](../../backend/services/concurrency.py#L15-L43) 串行化同单写，执行共享校验。取样前后若关联键/本地版本变化或读到更新快照（避免迟回包覆盖新观察），409 `STALE_WRITE`，刷新重试；不能只信预检结果。B/D 验证与非本入口写者（包括旧 scheduler）的锁竞争；PostgreSQL 以行锁/条件更新保证新路径的最终验证窗口，SQLite 测试同一语义，不能把 SQLite 锁行为当生产证据。状态写调用 `update_issue(..., enforce=True, sync_jira=False)` 的共用写路径，限本单，定向通知；正常状态审计与 SLA 仍由它维护。若拟议子任务流转会触发基线 [`_start_parent`](../../backend/services/issues.py#L802-L805)，本入口以 `PARENT_TRANSITION_REQUIRED` 拒绝，请用户走原流程显式处理，既不静默改父单，也不绕过该联动。检查状态 ID 真实改变为 `T` 且有相应 `transition` 事件才称“转测”，不是快照入库或 `software_ready=true`。
3. 默认同事务持久化状态/快照/就绪、业务通知、Outbox 与 ActivityLog。**唯一业务部分成功**是已授权的同步拿到有效快照、但仍缺开发完成、就绪、测试资料或审批：保存规范化快照、按规则自动就绪（若适用），记录 `partial` 和阻塞原因，不流转、不置 `_software_test_wait`。若该单本来就有旧 wait flag，业务不放行时不喂新快照、不改/清 flag，报 `LEGACY_WAIT_ACTIVE`（409），避免替旧 scheduler 铺路；该 flag 的既有独立调度行为仍可能发生，QA 必须区分来源。无错误且有效内容（`status, assignee, tester, due_date`）不变时保留已存 `fetched_at`，以免重复同步制造假变更；响应的 preview 可展示本次 Relay 状态。部分条件仍阻塞且内容或就绪均未变化则是 `blocked` 409，而非 `partial`。Relay 无效响应（非对象、规范化后没有非空状态）／拒绝／超时不落错误快照或覆盖缓存；合法但不认识的状态保留为软件未就绪，缺失的可选截止日可为 `null`。其他失败不留业务变更；403 与 dry run 不留该动作 ActivityLog、评论、通知、Outbox 或 flag。授权但业务 409 可只留一笔拦截审计，不改变 Issue 版本。
4. `delivery_handoff` ActivityLog `meta` 白名单：`action, outcome, blocker_codes, issue_version_before, from_status_id, to_status_id, comment_id`、内部去重键、实际通知接收 ID、可选已确认 `agent_action_id`；按相同单据、动作、版本、目标、原因集合去重真实拦截，排除 `STALE_WRITE`、权限失败、外部失败与无效请求。方案票重置来源与新增状态审计分开。审计及日志不含密钥、原始 Relay 响应、模型提示/响应、原始方案或会话内容；通知最小化。列表只输出 4.1 投影，而非 `meta` 全量。通知仅在目标内容有变化时产生，软件 ready 与转测同时发生时同类每人至多一次；就绪可通知符合条件的当前负责人，转测可通知符合条件的当前 tester（本人不自发自收，无可投的测试人不冒充通知）。
5. 人类 UI 的上下文确认后直接发 `dry_run=false`，不伪造一张 AgentAction 卡；Agent 发起的写仍只经现有本人 `AgentAction` 确认端点。卡的目标/动作/版本服务端冻结，确认时锁定 pending 卡并重新检查 actor 与项目/issue/字段，幂等执行并留审计；不得通过聊天直打 advance、不代签，不写系统身份。若未来把这些动作包装成工具，只可委托同一验证/执行服务，不开放新的无确认路由。本期不新增工具权限。方案发起审核与 PM 改期确认是不同的上下文，不能拿交接预检当 PM 授权。

### 5.2 HTTP 与代码

| HTTP | 冻结处理 |
|---|---|
| `200` | GET 正常；POST 预检返回 `preview`（可 `blocked=true`），或执行 `applied` / `partial` / `noop`。`partial` 即已改业务数据且仍阻塞。 |
| `401` / `403` | `UNAUTHENTICATED`；`PROJECT_VIEW_FORBIDDEN`、`ISSUE_VIEW_FORBIDDEN`、`PROJECT_ARCHIVED`、`COMMENT_FORBIDDEN`、`ISSUE_WRITE_FORBIDDEN`、`FIELD_WRITE_FORBIDDEN`、`TEST_ROLE_REQUIRED`（仅 actor 权限）、`ASSIGNEE_ACCEPT_REQUIRED`（真实守卫适用时）。无业务投影。 Relay 认证失败不是 Mira RBAC 的 403。 |
| `404` / `422` | `ISSUE_NOT_FOUND` / `PROJECT_NOT_FOUND`；`INVALID_REQUEST`（畸形 JSON、内容或参数类型错误等；返回校验字段键，不回显输入）。 |
| `409` | 没有业务变更的真实阻塞：第 3 节相关代码，加 `NOT_APPLICABLE`、`NO_SUPPORTED_TRANSITION`、`NO_ELIGIBLE_SIGNERS`、`LEGACY_WAIT_ACTIVE`、`WORKFLOW_EDGE_NOT_ALLOWED`（边检查不通过）、`PARENT_TRANSITION_REQUIRED`、`REOPEN_REASON_REQUIRED` / `OPEN_SUBTASKS`（若真实守卫触发）；包含 `result.outcome=blocked`；顶层 `code/detail/fields` 镜像 `result.reasons[0]` 的 `code/message/fields`。`STALE_WRITE` 单列、`result=null`。映射已有 `transition_gate` 到对应具体字段/类别及 `TRANSITION_FIELDS_REQUIRED`；`software_pending` 映为 `SOFTWARE_NOT_READY`，不得触发等待写入。 |
| `502` / `503` | `RELAY_UPSTREAM_ERROR`（外部拒绝、缺单、响应无效）、`RELAY_UNAVAILABLE`（超时/网络）、`RELAY_NOT_CONFIGURED`（未配置）；都无业务或审计副作用，返回安全短文案。 |

## 6. `GET /api/projects/{key}/delivery-metrics`

纯读、无 query/body、200。项目读授权及归因同第 3 节；不执行循环风险分析、不创建历史，并在 `ongoing` 直接略过所有基线/排期建议/风险查询。`cohort="visible_project_retained_history"`：当前可见的本项目数据、现存 Issue 含已结束与子任务（排除史诗、无效引用），历史取现有留存全量；不是全集团、不是时间窗 KPI。`as_of` 为本次采集 UTC 时间，`visible_issue_count` 为样本单数，当前门禁只看这些样本的开放单；有归档项目可读，但不把归档禁写算成业务阻塞。四项分别算，不将当前与历史相加。

### 6.1 门禁、AI 与风险

- `gate_blocks` 三组 `scheme, software_readiness, testing`。当前每组分母 = 开放样本中正在本组有可判定入口的不同单据：方案在 `S→D` 且 `scheme.applies`；软件在 `C→T` 或 `D→C` 且涉及软件；测试在 `C→T`（含纯硬件）。配置无效、未来阶段、历史状态不算输入不足。分子 = 分母中按第 3 节只含本组业务条件阻塞的不同单据：方案取 `SCHEME_*` 缺项（不含窗口之外）；软件取 `SOFTWARE_LINK_REQUIRED`、快照三选一、`SOFTWARE_READY_REQUIRED`；测试取 `TEST_FIELDS_REQUIRED` 的测试资料缺项（其中软件 owner 缺失归入 `software_readiness`，在该组的窗口内另计）。通用项目审批/自定义字段与 actor 403 不装作这三类原因。同一单可在不同组出现，总数字段按集合并集计算。历史分母 = 留存且可归因的三类白名单事件并集（不同 ActivityLog ID），只计真实且去重的 `delivery_handoff` 阻塞／部分写含对应原因及实质变更 `scheme_review`（`changed=true && kind in {scheme,logic,failed}`），不含 `status_reset`、预检、未授权失败、没有留存的旧拒绝。组内 `history.numerator=本组事件数`；顶层 `history.numerator` 是并集事件数；无“总尝试率”的假设。`blocked_issue_keys` 排序去重，`historical` 分 `blocked_events, resign_events` 两个计数（顶层也按事件 ID 去重）。
- `ai_adoption` 分母 = 可归因 `AgentAction` 的不同卡 ID，状态 `pending/done/rejected/failed` 均算提议；分子 = `done`（本人确认且 runner 成功返回，不保证改变字段）。`details` 分状态计数。服务端在提议验证目标时向 `args._delivery_scope` 持久化 `{project_id:int, issue_id:int|null}`，对 payload 仅信任由服务端校验并写入的保留字段，不允许模型自报。已有单据级写卡需要非空 `issue_id` 及同项目可见引用；项目级 `create_issue`、`apply_workflow` 准许 `issue_id=null` 并在同项目核验权限（创建成功的可归因结果写入已核验的 `result._delivery_scope`，作为对已创建目标的可见性约束）。元数据矛盾、越权、目标不可追溯或历史卡无这些可靠指针，排除，**不凭创建者属于某项目或按标题猜项目**。不暴露卡片内容、标识或不归属的总量。不把草稿／报告／提示点击当卡片。
- `risk_resolution` 仅 delivery：分母 = 同项目且 `source_issue_id` 可归属、可见并在 cohort 的不同 ScheduleRiskEvent ID，只计现存已登记事件（不是 GET 预测的建议）；分子 = 当前状态 `accepted`、`rejected`、`resolved` 的并集。`new/worsening/acknowledged/snoozed` 不算处置，未知状态归 `other`、只进分母；示意已处置不是“已经消除的延期”。状态来自[同步/自然消退](../../backend/services/schedule_cascade.py#L567-L656)、[PM 应用和决策](../../backend/services/schedule_cascade.py#L814-L888)，`ongoing` 整项 `null`。

### 6.2 耗时、单位与 JSON

`avg_handoff_hours` 只衡量两个可核验的实际等待窗口：`scheme_to_development`（进入 `S` → `S → D`），`development_complete_to_test`（进入 `C` → `C → T`）。在每个 Issue 按 `(created_at ASC,id ASC)` 重播 `action=transition, field=status_id`；仅用 [ActivityLog](../../backend/models/collab.py#L78-L98) 的 `old_ref/new_ref` 均非空、不同、存在且同项目的 ID。使用当前可识别锚点并说明历史配置可能不同；缺 ID、删除、错链（相邻边前后 ID 不接）、迁移/导入初始状态/只有一端或负时长都不补猜。具体配对：进入起点创建未完样本；紧随其后的有效出边若去目标则闭合并只计一次，否则丢弃；每次重新进入开启新样本；缺证据或不连续清空未完样本，从下一条独立有效的“进入起点”边重新计，时间相同以 ID 打破平局，允许 0 小时。已明确记载的系统 transition 可以计入（需同样有两端证据），调度器跳过 `C` 的 `D → T` 不计。分子 = 所有闭合样本 UTC 时间差秒数之和 / 3600；分母 = 样本数（非单据数）；详情两个窗口分别统计；不将“没有审计”当“耗时为零”。

冻结字段：`project_key:string, work_mode:delivery|ongoing, cohort:string, as_of:datetime, visible_issue_count:int, gate_blocks:GateBlockMetrics, ai_adoption:Rate, avg_handoff_hours:Hours, risk_resolution:Rate|null`。`gate_blocks` = `GateGroup` 加 `details:{scheme:GateGroup,software_readiness:GateGroup,testing:GateGroup}`；`GateGroup` = `{current:{numerator:int,denominator:int},history:{numerator:int,denominator:int},blocked_issue_keys:string[],historical:{blocked_events:int,resign_events:int}}`。`Rate={numerator:int,denominator:int,rate:number|null,details}`；AI details 固定四状态，风险 details 固定八状态（含 `other`）。`Hours={numerator:number,denominator:int,hours:number|null,details:{scheme_to_development:HoursBucket,development_complete_to_test:HoursBucket}}`，`HoursBucket` 为同结构但无 `details`。率为 `0..1`，UI 才转换为百分比；计算用未舍入的和，序列化比率/小时四舍五入到至多 4 位小数。分母零的率/均值 `null`，显示“0/0：暂无可归因提议／风险／交接样本”；门禁组是计数不算百分比，`0/0` 解释为未进门禁窗口／无可核验历史，不与“0 次阻塞但有人进入窗口”混淆。

示例：`ongoing` 某个空样本（以下全是契约示例，不是测量值）。

```json
{
  "project_key":"OPSDEMO","work_mode":"ongoing","cohort":"visible_project_retained_history",
  "as_of":"2026-12-02T06:15:00Z","visible_issue_count":0,
  "gate_blocks":{
    "current":{"numerator":0,"denominator":0},"history":{"numerator":0,"denominator":0},"blocked_issue_keys":[],"historical":{"blocked_events":0,"resign_events":0},
    "details":{
      "scheme":{"current":{"numerator":0,"denominator":0},"history":{"numerator":0,"denominator":0},"blocked_issue_keys":[],"historical":{"blocked_events":0,"resign_events":0}},
      "software_readiness":{"current":{"numerator":0,"denominator":0},"history":{"numerator":0,"denominator":0},"blocked_issue_keys":[],"historical":{"blocked_events":0,"resign_events":0}},
      "testing":{"current":{"numerator":0,"denominator":0},"history":{"numerator":0,"denominator":0},"blocked_issue_keys":[],"historical":{"blocked_events":0,"resign_events":0}}
    }
  },
  "ai_adoption":{"numerator":0,"denominator":0,"rate":null,"details":{"pending":0,"done":0,"rejected":0,"failed":0}},
  "avg_handoff_hours":{"numerator":0,"denominator":0,"hours":null,"details":{"scheme_to_development":{"numerator":0,"denominator":0,"hours":null},"development_complete_to_test":{"numerator":0,"denominator":0,"hours":null}}},
  "risk_resolution":null
}
```

### 6.3 问题接口交互示例

合法请求与越权示例（均为契约示例）：

```json
{"action":"sync_software_and_handoff","dry_run":false,"expected_version":7}
```

```json
{"detail":"只有授权测试人员可以转测","code":"TEST_ROLE_REQUIRED","fields":[],"result":null}
```

同一请求获准但仍无法转测时，典型 200 `partial`：`from_status_id=target 前的 C ID`、`target_status_id=T ID`、`resulting_status_id=C ID`、`snapshot_saved=true`、`status_changed=false`。以下 200 GET 展示此后缓存已就绪、但缺验证标准的单据（编号、状态 ID 均为示意）：

```json
{
  "issue_key":"ELEC-203","project_key":"ELEC","issue_version":8,"work_mode":"delivery","current_stage":"stage_3_software_handoff","overall_status":"blocked",
  "stages":[
    {"id":"stage_1_intake","title":"需求起草与分诊","applicable":true,"status":"done","owner_role":null,"owner_name":"演示负责人","blockers":[],"evidence":["未关联可核验的 AI 审计"],"next_action":null,"details":{"due_required":true,"scope_required":true,"ai_evidence":"unverified"}},
    {"id":"stage_2_scheme","title":"方案会签","applicable":true,"status":"done","owner_role":null,"owner_name":"演示负责人","blockers":[],"evidence":["已锁定，所需签核已齐"],"next_action":null,"details":{"submitted":true,"locked":true,"missing_roles":[],"votes":{"electrical":true,"process":true,"software":true},"review":null}},
    {"id":"stage_3_software_handoff","title":"软件联调与转测","applicable":true,"status":"blocked","owner_role":"tester","owner_name":"演示测试人","blockers":["TEST_FIELDS_REQUIRED"],"evidence":["软件 Jira 已待上机验证，缺验证标准"],"next_action":{"action":"sync_software_and_handoff","label":"同步软件 Jira 并尝试转测交接","allowed":true,"reason":null,"href":null},"details":{"involves_software":true,"software_ready":true,"software_jira_key":"SWJIRA-2048","snapshot_status":"待上机验证","snapshot_due_date":"2026-12-03","snapshot_fetched_at":"2026-12-02T06:13:00Z","snapshot_available":true,"due_conflict":false,"test_status_id":31,"missing_fields":["verify_criteria"],"legacy_wait":false}},
    {"id":"stage_4_schedule_risk","title":"基线与级联风控","applicable":true,"status":"ready","owner_role":"admin","owner_name":"演示项目经理","blockers":[],"evidence":["本单有可查看的工作日改期建议"],"next_action":{"action":"view_schedule_cascade","label":"查看级联改期建议","allowed":true,"reason":null,"href":"/projects/ELEC/timeline?cascade=1&focus=ELEC-203"},"details":{"baseline_mode":"locked","baseline_version":2,"baseline_due":"2026-12-03","forecast_due":"2026-12-07","variance_workdays":2,"target_impact_workdays":0,"blocked_downstream_count":0,"suggestion_count":1,"is_delay_source":false}}
  ],
  "recent_handoffs":[{"source":"activity","id":720,"at":"2026-12-02T06:13:00Z","kind":"software_sync","actor_name":"演示测试人","code":"TEST_FIELDS_REQUIRED","message":"已保存快照，尚未转测","from_status_id":30,"to_status_id":30}]
}
```

## 7. Mock、沙箱与前端集成

### 7.1 Mock Relay HTTP 协议

`backend` 现有客户端读 `GET /api/jira/relay?key=<KEY>`、`X-Api-Key`，默认通过 `http://127.0.0.1:18787`（只绑定 `127.0.0.1`，拒绝其他地址与异常 Host；不作为生产 Relay）。`scripts/demo/mock_software_jira.py` 只拥有内存中的演示 Jira 记录，不直接碰 Mira DB；拆成注入内存 client 的业务测试与真实 HTTP 兼容测试。初始有 `SWJIRA-2048`（开发中）、`SWJIRA-2099`、`SWJIRA-2100`，均假人名和相对沙箱日设定的日期。合法键去首尾空白并大写，匹配 `^SWJIRA-[1-9][0-9]{0,8}$`；不合规则 422，合法未播种键 404。

| 方法、路径 | 请求／响应 |
|---|---|
| `GET /api/jira/relay?key=SWJIRA-2048` | 必需 `X-Api-Key`、单一 `key`。200 JSON **顶层** `assignee:string|null, tester:string|null, status:string, due_date:date|null`，不要包 `fields`，不要返回内部版本或 key。客户端自行填 `fetched_at/error`。 |
| `GET /` | 200 HTML 中文控制台，不串接 Mira 登录、不输出密钥；未解锁只给静态壳。初始和刷新数据由有按头鉴权的 `GET /api/mock/issues` 返回 `{issues:MockIssue[],generation:int}`，按 key 升序。 |
| `POST /api/mock/issues/{key}` | JSON `{status?:"开发中"|"待上机验证",due_date?:date|null,expected_version:int,expected_generation:int}`，至少一个修改项，日期严格有效 ISO 日、`null` 清空；版本为正整数，不接受未知字段。200 `MockIssue` 为 Relay 四字段加 `key:string,version:int,generation:int`。版本不符 409 `STALE_MOCK_WRITE`，无修改；同内容不增版本。 |
| `POST /api/mock/reset` | JSON `{expected_generation:int}`；一次原子恢复三张初始演示单、版本置 1、generation 递增；200 与列表相同。过期 generation 409，不接受额外字段。 |

错误 JSON `{detail:string,code:string}`：缺密钥 401 `MOCK_AUTH_REQUIRED`、凭据不符或浏览器跨源/Host 无效 403 `MOCK_FORBIDDEN`、缺演示单 404 `MOCK_ISSUE_NOT_FOUND`、过期 409 或 422 `INVALID_REQUEST`。所有数据读、状态更改、重置使用常量时间比对的 `X-Api-Key`；Mock 后端仅运行时注入，不提供默认公开 key。浏览器由操作者手输，只存于页面 JS 瞬时内存，不保存到文件、cookie、localStorage、日志、URL、模板或响应；仅接受预期 loopback `Origin` 的浏览器写，拒绝 cross-site 请求、无 CORS 凭证/通配、要求自定义鉴权头及 JSON，非浏览器 CLI 以无 Origin + 有效头认证，禁止表单写。所有接口 no-store；控制台用纯文本/转义，不拼接外部字符串成 HTML。单进程单 worker，读、写和 reset 共用锁及 generation，测试用各自进程/独立端口（默认仍是 18787）和独立状态，避免演示互相覆盖。

```json
{"assignee":"演示软件工程师","tester":"演示测试人","status":"待上机验证","due_date":"2026-12-03"}
```

沙箱 `scripts/demo/seed_competition_sandbox.py --reset` 复用 [seed_local_cases.py 的建样例函数](../../scripts/demo/seed_local_cases.py#L214-L279) 与 [Case 3 的关联及阶段](../../scripts/demo/seed_local_cases.py#L329-L371)。只允显式指定的一次性本地演示 DB、Mock 地址、沙箱模式；不盲调现有 reset，它会重建 `ELEC/MECH/PROD` 等项目并修改模板/我的工作（[seed main](../../scripts/demo/seed_local_cases.py#L457-L534)）。确认非生产非共享库，重置锁保证不并发，以真实鉴权 reset API 协调两端；不宣称跨进程原子，任一步失败显式报错并允许同一沙箱重跑。输出规范单号（按现场生成的键，不硬编码序号），核对 Case 3 ↔ `SWJIRA-2048`，Case 1 ↔ `2099`、Case 2 ↔ `2100`，Case 4/5 做起草/返工。用假用户通过真的提议、确认/拒绝、工作流流转、基线发布和风险分析/处置业务入口生成可归因 `AgentAction`、`ActivityLog`、`ScheduleRiskEvent`；不要直接塞历史行、调整审计时间凑图或调用真实外部业务/邮件。单元测试可注入样本数据验证公式，演示必须用真实路径生成的**沙箱记录**，不是生产效果。实际邮件发送在沙箱禁用或只用测试 sink。

### 7.2 UI 挂载、导航与性能

- [App 路由](../../web/src/App.tsx#L11-L29) 已懒加载 Summary、Timeline 和 IssuePage；[IssuePage](../../web/src/pages/IssuePage.tsx#L1-L12) 复用 [IssueDetail 的 IssueBody](../../web/src/components/IssueDetail.tsx#L662-L669)，在其活动区前（[实际锚点](../../web/src/components/IssueDetail.tsx#L1129)）挂 `web/src/components/DeliveryLoopPanel.tsx`，使独立页与复用详情入口一致。[项目 Summary](../../web/src/pages/Summary.tsx#L115-L132) 摘要视图挂 `web/src/components/DeliveryMetricsCard.tsx`，两模式同位置，在 ongoing 用清晰的不适用提示。两组件各自 `React.lazy` + `Suspense`/局部错误边界，按详情/摘要挂载后按需加载，入口不静态导入新组件、大图或新大依赖。
- 四段徽标配文字（不只靠颜色）、角色、阻塞和详情、方案审查理由、可折叠事件；按 `code` 翻译、服务端理由按纯文本显示；完整键盘和焦点路径。按钮先预检，显示目标、阻塞、会否部分同步或已重复，再由人确认。受权的 `would_save_snapshot`/`would_set_software_ready` 可让用户明确确认仅同步；其他阻塞禁止真实执行。并发截止不自动重试写，重新预检。Toast 区分“转测成功”“仅同步，未转测”“未改变”“没有权限”；部分成功也失效 `['issue', key]`、`['comments', key]`、`['activity', key]`、新增 `['delivery-loop', key]` 和 `['delivery-metrics', projectKey]`，不靠另一个有副作用的基线 GET 补写正确性。403 UI 无数据，发生权限变化清缓存；加载、空态、失败互不冒用。
- S4 链接 `/projects/{projectKey}/timeline?cascade=1&focus={issueKey}`；基线具备 [Summary 级联深链](../../web/src/pages/Summary.tsx#L157-L165) 和 [Timeline 初始化、focus 归因](../../web/src/pages/Timeline.tsx#L263-L289)。拟补同路由 query 改变时仍同步打开/关闭、首次按焦点突出本单相关建议（`CascadeDrawer` 的 [当前默认全选](../../web/src/components/CascadeDrawer.tsx#L106-L115) 不能误作本单建议已选），并有无命中空态，不自动提交。基线 [useCascade](../../web/src/components/CascadeDrawer.tsx#L61-L67) 在 Timeline、Summary 和抽屉共用的是会写风险事件的 `POST /schedule/analysis`，不是纯 GET；本期三处自动读取统一改用 [GET `/api/projects/{key}/schedule/cascade`](../../backend/routers/reports.py#L88-L101)，避免挂载/深链时隐式登记风险。管理员需看已登记状态和锁版本时由 [GET `/schedule/risks`](../../backend/routers/reports.py#L142-L151) 只读补齐，按建议行 `id` 对 `source_issue_id`、`kind=schedule_delay`；没有可靠匹配时显示“未登记”，无版本不得发风险决策，已登记状态不冒充本次预测。非管理员仅获取建议，不拉风险决策详情、不将未加载状态显示为零。PM 如需显式登记，使用单独确认的既有 `/schedule/analysis`，刷新建议和风险记录；非管理员仅有读路径，禁用现有抽屉自动触发的 [admin preview](../../web/src/components/CascadeDrawer.tsx#L119-L156) 及写控件。PM 另走既有 `POST /schedule/cascade/preview`、`/apply`，保留 `analysis_token` 与逐项 `expected_lock_version`，默认不联动优先级；旧 token 是 `stale:true` / `stale_analysis`，单项版本冲突 `skipped.reason=stale_issue`，刷新后需重新确认（[真实保护](../../backend/services/schedule_cascade.py#L724-L790)），不得拿本单 `issue_version` 代替。`ongoing` 无深链、不请求任何项目级排期能力。
- 四道门：`npm run i18n:check`（新增译文进 `web/src/locales/en/`，含空态/代码理由）、`npm run typecheck`、`npm test`、`npm run build`。[package.json](../../web/package.json#L6-L15) 的 build 调 `bundle:check`；[check-bundle.mjs](../../web/scripts/check-bundle.mjs#L44-L69) 以当前 `index-*.js` 非 gzip 原始字节 `<=580000` 为硬门，不是 [Vite 900 kB 告警](../../web/vite.config.ts#L13-L21)。C 必须记实际产物大小、Design Review 与键盘结果，不以阶段 1 静态值冒充构建。

## 8. 里程碑、QA 与未决验证

| 交接 | 里程碑与验收 |
|---|---|
| A → B（人工确认后） | 先 TDD 锁定状态表、角色/副作用、两个软件里程碑和 Mock HTTP；复用守卫、保证 409/403 的副作用差异、提供真实沙箱及按 cohort 可追溯的统计。实现后跑 `.venv/bin/ruff check`（新增/改动文件）和 `.venv/bin/pytest -q` 的相关用例（含 scheme、software readiness、schedule cascade、agent）。`02` 记录实际契约、验证命令/结果、连接与重置边界。 |
| B → C | 用 `01+02` 接两面板，测预检/结果/重新取数、深链、权限空态和 ongoing；先验收用例后写组件。Design Review 检查一致性/可访问性，四道前端门及实测字节写入 `03`，补 D 用稳定的可访问名称和选择器。 |
| `01–03` → D | 独立完成 `tests/backend/test_delivery_loop.py` 八类用例及 Playwright `web/e2e/competition-delivery-loop.spec.ts`（登录、真实详情动作、门禁、摘要、时间线抽屉），在空闲端口以 `PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820` 运行。Chrome DevTools 核 Console/网络无非预期错误；`/code-review` 对 `baseline-pre-comp..HEAD` 审查；`04` 记真实结果，且完成一次 QA 发现 → 分派 B/C 修复 → 独立复测闭环。 |

| # | 八类必测（检查实际落库行为，不只看文案） |
|---|---|
| 1 | 四阶段完整：S1 补齐、S2 签核进 `D`、原流程标记 `C`、受权转测 `T`、本单基线投影/级联建议与审计；证明阶段可并行重算，AI 未关联不阻塞；缺锚点不猜状态。 |
| 2 | 缺三方中的应签角色：预检有代码和字段且无副作用，真实推进 409；催办一条评论、仅合规 @/站内通知、可去重审计。对停用、跨项目、无评论权限、重复/并发点击做负例。 |
| 3 | 既有发布稿 → 解锁 → 核心方案变动 → 重新发起，注入实质变化/失败清票；纯措辞不清票；状态重置不冒充 LLM。最近审查有 kind/reason，不泄漏原始文本。 |
| 4 | 普通非测试者进测试 403，包括尝试同步与干跑；断言外呼、快照、就绪、状态、flag、评论、通知、Outbox 和 ActivityLog 均未被该请求更改；加项目不可读但原单参与者可见、归档的检查。 |
| 5 | 注入 Mock client：开发中可授权部分同步但阻塞，切到精确「待上机验证」后从 `C` 转测；覆盖只有 `D`、测试缺项、旧 flag、缓存相同/重复、Relay 错误、失效版本及不监听 watcher，验证新 GET 从不外呼，dry run 的 GET 调用不会落库。另验真实 HTTP 契约与重置/过期版本。 |
| 6 | 已发布基线不变，邻项并发改期打旧 token 或逐项旧版本，原接口报告 stale/skipped 且不替用户改期；仅受权 PM 可 apply。独立链、环、缺基线/日期以及工作日正负偏差不能污染本单统计。 |
| 7 | ongoing 匹配 S1–S3 门禁和交接；断言 GET/POST 响应重算、metrics 与前端不调用任何基线、项目级排期计算或风险读写，S4 `not_applicable`、`risk_resolution=null`；单据截止日、软件冲突提示不冒充交期风险。 |
| 8 | 效能以可归因、可见真实样本核分子/分母：三类当前/历史去重、未绑定卡排除、留存历史比率、重入时间窗口/无可靠 refs、风险枚举、0/0 空态；最近事件合并排序及 10 条限额单独验证。 |

需专门复核：现存 `GET issue`、scheduler 与真实写之间的并发/审计来源，旧 wait flag 可能独立触发入测；自定义模板锚点覆盖率与审计缺口不能靠推测填补；真实通知配置影响投递而非业务是否完成；全项目图计算可按一次请求复用查询结果，B/D 校验查询数及延迟，不在阶段 1 声称达到性能数据。阶段 4B 对计划指出的 [help KB 标题断言](../../tests/backend/test_help_kb.py) 和 [创建不能直接从测试开始](../../tests/backend/test_software_readiness.py) 做基线复现、根因归属和修复前后对照；本阶段只知道计划列出它们，**未测量漂移或通过率**。到此停在书面设计评审，未授权任何实现或后续 Agent 启动。
