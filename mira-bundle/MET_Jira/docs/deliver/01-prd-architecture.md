# Mira 可信交付控制面 v2：PRD、架构与 API 契约

## 0. v1 → v2 需求升维变更说明与阶段 1B 交接

**先预演，再点头，后留证。** v1 的四阶段纯投影、同一操作者权限下的主动交接、效能口径和独立 Mock 联调底座继续有效。v2 在原确认入口加入 I1「看着后果确认」的回执与世界状态指纹，用 I5 为实际裁决／交付动作和四 Agent 交接留存可校验证据；用 I2-L0 标注实质方案变更的复核重点、用 I3a 回答确定性的改期反事实。**不是**第二套工作流或写入口；不做 I2-L2 精准豁免重签、I3b 概率图、生产部署。

| 项 | 内容 |
|---|---|
| 负责角色／状态 | Agent A：需求分析与架构师，阶段 1B；本规格待人工评审，未实施 |
| 三条历史边界 | 赛前 `baseline-pre-comp` = `4e6371223dd04c023dd5aa32f9d2cd6ee175bd14`；1A `2cbe741` 原样保留；1B 输入为 `feat/deliver-loop` 的计划稿 `a77126d` |
| 承接输入 | [06 终版及指令 1B](../../../06-Qoder多Agent开发计划.md#L138-L166)、[02 技术清单](../../../02-技术清单.md)、[工程约束](../../AGENTS.md)，以正本源码核实，证据见 §§1–4 |
| 本阶段唯一产出 | 增量更新 `docs/deliver/01-prd-architecture.md`。Superpowers `brainstorming` 比较方案并保留人工实施门；Architecture Visualization `flow-visualizer` 用文内 Mermaid 分绘现状、目标架构、目标数据流和四阶段状态机，不产出独立文件。 |
| 验证与移交 | 仅静态核对，未运行应用、数据库、Mock、测试、构建或 Mermaid 渲染。1B 作为独立文档提交，保留 1A 历史。人工确认后才开始阶段 2；B/C/D 分别交付 `02-backend-handoff.md`、`03-frontend-handoff.md`、`04-qa-delivery-report.md` 并执行 §8。 |

## 1. 目标、边界与选型

需求方补齐输入，专业签核人完成方案会签，测试方取得最新软件就绪证据并在自己的权限下转测，项目管理员审查可能影响交期的改期建议。成功标准是能演示「拦截及其原因 → 人工消除阻塞 → 真流转 → 可追溯排期风控」，且项目摘要的数字可追溯到真实沙箱记录。四阶段是同一单据的**即时投影**，不是新的 Issue 状态字段，不是必须按顺序推进的审批流。`ongoing` 完整保留业务交接，不计算交付承诺、基线或项目延期风险；项目交期与单据截止日、排期紧急度与业务优先级各自独立。

| 方案 | 取舍 |
|---|---|
| **选用：薄编排 + 纯投影 + 分层预演** | §5 人工交接保留纯预检；I1 只对已审查的 Agent 写变体回滚运行以观测真实副作用；I3a 只临时改截止日并读原引擎。权限及落库仍由既有业务服务负责。 |
| 只做前端拼装／所有动作做纯预测 | 接入快，但容易复制守卫、遗漏真实通知；既有 Issue GET 还可能吸收快照写库。纯预检只用于语义明确的 §5 及不获准入沙盒的动作，不能冒充 I1 的真实副作用。 |
| 通用事务包裹／持久化四阶段工作流 | 任意执行器可提交、联网、派线程，SQL 回滚不兜底；持久化阶段引入第二状态源及并发恢复问题。均不采用。 |

新增 `backend/services/delivery_loop.py`（§§4.1、5–6）、`dry_run.py`、`ledger.py`、`delivery_sim.py`（§§4.2–4.5）及独立演示底座与 UI。保留 Issue、Comment、ActivityLog、AgentAudit、AgentAction、ScheduleRiskEvent、Notification 与 Outbox；**唯一迁移为向后兼容的 `0033` 新增 `delivery_ledger`**，不改核心表、不补造历史。账本不驱动业务状态。不代签、不推断审核通过、不授予成员、角色或 watcher 权限；§5 不新增 watcher，I1 不扩张真实路径原有的看单范围。PM 原协议、调度器与 Ops 保持边界。LLM 只做既有语义工作与 L0 标注，不进沙盒或决定权限、门禁及排期。仅用合成演示数据，不读、记录或提交秘密及真实企业数据。

### 基线证据与待补边界（静态）

| 基线已证实 | 本期设计补足 |
|---|---|
| [方案模块](../../backend/services/scheme.py#L40-L117) 按 profile 适用；方案说明、电气及工艺通过必需，涉及软件时还要指定软件负责人并由其签核；`submitted` 与 `locked` 不等价。已有发布稿时解锁、编辑、再发起才比较旧稿；实质变更或比对失败清票，`scheme_review` 留理由、`kind`、`changed`；[回到待评估／驳回的清空](../../backend/services/scheme.py#L187-L207) 不是 LLM 审查。 | 用安全投影披露缺签、锁与最近审查；不新增 LLM 调用或代签入口。 |
| [Issue PATCH](../../backend/routers/issues.py#L325-L345) 与 [update_issue](../../backend/services/issues.py#L551-L668) 负责写守卫；[approvals](../../backend/services/approvals.py#L81-L202) 内有会改 wait flag 的检查；PATCH 对 `software_pending` 特意提交。[Issue GET](../../backend/routers/issues.py#L295-L303) 也可能吸收快照并提交。 | GET 不委托详情端点；预检和新写入口提取共用纯判定，绝不复制上述隐式延迟入测行为。 |
| [Relay 客户端和协议](../../backend/services/software_jira.py#L71-L151) 只读；[吸收快照](../../backend/services/software_jira.py#L249-L297) 会加 watcher、改就绪、发通知及截止冲突；[调度入测](../../backend/services/software_jira.py#L429-L503) 直接以系统身份改状态，无用户工作流边和 RBAC 判定。 | 分开只读 fetch、纯模拟、受权落库；**禁止新 API 整体调用 `sync_snapshot`、`absorb_snapshot` 或调度入测路径**。 |
| [级联建议](../../backend/services/schedule_cascade.py#L290-L562) 对同项目开放工作单建图、隔离环并按工作日传播；[建议 GET](../../backend/routers/reports.py#L88-L101) 不写，`POST /schedule/analysis` 会同步风险事件；[发布基线](../../backend/routers/projects.py#L325-L368) 新建版本而非改快照。 | 第 4 阶段只切片读取、不登记风险、不自动改期；保留管理员确认及双版本检查。 |
| [Agent 审计服务](../../backend/services/agent.py#L129-L167) 记录及清理审计，[分诊](../../backend/services/agent.py#L752-L786) 与[草稿](../../backend/routers/agent.py#L468-L530) 不保证审计关联到落库单据；[确认路由](../../backend/routers/agent.py#L422-L465) 按卡片所有者执行冻结参数，[工具准备和执行](../../backend/services/agent_tools.py#L888-L954) 在确认重跑准备。 | 无可靠引用显示“未关联可核验证据”，不靠标题、先后时间或人名猜；新 API 不向 Agent 暴露无确认写工具。 |

## 2. 现状、目标架构与投影状态机

### 2.1 现状代码流（静态，不是运行轨迹）

下图限于旧 Agent 写卡及其事务边界。证据：[调度与提议](../../backend/services/agent_tools.py#L1217-L1261)、[准备／执行、提交](../../backend/services/agent_tools.py#L821-L954)、[确认路由](../../backend/routers/agent.py#L422-L465)、[会话事件](../../backend/db.py#L40-L63)、[Outbox 入队和认领](../../backend/services/outbox.py#L25-L53)。未显示的基线风险见 §§1、4.2。

```mermaid
flowchart LR
  old_ui["Agent 调用／本人确认"]
  old_propose["propose：prepare；提交待确认卡"]
  old_confirm["confirm：重新 prepare；执行并提交"]
  old_writer["业务 runner；可触发隐式分支"]
  old_db[("Mira DB：卡、Issue、审计／适用时 Outbox")]
  old_hook["Session after_commit：缓存失效／live 刷新"]
  old_worker["独立 Outbox worker"]
  old_ui -->|同步：工具调用| old_propose
  old_ui -->|同步：HTTP 确认| old_confirm
  old_propose -->|写 pending| old_db
  old_confirm --> old_writer
  old_writer -->|由执行路径提交| old_db
  old_propose -->|Session 提交事件| old_hook
  old_confirm -->|Session 提交事件| old_hook
  old_db -.->|只认领已提交队列| old_worker
```

### 2.2 目标架构与数据流（v2 提案，待 B/D 验证）

架构视图回答「哪些组件能写、谁拥有数据」。隔离沙盒只有临时数据库写，真实业务、账本和 Outbox 的提交权留在结算路径。影响域标注仍是人工重提方案时的辅助信息，不进入沙盒。复用边界见 §1，目标契约见 §§4.2–4.5。

```mermaid
flowchart LR
  front["Mira UI 与受权 Agent 工具"]
  gateway["API：身份、项目作用域与动作授权"]
  projector["交接／效能投影与只读验链"]
  sim["I1／I3a 隔离预演：只返回回执与预测"]
  settle["确认结算：重验指纹、确定性门禁"]
  semantic["I2-L0：现有方案比较，标注不减签"]
  upstream["软件 Jira／Mock：只读授权取样"]
  importer["Meta-DELIVER：受权导入 Git 交接事实"]
  business[("Mira DB：单据、卡、审计和 Outbox")]
  ledger[("I5：项目级追加账本")]
  front --> gateway
  gateway --> projector
  gateway --> sim
  gateway -->|上下文确认后| settle
  gateway -->|真实方案重提| semantic
  gateway -->|固定地址，只读 GET| upstream
  projector -->|只读| business
  projector -->|只读校验| ledger
  sim -->|临时 SQL，必回滚| business
  semantic -->|标注与原清票规则| settle
  settle -->|真实提交| business
  settle -->|同事务追加| ledger
  importer -->|独立授权，同项目链| ledger
```

### 2.3 目标数据流：从预演到留证

读者先看人如何作出决策，再从 §§4.2–5 查看事务边界与数据所有权。实线表示同步调用、用户决定或事务内写；虚线仅表示提交后异步投递。所有 v2 构件均为提案，*不是*对实现/运行安全的证明。计划依据见 [06 §§二、三](../../../06-Qoder多Agent开发计划.md#L50-L132)。

```mermaid
flowchart TB
  actor(["需求方／签核人／测试方／PM"])
  ui["UI：交接投影、确认回执、证据链卡"]
  relay["固定只读 Relay／回环 Mock"]
  source["Qoder 交接：已提交文档的原始字节"]
  subgraph mira["Mira 信任边界：按原角色授权"]
    read["纯读：四阶段／效能／证据查询"]
    auth{"校验认证、作用域、参数和原动作权限"}
    hard_fail["硬错误：无卡、无业务写"]
    relay_read["仅需要时：无写锁采样／最长 8 秒"]
    pure["§5 纯预检／不支持变体的纯提示"]
    subgraph sandbox["隔离沙盒：物理外事务 + SAVEPOINT；绝不提交"]
      preview["白名单 prepare + runner／I3a 改日后跑纯引擎"]
      delta["捕获字段与通知差异／反事实结果；回滚内外事务"]
    end
    receipt["回执／反事实输出；仅 Agent 提议可另存 owner 卡"]
    decide{"本人选择确认／拒绝；确认重查权限和指纹"}
    stale["409 world_state_drifted；重新预演"]
    real_tx["真实事务：既有业务守卫、实写或实际裁决"]
    meta["Meta-DELIVER 导入：验提交、文档哈希和测试事实"]
    state_db[("Mira DB：业务数据／卡与审计")]
    queue[("事务 Outbox")]
    chain[("delivery_ledger：项目序列、前哈希、条目哈希")]
    worker["独立 Outbox worker：投递、重试／死信"]
    live["应用提交后 SSE 发布：只通知真实业务变更"]
  end
  actor --> ui
  ui -->|同步 GET| read
  read -->|只读| state_db
  read -->|完整权限下读链／验链| chain
  ui -->|同步 POST| auth
  auth -->|401／403／404／422| hard_fail
  auth -->|已授权的关联读取| relay_read
  relay_read -->|GET| relay
  relay -->|规范化快照／失败| relay_read
  auth --> pure
  auth --> preview
  relay_read -->|输入，不落库| pure
  relay_read -->|注入，不外呼| preview
  preview --> delta
  delta -->|回滚完成后| receipt
  pure --> receipt
  receipt -->|仅已授权 Agent 卡：独立提议事务| state_db
  receipt --> ui
  ui -->|本人决定；实际确认也可先重采 Relay| decide
  decide -->|不匹配| stale
  stale --> ui
  decide -->|已授权的实际决定／通过门禁的业务动作| real_tx
  real_tx -->|同事务| state_db
  real_tx -->|仅实际应发通知才入队| queue
  real_tx -->|同事务追加产品证据| chain
  queue -.->|提交后才认领| worker
  real_tx -.->|真实提交后发送刷新信号| live
  source -->|人工运行合成演示导入| meta
  meta -->|项目锁下追加构建溯源| chain
```

### 2.4 四阶段状态机（沿用 v1 的目标）

**每个阶段都要重新投影**。决策按下表的首条匹配；非适用项目的 S4 使用独立展示枚举。`done` 不吸收后续事件，签核撤销、重新打开、软件状态与基线的变化均可逆转展示状态。并行复算，不要求先把其他三个阶段全部做完才计算风险。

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

- 新接口先认证启用用户。交接 Issue GET/POST 同时要求项目 `view` 与 `get_issue/check_issue`；有私有项目单据参与权但没有项目读权限时，仍可按原规则访问原单据，本面板返回 403（含项目风险信息）。项目指标与 I3a 只用 `get_project(..., need="view")` 后的可见样本；关联记录再检查同项目、单据可见性。I1 重查 owner 与动作级权限，I5 还需完整项目读资格，见 §§4.2–4.3。项目公开不是成员权限；参与人能看单不等于能读项目；项目归档可读、不可推进。[访问检查](../../backend/deps.py#L90-L156) 与 [权限服务](../../backend/services/permissions.py#L43-L95)。
- POST 催办复用评论的 `require_writable_issue`；转测/推进再检查 `forbidden_fields(...,{"status_id"})`、真实工作流与角色。转测角色采用 `may_enter_verification`：已指定测试人、profile 给 `tester_id` 的真实项目角色（电气默认 `tester`）、或 `admin`（含项目 lead / 系统管理员），不是凭名称判断。同步即使只会保存快照，也要求转测角色及可改状态的权限，禁止先部分写再报 403。不为自动就绪开通手填 `software_ready` 权限；权威 Relay 的受控写仅限该字段在 profile 适用且精确匹配，普通字段编辑仍守原校验。电气、工艺真实角色是 `electrical`、`process`；软件签核责任是 `software_owner_id`，不是新增 `software` 项目角色；PM 操作用 `admin` 而非新增 `pm`。[角色和字段规则](../../backend/services/permissions.py#L17-L35)、[验证及字段权限](../../backend/services/permissions.py#L133-L186)、[评论守卫](../../backend/routers/comments.py#L31-L39)。
- **新路径通知**：只选择仍启用、在同一项目有成员身份（含该项目 lead）、且单据可见并具备该事件所需职责的对象；按用户 ID 去重且去掉 actor，按既有偏好生成站内通知/Outbox。不从 Jira 人名授予权限、不新增 watcher、不复用评论默认自动订阅及泛通知。为 `add_comment`、`update_issue` 提取定向通知策略，默认旧调用行为不变；新动作禁用泛 watcher 广播、旧自动吸收和旧截止冲突通知副作用，保留原状态审计、SLA、既有工作流必要联动。站内通知不能发送给主动关闭该渠道者；邮件/Outbox 仅在渠道配置且目标符合偏好时入队，描述为“已入队”而非“已送达”（[通知](../../backend/services/issues.py#L171-L187)、[评论副作用](../../backend/services/issues.py#L944-L964)、[邮件生成](../../backend/services/reminders.py#L65-L89)）。

## 4. 冻结接口通用约定与交接投影

以下都是目标契约。JSON 中表列字段必出现，除标记 `?`（可省略的请求字段）外不靠缺键表示未知；`T|null` 表示必出现但可为空。空数组为 `[]`；时间 UTC RFC 3339，日期 `YYYY-MM-DD`；数值不返回 NaN。展示文本不是业务判据；原因用稳定代码。`{key}` 为项目或问题键，项目匹配 `^[A-Za-z][A-Za-z0-9]{1,9}$`（[现有建项校验](../../backend/schemas.py#L124)），问题由项目键、`-` 和不带前导零的正整数构成（总长不超过 32）；接受大小写并返回数据库规范键，不开放数字 ID 寻址；空白、不合规键/请求由路由返回 422；存在但无权不回显业务对象。新 Mira 接口（含受改造的 I1 卡片端点）响应 `Cache-Control: private, no-store`。错误为 `{ "detail":string, "code":string, "fields":string[], "result":AdvanceResult|null }`，非 §5 接口的 `result` 固定 `null`；仅 §5 已授权的真实业务 409 携带 `AdvanceResult`，上游失败、版本／指纹冲突、401/403/404/422 均为 `null`。路由内统一依赖/校验错误映射，不改其他 API 全局错误格式。500 用通用 `INTERNAL_ERROR`，不暴露异常和密钥。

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
| `SchemeReview` | `source: llm_compare\|workflow_reset`；`kind: wording\|scheme\|logic\|failed\|status_reset`；`changed: bool|null`（状态重置为 `null`）；`reason: string`（纯文本，上限 200 字符）；`at: datetime`；`affected_domains: Domain[]`、`interface_changes: string[]`（见 §4.4；旧/重置审计均可安全为空） |
| S3 `details` | `involves_software, software_ready: bool|null`；`software_jira_key: string|null`；`snapshot_status, snapshot_due_date, snapshot_fetched_at: string|null`（日期/时间按上文）；`snapshot_available: bool`（有无有效无错误快照）；`due_conflict: bool|null`（仅日期可比且开放涉软件时用 `due_conflict`；否则 `null`）；`test_status_id: int|null`；`missing_fields: string[]`；`legacy_wait: bool` |
| S4 `details` | `baseline_mode: locked\|shadow\|disabled`；`baseline_version: int|null`；`baseline_due, forecast_due: date|null`；`variance_workdays, target_impact_workdays, blocked_downstream_count, suggestion_count: int|null`；`is_delay_source: bool|null`。`ongoing` 为 `disabled` 且其余全 `null`。 |
| `HandoffEvent` | `source: activity\|agent`；`id: int`（以 `source:id` 作唯一键）；`at: datetime`；`kind: status_transition\|scheme_submit_or_unlock\|scheme_review\|scheme_vote\|software_ready\|gate_block\|signers_reminded\|software_sync\|status_advanced\|cascade_applied\|schedule_risk_decision\|ai_draft\|ai_triage`；`actor_name: string|null`；`code: string|null`；`message: string`（限定映射模板或已过滤的审查理由）；`from_status_id, to_status_id: int|null` |

`current_stage` 为顺序第一条 `applicable=true` 且不是 `done` 的阶段，`overall_status` 与该阶段一致；没有则 `null/done`。后续风险/阻塞仍显示，不被第一个阻塞遮住。责任：S1 `owner_role=null`、负责人名（没有则报告人）；S2 优先第一个缺签的角色，软件项用 `owner_role=null` ＋软件负责人名；电气/工艺候选不唯一则名字 `null`；无缺签时 `owner_role=null` ＋负责人；S3 欠软件证据时软件负责人，否则测试人，`owner_role` 为该 profile 唯一可核验的测试项目角色（否则 `null`）；S4 `admin` ＋项目 lead。跳过时两字段均 `null`。只显示本单人员或启用且同项目可见的候选；不表示授予权限。S2 可补充第二个“预检并推进”入口：在 `S` 且有可信锚点时使用同一 POST `advance_status`，并依 GET 的授权/结构化预检呈现门禁，不能用这个入口代替提交方案。

**最近 10 条事件**：先按白名单和可见性过滤，再跨源按 `created_at DESC, source ASC（activity 在前）, id DESC` 排序并截断；不用通用 `issue_detail` 历史。ActivityLog 只取 `issue_id` 精确相等的 `transition/status_id`、`updated` 的 `scheme_locked` / `scheme_review` / 三票 / `software_ready`、本契约 `delivery_handoff`、现有 `cascade_apply` / `schedule_risk_decision`。分别映射为上表事件；状态 ID 未可靠识别则为 `null`，不回显历史字符串。`ongoing` 不读出两个排期事件种类。AgentAudit 只纳入 kind `draft` / `triage` 且 `tool_calls` 有服务端写入的 `{ "name":"delivery_scope", "project_id":int, "issue_id":int }`、双引用同单且当前请求者就是 `user_id` 的记录，`ok=true` 才算 S1 已验证；没可靠 binding 便没有该证据。v1 不要求改造起草/分诊入口来生成这类记录。不解释 `exclude_key` 为主体，不用 `prompt`、`result` 或候选相似单作关联。审查取最近同单 `scheme_review`，只接收已知 `kind`/`changed` 或 `meta.reason=status_reset`；状态重置显示固定文案；其他理由以纯文本白名单过滤、截断并遮蔽敏感串，不安全则用对应 `kind` 的通用理由，不返回任何旧/新说明、LLM 原话或原 prompt。关联引用无效或不可见不输出；事件 ID 不跨接口提供寻址。

### 4.2 I1：副作用预演、回执与确认

#### 静态可行性与禁区

**结论：有条件可行，不可原样包住调用链。** `prepare(transition_issue)` 已可调用 `approvals.check_fields`，其中 `software_pending` 可先改 wait flag 再抛 409（[准备](../../backend/services/agent_tools.py#L889-L931)、[设标](../../backend/services/approvals.py#L103-L113)）；必须把准备与执行都纳入隔离的事务，而不是只回滚 runner。`propose` 本身提交 pending，`execute_action` 提交且覆盖 `result`，都不能进沙盒（[原路径](../../backend/services/agent_tools.py#L936-L954)、[失败时路由也会提交卡状态](../../backend/routers/agent.py#L439-L465)）。`apply_workflow` runner 确有 [内部提交](../../backend/services/agent_tools.py#L873-L888)；`apply_cascade` 调 `sync_risk_events`、实际写单及审计，且有 [末尾的 `db.commit()`](../../backend/services/schedule_cascade.py#L724-L833)。两者均禁止进入沙盒，分别只用静态草稿校验／只读 `preview_cascade`，不出可执行 I1 卡；走已有的人类工作流编辑或 PM 确认入口。`open_page` 是导航不是业务写，不进 I1；原导航确认行为不变。

`dry_run.py` 用独立显式注册表 `工具 → 参数 schema／纯授权 guard／受约束 prepare／业务 runner`，**不**接受任意 callable、模块路径、router、`run_tool`、其他 read handlers 或递归工具调用。准备与真实确认共用入口校验、字段解析和业务服务，不能同一人通过 Agent 获得原动作没有的权限。先认证启用 actor、解析同项目／可见目标，应用与原路由等价的 writable project/issue、字段/状态边的 actor 权限（含测试角色和负责人接受），再读业务门禁；无权、目标不存在、畸形参数分别 401/403/404/422，不探测业务缺项，不联网、不出卡。未知字段不静默丢弃，不信客户端的内部字段（[基线参数转换](../../backend/services/agent_tools.py#L246-L307) 会过滤方案字段、按名解析）。严格检查相关人员启用且资格符合基线、引用存在同项目并可见；用服务端唯一解析的 ID 固定目标及参数，不能确认时重新模糊按名/默认项目选目标。

| 注册名 | 允许的规范化变体与明确排除项 |
|---|---|
| `create_issue` | 仅明确项目（允许首次解析当前上下文并固化）及非层级的 `requirement/bug/task/story/epic`，严格 schema 的标题、描述、优先级、截止日、标签、负责人/测试人、软件范围/负责人/说明/关联键、验证方法/标准；仅模板默认状态。不接状态、父/史诗/冲刺、附件、导入、任意 extra 或权限开关。复用 [创建写入](../../backend/services/issues.py#L366-L491)，但必须可注入快照和隔绝 XP；`METROLOGY` 创建整类不准入，预览号用占位符，真实编号只在确认后返回。 |
| `update_issue` | 单一已可写 Issue；允许上述可编辑字段（不含类型和状态），现有字段/模板/RBAC 完整生效。不接 `test_passed`、审批变更、层级或冲刺联动、手填 `software_ready`/快照、方案票/说明/锁或 `scheme_action`。到期冲突、标签目录和通知等允许的派生效果必须实际收集；不能隔离时拒绝，不假装无变化。 |
| `transition_issue` | 仅单一现有状态边的服务端目标 ID，按原守卫允许可选 `reopen_reason`；无 `enforce=False`、`skip_approval_gate`、自动关子单、级联或跨单推进。将触发 `_start_parent` 的变体拒绝；未关闭子单仍按门禁拦截。排除 `METROLOGY` 状态变更（XP 会从 [写路径](../../backend/services/issues.py#L894-L907) 启线程发 [外部 POST](../../backend/services/metrology_xp.py#L37-L97)）。保留可观测的同单方案状态重置、软件/SLA 和审批清理；无 LLM。 |
| `assign_issue`／`add_comment` | 单一同项目可写 Issue，冻结启用人员 ID 或显式 `null`／非空纯文本评论（原 schema 上限）；指派仍查字段权限与模板。不接受附件或外部发送；评论和指派可能写 watcher、站内与邮件队列（[评论](../../backend/services/issues.py#L944-L964)、[通知](../../backend/services/issues.py#L171-L209)），先走原评论写授权与解析，不能安全展示且实际写会发给越域对象的变体拒绝。不用 §5 的催办策略假装旧工具通知；§5 才要求无新增 watcher、定向通知。 |

方案发起/解锁/人工签票仍走原人类路径；`update_issue` 的 `apply_action` 可调用 [LLM 比对](../../backend/services/scheme.py#L210-L236)，不是沙盒变体；已识别但不准入的合法意图只给纯预检提示 `PREVIEW_UNSUPPORTED`（工具安全错误，HTTP 等价 409），不发卡、不转用原 runner 直接写。隔离或运行保障失败为 `PREVIEW_UNSAFE`（HTTP 等价 503），不当作红卡。Agent `detail` 是本地序列化，**不是**会提交吸收的 [HTTP Issue GET](../../backend/routers/issues.py#L295-L303)；隔离路径不调用两者作为通用适配器。到期冲突 [remind_due_conflict](../../backend/services/software_jira.py#L362-L399) 也可改标志并发通知，不能因为关了 fetch 就忽略。

#### 事务与外部数据边界

1. `backend/services/dry_run.py` 从受控工厂取得独立连接/会话，不共享请求业务 Session、identity map 或 ORM 实例；在**物理**外层 root 事务后建 SAVEPOINT，SQLAlchemy/SQLite 若尚未发 `BEGIN` 显式发出，禁止首个 SAVEPOINT 成为实质事务。作用域绑定唯一连接与生命周期；仅协调器可开/撤销沙盒及受控内部 savepoint。禁止 runner 对 Session、Connection、DBAPI 任一级 `commit`／root `rollback`／`close`、事务 SQL/DDL、另取连接/Session 与全局写。守卫触发、未知错误、未证明 hook 可抑制或清理失败，均回滚并失效连接（必要时），不发卡、不执行，安全返回 `PREVIEW_UNSAFE`。不能以捕获异常后在同会话继续提交作为兜底。
2. 在同一作用域检查 `prepare`、runner 前后及 outbox/notification delta：flush 后按归属事务或记录器读取**回滚前**的新增行/有效收件人，排除已存在的去重行；预演业务失败可先 flush/改标志，仍统一回滚。`outbox_events`（`OutboxEvent`）的可认领索引、去重见[模型](../../backend/models/outbox.py#L12-L44)，[enqueue](../../backend/services/outbox.py#L25-L53) 去重会 `begin_nested`，内部成功 `RELEASE` 可能唤起 ORM `after_commit`。在**预演会话范围**抑制该回调的缓存失效与 `live.flush_queued`（[Session hooks](../../backend/db.py#L40-L63)），禁止即时通知/外部投递，或以同规则模拟记录器替代嵌套派发；清理 `session.info`、会话状态和所有 scope，即使异常也不污染下一次调用。不全局关 hooks；worker 在另一连接不可认领未提交行，单靠这一点不能挡 SSE/缓存。真实结算也只在外层持久提交后发布。事务内强制 `suspend_ledger()`，所有出口拒绝账本写；禁止线程、文件、业务网络、配置读取、LLM 调用。通知使用事先由边界注入的无秘密渠道能力与实际偏好／收件规则（[邮件](../../backend/services/reminders.py#L65-L89)）；不访问应用/配置，也不把邮箱、URL 或整条 payload 放回执。
3. 保存的是纯标量结果；无论成功、被堵或异常，先回滚 SAVEPOINT 再在 `finally` 回滚物理外事务，关闭隔离 Session，禁止随后提交它。定义 `Δ业务 = Δ日志 = Δ通知 = ΔOutbox = ΔLedger = 0`，并且无 `live/SSE`、缓存外部失效、调度/触发外呼；项目业务号 `issue_seq` 是可回滚的[行值](../../backend/services/issues.py#L213-L227)。若 runner flush 使用 PostgreSQL identity/sequence，`nextval` 可能留下技术 ID 空洞，**不是**零物理持久状态或连续主键保证；测试比对业务号和行/外部效果，不要求技术序列连续，不暴露临时 ID。纯 §5 dry run 与 I3a 不分配业务行 ID。Agent 提议只有在上述边界安全退出后，才用独立短事务保存一张本人卡（红卡也可）及至多一条提议审计；其元数据增量不算预演业务写，不写 `delivery_handoff` 或账本、不触发业务 SSE。重预演是新提议、不是实际拒绝。
4. **Relay 只读例外在事务外。** `create_issue` 有关联键、`update_issue` 改成非空键、或确认所依赖的测试/开发就绪快照，先完成硬校验再去固定的授权 Relay `GET` 采样（每次请求整体最长 8 秒，无锁、无重定向/重试；URL/鉴权不由请求或模型传入）。用注入客户端（[协议](../../backend/services/software_jira.py#L71-L151)），校验对象和非空状态，裁剪/规范化 `key/status/assignee/tester/due_date`，仅传数据及摘要入事务；清空关联键走受控纯清除。不得整体调有联网/吸收行为的 `sync_snapshot`（[创建跟随](../../backend/services/issues.py#L438-L445)、[更新跟随](../../backend/services/issues.py#L716-L719)、[吸收实现](../../backend/services/software_jira.py#L161-L188)）。若允许变体要演算吸收产生的派生字段/通知，需把对应逻辑拆成明确受控且与真实结算共享的适配器，不引入 watcher 权限或调度入测；不能对齐则 `PREVIEW_UNSUPPORTED`。业务依赖新样本且 Relay 不可用/拒绝/无效，预演无绿卡，按 §5.2 安全返回 502/503；确认也不得拿旧缓存升绿。开发完成/转测且需要软件就绪的变体，既要原有缓存证据和全部守卫成立，也要求活样本精确为「待上机验证」；活样本非就绪为稳定业务阻塞，不能借缓存 `software_ready=true` 放行。仅建单/改关联而不是推进的意图，可展示有效但未就绪的状态。只读抓取不自动改缓存、不补待填字段，相关内容一并绑定指纹。真实确认重新取样、重读关联键/缓存、在锁内比对摘要，防止迟回包；Relay 无分布式锁，证据只证明最后成功取样，无法覆盖取样后外部世界的变化，不能宣传强一致外部状态。

#### 数据契约与世界状态结算

`Receipt` 固定 JSON（展示字段不是权限依据）；`field_diffs` 只列 actor 可见的业务字段，按字段 code 排序，屏蔽原日志/方案/评论正文、临时 ID 与邮箱；有必要时只用安全摘要（内部摘要仍覆盖真实语义）。`planned_notifications` 由已核对的有效 delta 映射成 `in_app|email|wecom|webhook` 安全渠道别名；按渠道、接收目标（ID 仅内部）、事件种类排序去重；已知但不能披露的目标用不识别个人的计数文案，不暴露其可见性或地址。只有安全且完整呈现拟议变更的变体可放行。`gate_verdict.code` 使用 §3/§5.2 代码（或 `OK`），只映射已分类的业务门禁，如 `transition_gate/software_pending/approval_required/open_subtasks`，不能按“所有 409”发红卡；`missing_items` 只含已知字段键且去重排序，不传异常原文。业务阻塞为空字段 Diff/预计通知，不把回滚前的部分脏写伪装为允许效果。

| 字段 | JSON 类型与语义 |
|---|---|
| `simulated_at, fingerprint_version, world_fingerprint` | UTC datetime；固定 `"mira-world-v1"`；64 位小写 SHA-256 hex |
| `status, can_confirm` | `ready\|blocked`；bool；授权后门禁通过才是 `ready/true`，红卡 `blocked/false`。无回执/漂移/不可用为 UI 黄态，非可确认的第三业务状态。 |
| `field_diffs` | `[{field:string,label:string,old:JsonValue,new:JsonValue}]`；创建无 `old` 实物时为 `null`；不返回预演 Issue ID/真实候选号。 |
| `gate_verdict` | `{allowed:bool,code:string,reason:string,missing_items:string[]}`；对应本次拟执行的意图。 |
| `planned_notifications` | `[{recipient:string,channel:string,summary:string}]`；预计入队/站内，不代表送达。 |
| `schedule_impact` | `{work_mode:delivery\|ongoing,status:comparable\|not_applicable\|unavailable,target_before:date|null,target_after:date|null,slip_days:int|null,impacted_count:int|null}`；before/after 为**预测交付日**，非承诺目标，工作日差可正/负；影响数与比较维度见 §4.5（I1 统计可见预测日期有变化的单据，含存在的动作对象/新建占位）。阻塞或资料不足用 `unavailable`，非排期动作若基线可比而确无变化可以为 0。`ongoing` 为 `not_applicable`、其余全 `null`，不调基线／引擎。 |

示例：仅软件门禁未通过的合成 `ongoing` 卡（指纹是形状示例，不代表实算值）：

```json
{
  "simulated_at":"2026-12-02T06:13:00.000000Z",
  "fingerprint_version":"mira-world-v1",
  "world_fingerprint":"2d146c502d146c502d146c502d146c502d146c502d146c502d146c502d146c50",
  "status":"blocked","can_confirm":false,"field_diffs":[],
  "gate_verdict":{"allowed":false,"code":"SOFTWARE_NOT_READY","reason":"软件尚未到待上机验证","missing_items":["software_ready"]},
  "planned_notifications":[],
  "schedule_impact":{"work_mode":"ongoing","status":"not_applicable","target_before":null,"target_after":null,"slip_days":null,"impacted_count":null}
}
```

**规范字节**（I1/I5 共用 `mira-cjson-v1`）：递归只接受对象（唯一字符串键）、数组、布尔、`null`、跨端安全范围有符号整数 `[-9007199254740991,9007199254740991]`、合法 Unicode 标量字符串。对象键按 Unicode 码点序，数组按 schema（有序保留顺序，无序集合先去重/按稳定 ID 或枚举排序）；UTF-8 无 BOM、无空白分隔、整数十进制最短表示，无正号/负零。字符串用 `"` 包围；只转义 `"`、`\\` 和 U+0000–001F（统一 `\u00xx` 小写）；不转义 `/` 或其他字符，不做隐式 Unicode 正规化、大小写/空白折叠，仅各字段校验阶段的有意规范化。日期 ISO，时间统一 UTC `YYYY-MM-DDTHH:mm:ss.ffffffZ`；非整数业务数只能先用字段 schema 定义的十进制定标字符串（不近似截断、不接 NaN/∞）。缺失与显式 `null` 仅在 schema 定义同义时才折叠。更改规则需新版本；不拿任意 JSON dump 或 DB JSON 文本作字节真值。

`world_fingerprint = hex(SHA-256(UTF8("mira.world/v1") || 0x00 || CJSON(world)))`。`world` 为固定键对象，下列是内部材料（敏感值仅闭域参与摘要，不回传）：

| 固定键 | 必含资料 |
|---|---|
| `action`、`actor`、`target`、`args` | 工具/直达动作及其意图；已认证 actor ID；规范项目 ID/键/创建时间、既有 Issue ID/键/创建时间（创建时 Issue 身份为 `null`，另绑定类型、项目业务序号与参与创建的 rank/目录状态）；解析完的服务端有效参数／引用 ID、默认值。拒绝同摘要重放到不同主体、动作或目标。 |
| `issue` | 既有 Issue 的 `lock_version/status_id/软件范围、负责人、software_ready`、快照状态/关联与可比内容摘要、方案说明/已发布稿摘要、锁、三票及签人、测试/必填/审批条件、适用 wait/冲突标志与 guard/写入所读的字段；创建为 `null`。 |
| `relay`、`planning` | Relay 按用途绑定本地/采样键、规范 payload 摘要及适用错误/可用性码，未依赖为 `null`；纯拉取时间不是可比内容，用于新鲜度/迟回包检查需绑定有效状态。`planning` 包含模式及 delivery 可见图中参与计算的开放单、状态/锁/计划日期、blocks 边/lag、日历/目标日、基线版本/参与内容、引擎 SLA/改期历史输入；ongoing 不访问任何基线/排期表，排期材料 `null`。 |
| `policy`、`audience`、`rule_time` | 行为版本、模式/归档、有效工作流/状态/模板版本与必填规则、角色/可见性、启用用户和解析依赖、适用父子/审批记录与去重输入；有效通知对象/偏好/投递能力/去重条件；规则 UTC 日与冷却、lookback、SLA 等真实影响判定的时间桶/状态。 |

预演在一致读域内重查 actor 及样本作用域，转为副作用前先收集 `world`（在任何可能设 flag 的 prepare 之前）。一次尝试固定注入 UTC 评估时钟，before/after 共用同一时刻与日历；真正确认用新的评估时刻计算可比规则态，跨日和任何影响语义的时间阈值都导致漂移；显示时间与真实 `created_at`／生成 ID 等不参与效果比较。确认同事务用共享 runner、同次时钟、注入样本重算受权效果，比较内部规范效果摘要（字段/业务裁决/有效收件与排期，不比较标签/文案/临时 ID），结果不符也回滚为 409 `world_state_drifted`，不是“发现不同也提交”。未能覆盖的可变依赖不得出绿。

**本地并发门**：预采网络不持锁。随后真实确认锁 pending 卡和项目，重载有效主体及所依赖本地数据，验指纹、运行及提交均在同一事务。PostgreSQL 先按固定顺序取项目写序列化锁并要求所支持的相关本地 writer 共用该锁（工作流/成员/基线/图插入等包括幻读），已有单走共享版本条件写和需要时行锁、权限/收件等跨项目依赖取相应锁或共享版本栅栏；用可串行化事务并将序列化失败、并发条件更新失败映射为刷新，不自动重放用户确认。SQLite 以实际 `BEGIN IMMEDIATE` 的短写事务覆盖重读至提交，不假定 `FOR UPDATE` 生效。仅锁 AgentAction、或事先重算再解锁写入、或只查 `Issue.lock_version` 均不足。B 必须清点旧 PATCH/GET 吸收、scheduler、成员/模板、级联等竞争写者及约束；未参与同一防护且能影响结果的变体在阶段 2 不开放可确认，不能宣称现状已有该锁协定。并发写失败回滚全部，不与真正已结算的拒绝混算；指纹一致仅对受保护的本地窗口与外部最终采样成立。

#### Agent wire 与留痕基数

- 在旧提议路径处理合法 intent（保留 `pending_action_id/summary/note`，不得给 LLM 传回执或整张卡）。Owner 的 `GET /api/agent/actions?state=pending|done|rejected|failed` 返回 `{actions:Card[]}`；`Card={id:int,tool:string,args:object,summary:string,status:pending|done|rejected|failed,result:object|null,created_at:datetime,receipt:Receipt|null}`（在[原投影](../../backend/routers/agent.py#L145-L154) 上增量）。只在重新核对该项目、目标/产出及回执可见权限后输出安全投影，撤权不返回敏感历史卡。`AgentAction.result["receipt"]` 存不可改回执，内部效果摘要和作用域与真实写结果合并保留；对外 `args` 仅公开展示白名单（例如规范目标键），`result` 只取受权真实输出或已分类的安全错误；不直接序列化内部字典、快照、摘要或消息。non-owner 不可借卡 ID 发现对象。旧导航卡仅有原有的安全导航参数和 `receipt:null`。
- `POST /api/agent/actions/{id}/confirm` 和 `/reject` 无 body 或 `{}`，其他字段 422；不许提交参数、指纹或改 actor。200 分别保留 `{action,result}`／`{action}`（`result` 只读真实输出）。同一 confirmed 卡重复 confirm 返回已提交结果，不重跑；重复 reject 返回当前拒绝，反向操作或不可重放的终态 409 `action_already_decided`。硬错误见 §4；owner 缺失 404。新写卡缺有效回执（旧卡/未知版本）返回 409 `receipt_required`，不得静默执行。`world_state_drifted`（409）／Relay 失败不改卡、不记裁决；不返回新的世界数据，无自动升级红为绿。确认触发的赤红卡，先重新授权和对账，若仍是同一业务阻塞，则 409 `gate_blocked`（`fields` 仅允许业务字段），落一次权威拒绝结算并终结为 `failed`，不运行写动作、不写 wait flag。红卡可由 owner 显式拒绝；撤权时无项目裁决（不可再展示回执）。
- `POST /api/agent/actions/{id}/repreview` 无 body 或 `{}`；限 owner 的 pending 或因 `gate_blocked` 终结的合法卡，复用固化目标实例与 intent、重新授权/验证，不接受改参数，不因旧键或旧 ID 重用而继承确认。200 `{action}` 返回新 ID、新回执；同一个旧卡并发重试仅创建一张替代卡，前驱待办标 `failed`、内部 `superseded`，保留回执但绝不追加拒绝账本。无可信目标的旧卡、未获准变体只能由操作者重新发起，不能拿另一张卡的回执。Agent 卡会重查而非以定时器保证新鲜，不设单独 TTL。
- 一张合法 Agent 提议＝一张本人卡、零 ledger；一次真实终结＝至多一条实际裁决（成功 `agent_confirmed`／主动 `agent_rejected`／权威 `gate_denied` 其一），同事务可另加有对应实写的产品事件（§4.3）。原生人类 §5 预检无 AgentAction 或账本；真实受权决定同样可留证，但不虚造 Agent 提议。重试、漂移、越权、网络失败、回滚及非权威预览不算裁决。所有权不是业务授权，读取/裁决均重查。

### 4.3 I5：交付证据链与 Meta-DELIVER

**迁移和写入**：`backend/migrations/versions/0033_delivery_ledger.py`（`revision="0033"`, `down_revision="0032"`）只新增 `backend/models/ledger.py` 的独立表 `delivery_ledger` 及其约束/索引，SQLite/PostgreSQL 均可升级；无历史补录、不改旧表、不以 ledger 接管 ActivityLog 或锁版本。列：`id` 内部整型主键（不对外），`project_id`、`project_created_at`（UTC，复用 [Project 创建时间](../../backend/models/project.py#L28-L48)）为项目实例身份，`project_key` 为当时的规范键，`seq` 为正整数（唯一 `(project_id,project_created_at,seq)`，同时支持按序扫描），`issue_key` 可空、`event_type` 枚举字符串、`actor_name` 安全名称（可空表示实际系统操作者）、`payload_json` 非空 JSON（只存白名单，CJSON 字节数上限 8 KiB）、`prev_hash` 与 `entry_hash` 非空 64 位小写 hex、`created_at` 非空 UTC（微秒精度，SQLite 保存转换后 UTC，读取再按规范复原）。项目实例字段为历史绑定而非外键，不级联删除或阻止原项目删除。按当前授权项目的 ID 与创建时间共同查分区；项目名/键变更不重写旧条目，重建项目不串旧链（含 SQLite 重用数字 ID），不开放访问孤立分区的接口。运行时无 update/delete API。

`ledger.append` 只参与调用者的真实写事务，不自行提交。在业务和证据读写前按 §4.2 的锁顺序（项目锁先于业务行；Agent 确认先锁卡再锁项目，其他路径不得取相反顺序）取 PostgreSQL 项目行 `FOR UPDATE`（可复用 [lock_project](../../backend/services/concurrency.py#L46)）、SQLite `BEGIN IMMEDIATE`；持锁读取当前末项，为同一事务的多事件逐次分配连续 `seq`，冲突/锁失败回滚整个业务与证据，不允许先落业务再补记。提交者释锁后 worker 才见 Outbox；PM `apply_cascade` 账本要接在现有提交**前**，不在路由事后补写；`apply_workflow` 不加入 I1。真实事务因门禁无业务写时，可在已授权且权威复核之后仅提交实际裁决/元数据，使用同一项目序列化策略而不把失败前的脏 ORM 提交。所有预演上下文硬禁 `append`；若不慎调用即隔离失败，不静默伪造链成功。

**事件词表**（所有 payload 固定 `kind:product|build`，按下表；额外内容拒绝；所有 issue 关联事实都必须有 `issue_key`，仅真实项目级事件或尚未创建/拒绝创建时可 `null`）：

| `event_type` | 非空业务字段与基数 |
|---|---|
| `agent_confirmed`、`agent_rejected`、`gate_denied` | `kind=product`，`action:string`、`outcome:confirmed\|rejected\|denied`、`code:string`、`action_id:int|null`（直接人类拒绝结算无卡）、`receipt_digest:hex|null`（若有回执，仅规范安全回执的摘要）；不保存原卡/参数。按 §4.2 的实际终态去重；§5 真实门禁按 §5.1 审计去重，partial 门禁仍记录实际结算。 |
| `handoff_advanced`、`software_snapshot_synced` | `kind=product`，`action:string`、`outcome:applied\|partial`、`issue_version:int`；推进还含 `from_status_id/to_status_id:int|null`（催办确实产生新通知记 `action=remind_missing_signers`，两值均 `null`），同步还含 `snapshot_digest:hex` 与 `ready:bool|null`；每单每实际效果一条，纯 no-op 不追加。受权同步并转测可各一条；不为 Relay GET 写账。 |
| `scheme_reviewed` | `kind=product`，`review_kind:wording\|scheme\|logic\|failed`、`changed:bool`、`affected_domains:Domain[]`，取实际审查审计结果，状态重置不冒充 LLM。 |
| `cascade_applied` | `kind=product`，`batch_id:string`、`baseline_version:int|null`、`due_date:date|null`、`priority:string|null`（未改的字段填 `null`）；按实际成功的单据各一条，项目/过期/跳过结果不单独造已改记录。 |
| `meta_agent_handoff` | `kind=build`；项目级，规范元数据见下，不是业务裁决。 |

运行时白名单只含稳定 reason code、枚举、最小 ID/日期/摘要及脱敏名称；无原始方案、响应、收件地址、日志、模型/企业数据或凭据。技术错误、认证失败、报告读取不记作交付审计。I1 一次成功的实际确认已经代表放行，不再为同次确认多加一条单独“门禁通过”；§5 已提交的非 Agent 成功由真实业务事件携带裁决结果。连续/并发确认和拒绝只能在 pending 得一次决定。追加内容不从卡片旧 owner 的敏感文本派生。

**唯一哈希规则**：每个项目 genesis `prev_hash` 为 64 个 ASCII `0`；第 `n` 条前哈希是本分区第 `n−1` 条的 `entry_hash`。`canonical_payload = UTF8("mira.ledger/v1") || 0x00 || CJSON({seq,project_id,project_created_at,project_key,issue_key,event_type,actor_name,payload_json,created_at})`（精确键集合，空值显式，编码见 §4.2）；`entry_hash = hex(SHA-256(hex_decode(prev_hash) || canonical_payload))`，即固定 32 字节前哈希拼接规范载荷，不拼接两个可变长文本、不哈希 DB 的 JSON 字符串；`id` 与哈希列不在载荷里，`prev_hash` 已单独进入哈希，`seq`、分区、事件名、时间及 actor 不可从验证中漏掉。所有列的类型/边界先验证，异常按稳定 reason 报错；不同 DB round-trip 与独立字节测试向量必须一致。

**接口**：两个 GET 共用 §4 错误格式和 no-store。先要求认证启用、项目 `view` 且是原有项目管理员或系统管理员；按 [现有访问规则](../../backend/deps.py#L97-L126) 确保该角色可完整查看整个分区（若部署有更严的单据/历史 ACL，不能证明整链可读则 403 `LEDGER_SCOPE_FORBIDDEN`，不以逐行过滤后的小链冒充校验）。允许授权读归档链；404 `PROJECT_NOT_FOUND`；参数非法 422；不暴露原卡。响应 `head_hash` 空链为 genesis。

- `GET /api/projects/{key}/ledger?limit=50&cursor=<opaque>`：`limit` 整数 1–100、默认 50、cursor 首次省略；200 `{project_key:string,snapshot:{head_seq:int,head_hash:hex},entries:LedgerEntry[],next_cursor:string|null}`，`LedgerEntry={seq,project_key,issue_key,event_type,actor_name,payload_json,prev_hash,entry_hash,created_at}`；按 `seq DESC` 游标翻页。cursor 服务端认证并绑定 actor、项目实例、首次 head 和 last_seq；每页重授权，只返回 `seq<=head_seq`，若边界 head 缺失/哈希变更则 409 `LEDGER_SNAPSHOT_CHANGED`。新追加不移动旧页的快照上界。产品／Meta 筛选是展示分组，不改变验证范围；列表不宣称已校验。
- `GET /api/projects/{key}/ledger/verify` 无 query/body；200 `{valid:bool,total:int,head_hash:hex|null,head_seq:int,broken_seq:int|null,broken_reason:string|null}`，`total` 为该一致读快照包含的行数，`head_seq/head_hash` 为观察到的末项（即使未验证通过；末项哈希不合规范时为 `null`）。按项目实例分区的 `seq` 升序分批流式扫描，PostgreSQL 同一个只读 `REPEATABLE READ` 快照，SQLite 显式读事务；O(n) 时间、O(批及单条限额) 内存，不做逐行授权查询、分页也不作为完整性捷径。首次异常报告序号：缺号或顺序错误报预期序号 `SEQ_GAP`，格式/未知事件/载荷错误报当前序号 `INVALID_ENTRY`，前哈希不连 `PREV_HASH_MISMATCH`，重算不符 `ENTRY_HASH_MISMATCH`；正常时两 broken 字段 `null`、空链 `total=head_seq=0`。计数、首断点与末端同快照；超资源预算返回 503 `LEDGER_VERIFY_UNAVAILABLE`，不以部分扫描响应 `valid=true`，长链不载入内存。鉴权与快照读无法建立时失败关闭。

**诚实边界**：可察觉链内单行篡改、断序或链接不符；不是物理不可改、第三方签名或作者身份证明。没有独立可信的旧 head/锚点时，尾删除（乃至整链删除）、重锚后的前缀截断，或有权重算整链的修改者无法由此单独检出。初始空链可校验但不作为有交付证据。SQL 改行演示只能在隔离合成库，以测试夹具修改被哈希字段、不重算 hash，验证红灯精确断点；不接企业数据。

**Meta-DELIVER**：`scripts/demo/record_meta_handoff.py` 仅显式一次性合成项目、受权操作员、无网络。输入为信任的竞赛 ref、固定路径/角色的四个交付 commit 及经交付文档可核查的测试事实；校验完整 commit 对象 ID、均从 `baseline-pre-comp` 派生、在指定竞赛 ref 上可达且按 A→B→C→D 祖先有序；A 必为有效 1B 文档提交且保留 `2cbe741` 为祖先，不拿 1A 或输入计划代替。读取 `<commit>:<允许的路径>` 的 Git blob **准确原始字节**（不取工作树、染色 diff、换行转换或重新序列化），SHA-256 后记录 `payload_json={kind:"build",phase:"1B"|"2"|"3"|"4",role:"A"|"B"|"C"|"D",path:string,commit_sha:string,upstream_commit_sha:string,document_sha256:hex,upstream_document_sha256:hex|null,test_facts:[{check:string,status:"passed"|"failed"|"not_run",summary:string}]}`。`path` 固定为 `mira-bundle/MET_Jira/docs/deliver/01–04` 的对应真实文件名；A 上游 commit 为 `2cbe741`、上游 hash 为其同路径 blob，其他为上一阶段的交付 commit/blob。`test_facts` 按 `check` 去重排序，短纯文本可核查、不含原始日志，未执行只能记 `not_run`，A 记录静态核对、不冒充运行测试。四条按顺序在同一项目锁和短事务下导入；同 `(project_id,project_created_at,phase,role,commit_sha,path)` 且规范 payload 相同的重跑不追加，有同键不同事实或无法核查来源则整批失败。D 先提交记录已知测试事实的 `04`，再导入与验证并把观察结果用于现场／独立后续记录；不得要求被哈希的同一 Git blob 内事先包含自身的导入结果或 ledger-derived SHA，构建出处与运行时产品事件管理分开。

### 4.4 I2-L0：跨专业影响域契约

`backend/services/scheme.py` 的 `SchemeReview` 扩展 `affected_domains:tuple[Domain,...]`、`interface_changes:tuple[str,...]`，wire 和审计为数组。`Domain` 固定枚举及序：`electrical`（电气）、`process`（工艺）、`software`（软件）；严格比对，去重并按该序输出。接口要点最多 5 条，每条最多 120 个 Unicode 字符；去空白、按原证据出现顺序去重，只允许普通文本（拒绝控制字符、链接、HTML/Markdown 指令或敏感串），不回显旧/新方案原文、提示和模型输出。输入输出绑定同一经过授权的【上次已发布稿、当前修改稿】比较，摘要须指向两稿可验证的接口事实（步骤/参数/责任/验收变化），不能用评论或标题猜测。旧 audit 缺字段、重置审计或未知格式时，安全输出 `[]/[]`，UI 不伪称“无影响”。

复用 [实际比较](../../backend/services/scheme.py#L210-L258) 及 [重新发起路径](../../backend/services/scheme.py#L293-L331)，只有已发布稿存在且内容变化才比对。首发/相同稿不发明专业影响；可信 `wording` 指模型判为 `wording` 且新旧文本去除首尾空白后仅在句末标点（。！？）上有差异，此时保持原票、标注为空；其余任何文本差异（含错别字、同义改写）一律按实质变更清空三方签核；`scheme/logic` 一律实质变更。严格验 `changed:bool` 与 `kind` 一致；缺失、矛盾（如自称仅措辞但同时抽取出实质接口变化）、无法证明仅措辞或 LLM 不可用 → `failed, changed=true` 全域，接口要点空。语义已经确认实质变更但专业标注空、未知枚举、无事实或格式错误，保持实质判定，标注降级全域/空要点；标注自身绝不能把 `scheme/logic/failed` 变成 `wording` 或从三方清票减为子集。LLM 没有必要时不调用；其不可用不打开门禁。

重签一律调用 [原 `_clear_votes`](../../backend/services/scheme.py#L160-L173) 清三票及签名，即使 `affected_domains` 只含一个领域。不涉软件时仍**不要求**软件票或软件负责人，仍以原 [votes_satisfied](../../backend/services/scheme.py#L91-L117) 和工作流门禁为准；不能把全部影响域等同于新增签约人。`status_reset` 原语义保留。受权真实 `scheme_review` 审计 `meta` 新增两数组，§4.1 投影消费同次最近审查；站内/邮件通知沿用原接收范围与偏好，在真实重签文本高亮重点域（安全要点按既有渠道做纯文案摘要），不将非重点领域从应重签名单移除。无新签核入口，不在预演运行模型。

### 4.5 I3a：反事实交期沙盘

`POST /api/projects/{key}/simulate-schedule` 与仅加到 `READ_HANDLERS` 的 Agent `simulate_schedule` 共用 `backend/services/delivery_sim.py`（[原 Agent 只读分流](../../backend/services/agent_tools.py#L1217-L1256)）；工具必须有明确 `project` 或经现有受权上下文获得项目，项目名不得因无效输入悄悄回退。严格 body：`{issue_key?:string,software_jira_key?:string,shift_days?:int,new_due_date?:date}`，**两组各选一且不可 `null`**，未知字段 422。`issue_key` 按 §4；软件键去两端空白、大写，形如 `^[A-Z][A-Z0-9]{1,15}-[1-9][0-9]{0,11}$`；在本项目可见、授权单据的关联键中精确匹配，不按 Jira 远端结果或名字猜测。`shift_days` 为非零 `[-366,366]` 的**自然日**偏移（负数提前），`new_due_date` 为严格 ISO 日；两者计算出的新日期均不得早于该次 UTC 规则日、不得距旧截止超过 366 自然日；不把周末输入自动挪到工作日（引擎传播按项目工作日）。日期相同可返回合法 0 差；缺本单当前截止时不从基线补日期。

白名单范围为项目有 `view` 且目标有 `check_issue`；候选先按当前 actor 可见过滤，零匹配同 404 不泄漏不可见记录，多可见匹配 409 `SIMULATION_AMBIGUOUS` 不自动选；选择解析后授权 `ongoing` 返回 `not_applicable`，**不读基线、风险或图，不开沙盒、不校验是否符合交付样本**。`delivery` 仅允许原引擎纳入的开放非史诗单，已结束/其他不可模拟 409 `SIMULATION_UNSUPPORTED`；无 `due_date` 409 `SIMULATION_DUE_REQUIRED`，目标处于环内 409 `SIMULATION_CYCLE`；日期/类型/超界 422 `INVALID_REQUEST`；有画图但算不到项目预测收口日，保留 `null`，不报假 0。项目过大、日历异常或安全隔离无法建立 503 `SIMULATION_UNAVAILABLE`，无近似结果冒充完整分析。工具安全错误与 HTTP `{detail,code,fields,result:null}` 同义，结果不建 AgentAction，不赋写权限。

同一一致读域内，把 **actor 可见的开放单与双端可见的 blocks 边**作为引擎输入（基线的原始 `_open_issues` 是项目全量，[源码](../../backend/services/schedule_cascade.py#L44-L69)，不能事后滤结果仍泄漏隐含路径）；相关基线行亦仅按输入 ID 取用，项目承诺目标仅用于对比。范围固定为 `visible_project_graph` 而非全项目保证。用同一次冻结规则日/UTC 时钟和原日历，先取 [原 `suggest_cascade` 的](../../backend/services/schedule_cascade.py#L318-L485) per-node 预测及项目 forecast，再在 I1 回滚沙盒仅临时偏移选中单据 `due_date`（必要 flush 仅该字段），用同一纯引擎再次算、截取结果、回滚内外层；不通过 `update_issue` 写审计、不合成延期日志、不 `sync_risk_events`，不改基线 head、锁版、优先级、不调真实 Relay／写工具、Outbox 或账本。原引擎影子基线用当前计划作参照（临时偏移可能改变其参照），如实标 `shadow`；不能将简单日期加法或建议表行数当引擎输出。历史逾期仍使用原引擎的今日下限、循环隔离、SLA 与既有回看窗口；图另有环/缺日期输出提示，不把不完整的 0 当无风险。B 为 I1/I3a 提取同源可见图及 per-node 只读结果、时钟注入，不能重写既有 `/schedule/cascade` 输出契约。

200 `SimulationResult` 精确字段：`{project_key:string,issue_key:string,work_mode:delivery|ongoing,status:simulated|not_applicable,scope:"visible_project_graph",as_of:datetime,baseline_mode:locked|shadow|disabled,baseline_version:int|null,project_target_date:date|null,due_before:date|null,due_after:date|null,target_before:date|null,target_after:date|null,delta_days:int|null,impacted_issues:Impact[],priority_options:Option[],warning_codes:string[]}`。`ongoing` 用 `not_applicable/disabled`，所有日期、基线版、差值 `null`，数组空，只有已授权对象标识。`target_before/after` 是引擎两次的 `forecast_target_date`，**不**改 `project_target_date`（引擎采用已发布 target，否则当前承诺）；`delta_days` 及 I1 `slip_days` 为两预测收口日之间的有符号工作日距离（[同一引擎日历](../../backend/services/schedule_cascade.py#L119-L174)），未知为 `null`。`Impact={issue_key:string,forecast_before:date|null,forecast_after:date|null,delta_days:int|null}`，只列在可见非环图从选中单据可达、两次预测确实不同的去重下游，不含输入单，据规范 key 升序。`Option={issue_key:string,reason_code:"CRITICAL_PREDECESSOR"|"SHIFT_SOURCE"}`，从后移下游的实际约束前置（来自后态引擎）与选中延误源中，筛可见可分析对象，按引擎紧急度降序、深度降序、key 升序，最多 3 条仅提示人工复核；无后移/可靠证据则 `[]`。`warning_codes` 固定序去重：`SHADOW_BASELINE`、`GRAPH_HAS_CYCLES`、`MISSING_PLAN_DATES`、`FORECAST_UNAVAILABLE`；作用域标签始终在，不披露隐藏结点存在或数量。结果不含 `analysis_token`、审批凭据或自动应用选项；确需改期仍走既有 PM 确认及双版本保护。

## 5. `POST /api/issues/{key}/delivery-loop/advance`

### 5.1 请求、响应与动作边界

严格 JSON：`{"action":"remind_missing_signers"|"sync_software_and_handoff"|"advance_status", "dry_run":bool, "expected_version"?:int, "receipt_token"?:string}`。`action`、`dry_run` 必填；`expected_version` 若提供必须为正整数（不接受 `null`）；两字段 body 仍可做 dry run。`receipt_token` 只准真实提交携带（非空、最大 2048 字符），UI 真实提交同时传预检 `issue_version`。老式无令牌真实提交 fail-closed `409 receipt_required`；真实提交至多推进一步。不支持传角色、接收人、Relay URL、Agent 卡 ID/参数、绕过门禁开关或用 I3a 的结果当令牌。

| `AdvanceResult` 字段 | 语义 |
|---|---|
| `action, dry_run, issue_version` | 回显动作；`bool`；当前单据 `int`（真实改变后为提交的版本） |
| `outcome`、`blocked` | `preview\|applied\|partial\|blocked\|noop`；`blocked:bool` 指**请求的完整交接**仍有业务阻塞（包括 preview/partial）；`partial` 只用于真实同步已改快照/就绪但没转测；`preview` 无实际变更。 |
| `reasons: Reason[]` | 主要原因在首位，去重；业务原因遵循第 3 节顺序，`noop` 可返回 `ALREADY_COMPLETE` / `REMINDER_DEDUPED`；成功空数组。 |
| `from_status_id, target_status_id, resulting_status_id: int|null` | 实际起点、计算的目标、现存结果；无适用目标为 `null`，预检/部分同步不把建议目标当实际结果。`from_status_id` 与 `resulting_status_id` 在存在有效当前状态时均非空。 |
| `effects: { snapshot_saved:bool, software_ready_changed:bool, status_changed:bool, comment_id:int|null, notified_user_ids:int[], outbox_enqueued:bool }` | 只报告已提交效果；`notified_user_ids` 仅站内通知实际写入的启用用户 ID，按 ID 升序；`outbox_enqueued` 不是送达（若无配置/偏好为 `false`）。预检、no-op 与无业务变更的 409 均全空。 |
| `preview: { relay_status:string|null, would_save_snapshot:bool, would_set_software_ready:bool, would_transition:bool, reminder_recipient_count:int }\|null` | 原 v1 纯预检字段，只有 dry run 非空；接收人为预计站内通知数，不返回收件人标识，不合成已写的投影。 |
| `receipt:Receipt\|null`，`preview_intent: full\|sync_only\|none\|null`，`receipt_token:string|null` | 仅 dry run 有 Receipt 与意图；按 §4.2 投影同义字段，不进 I1 runner；通知只披露按渠道聚合计数（`recipient` 用计数文案）。意图为无阻塞的原动作 `full`、可安全部分同步 `sync_only` 或 `none`；已判定的红门禁可带只允许复核拒绝的 token，不是执行凭据；no-op 或技术失败无 token。 |
| `delivery_loop: DeliveryLoop` | 预检时真实本地数据；真实动作返回提交后重新授权读取的投影；已授权业务失败 409 一并返回刷新视图。 |

| 动作 | 精确行为 |
|---|---|
| `remind_missing_signers` | 只对处于 `S`、已发起且锁定的适用方案提醒；未提交/已解锁报相应方案原因。签核齐 `noop/ALREADY_COMPLETE`。仅向缺票的 `electrical`/`process` 同项目职能成员或已指定且合格的软件负责人发送；无合格站内接收人 `NO_ELIGIBLE_SIGNERS`（即使还有缺签也不凭空造人）。写一条结构化评论（单号、缺签职责、仅合格人的 `@username`、下一步）和对应站内通知、审计；不投票、不广播。按单据、方案提交轮次（最近一次有效锁定事件 ID，无 ID 则使用稳定的当前发布稿指纹，只存不含正文的服务端派生摘要）、未签职责和接收用户逐人去重；另设同单同用户 24 小时冷却，防止反复重提。并发时在单据锁内先查已成功投递记录；全重复 `noop/REMINDER_DEDUPED` 且不再记一笔。一个人兼任两角色只提醒一次。 |
| `sync_software_and_handoff` | 仅开放且涉软件、有 `C/T` 有效锚点、处 `D/C`、有单号、满足转测 actor 权限的单据；本轮已转测且有权限则 `noop`，不再拉取。使用注入的 `SoftwareJiraClient.fetch` 仅 GET；返回成功时标准化、只写当前单，不改关联键、测试人、截止日、基线、优先级。只有去空白精确等于 `待上机验证` 才可自动标记适用的 `software_ready=true`，不因非就绪快照主动清除已有手填标记，但非就绪快照自身仍阻挡本接口转测。仅 `C → T` 可转测；`D` 即使软件已就绪，也只允许同步并提示先经现有流程标记开发完成。测试资料读 `test_entry_gaps` 与模板门禁；证据不齐不降级为系统入测。截止冲突只作为单据提示（两模式均可），不自动推迟 Mira 截止日期、发截止冲突邮件或制造项目风险事件。演示级联用经授权的 Mira 计划变更触发，不把 Mock 改日等同于 Mira 基线偏差。 |
| `advance_status` | 在 `S` 仅可 `S → D`，在 `C` 仅可 `C → T`（涉软件时必须有已缓存的有效就绪证据及既有硬门禁，当前入口不拉 Relay）；在 `D` 无下一跳由本动作负责，返回 `noop/ALREADY_COMPLETE`（研发入口已经到达，不宣称开发完成）；在已证转测的状态也为 `noop/ALREADY_COMPLETE`。其他状态 `NO_SUPPORTED_TRANSITION`；已到锚点不能被重复请求重写，进到下一锚点须新的意图和预检。未配置所需显式边 `FLOW_UNSUPPORTED`，绝不改用管理员绕过或选其他边。 |

**预检与原子性**

1. 先查认证、作用域、归档、动作权限，再做业务校验和可选 Relay fetch；`GET` 永不外呼。`dry_run=true` 只有合格同步动作可做一次只读 Relay GET（§4.2 整体 8 秒且无写锁），其余只查本库。**这里沿用 v1 纯预检**，用无副作用模型计算拟议字段、通知与可见排期叠加下的回执，不变更 ORM、不 flush、不写审计/锁/队列或调用 LLM；与 I1 的受限 Agent 沙盒不同。将 [check_fields](../../backend/services/approvals.py#L162-L202)／[update_issue 守卫](../../backend/services/issues.py#L582-L668) 中可复用逻辑提为纯判断；旧 PATCH 的 `software_pending` 设标/提交不进入纯函数。任何 `enforce=False`、跳审批/测试权限、自动创建审批、直接写 `status_id` 都不允许。纯预检不能安全算清某变体则不得提供令牌。
2. 真实同步先在无写锁时取外部快照，进事务重新载入有效用户、项目模式/归档、成员权限、Issue、关联键和工作流配置；并用 [版本锁](../../backend/services/concurrency.py#L15-L43) 串行化同单写，执行共享校验。取样前后若关联键/本地版本变化或读到更新快照（避免迟回包覆盖新观察），409 `STALE_WRITE`，刷新重试；不能只信预检结果。B/D 验证与非本入口写者（包括旧 scheduler）的锁竞争；PostgreSQL 以行锁/条件更新保证新路径的最终验证窗口，SQLite 测试同一语义，不能把 SQLite 锁行为当生产证据。状态写调用 `update_issue(..., enforce=True, sync_jira=False)` 的共用写路径，限本单，定向通知；正常状态审计与 SLA 仍由它维护。若拟议子任务流转会触发基线 [`_start_parent`](../../backend/services/issues.py#L802-L805)，本入口以 `PARENT_TRANSITION_REQUIRED` 拒绝，请用户走原流程显式处理，既不静默改父单，也不绕过该联动。检查状态 ID 真实改变为 `T` 且有相应 `transition` 事件才称“转测”，不是快照入库或 `software_ready=true`。
3. 默认同事务持久化状态/快照/就绪、业务通知、Outbox 与 ActivityLog。**唯一业务部分成功**是已授权的同步拿到有效快照、但仍缺开发完成、就绪、测试资料或审批：保存规范化快照、按规则自动就绪（若适用），记录 `partial` 和阻塞原因，不流转、不置 `_software_test_wait`。若该单本来就有旧 wait flag，业务不放行时不喂新快照、不改/清 flag，报 `LEGACY_WAIT_ACTIVE`（409），避免替旧 scheduler 铺路；该 flag 的既有独立调度行为仍可能发生，QA 必须区分来源。无错误且有效内容（`status, assignee, tester, due_date`）不变时保留已存 `fetched_at`，以免重复同步制造假变更；响应的 preview 可展示本次 Relay 状态。部分条件仍阻塞且内容或就绪均未变化则是 `blocked` 409，而非 `partial`。Relay 无效响应（非对象、规范化后没有非空状态）／拒绝／超时不落错误快照或覆盖缓存；合法但不认识的状态保留为软件未就绪，缺失的可选截止日可为 `null`。其他失败不留业务变更；403 与 dry run 不留该动作 ActivityLog、评论、通知、Outbox 或 flag。授权但业务 409 可只留一笔拦截审计，不改变 Issue 版本。
4. `delivery_handoff` ActivityLog `meta` 白名单：`action, outcome, blocker_codes, issue_version_before, from_status_id, to_status_id, comment_id`、内部去重键、实际通知接收 ID、可选已确认 `agent_action_id`；按相同单据、动作、版本、目标、原因集合去重真实拦截，排除 `STALE_WRITE`、权限失败、外部失败与无效请求。方案票重置来源与新增状态审计分开。审计及日志不含密钥、原始 Relay 响应、模型提示/响应、原始方案或会话内容；通知最小化。列表只输出 4.1 投影，而非 `meta` 全量。通知仅在目标内容有变化时产生，软件 ready 与转测同时发生时同类每人至多一次；就绪可通知符合条件的当前负责人，转测可通知符合条件的当前 tester（本人不自发自收，无可投的测试人不冒充通知）。
5. 人类 UI 的上下文确认后仍走同一 POST `dry_run=false`，没有 AgentAction。可安全部分同步时，回执 `gate_verdict` 表示 **仅同步** 放行（`ready/true`、`OK`），完整转测仍 `blocked=true`，在 `reasons` 说明；UI 只可确认“仅同步，不转测”，即使外部就绪也不能自动提升为完整动作。无可执行意图则 `blocked/false`；已判定的业务红门禁仅发 `none` 意图的拒绝复核令牌，UI 不提供执行按钮；若客户端仍实际提交该令牌，重新授权、比对指纹并权威判定同一阻塞后，只允许返回原业务 409 并去重记录 `gate_denied`，绝不执行写动作。`ALREADY_COMPLETE`／`REMINDER_DEDUPED` 可显示无操作（禁止提交、无令牌，原因用无操作 code）。令牌用服务端目的隔离的 HMAC-SHA-256 认证，绑定协议版本、actor、规范目标、action、intent、当前版本、世界指纹、内部效果摘要及签发/过期时间；只含非秘密数据，不进 URL、日志或持久浏览存储。5 分钟有效期限制无服务端状态令牌的重放窗口，不替代确认时按 §4.2 重验权限、样本、指纹和锁；令牌不匹配、过期或效果/世界改变（含已成功提交后同令牌重放）返回 `world_state_drifted`，不能以本次取得的输入静默生成令牌再执行。显式版本与令牌内部版本冲突或无锁采样窗口本地版本变更按 `STALE_WRITE`（先硬权限；已通过采样窗口的合法预检与确认不一致才是 `world_state_drifted`）。真实 `partial/applied` 与对应账本产品事件同事务；若权威执行撞到未预期业务门禁则回滚按漂移处理，不凭红预览记账。保留真实业务冲突返回及审计去重约定，不为失败令牌记裁决。Agent 写仍只走原本人确认端点，不能经聊天直打 advance；不代签或使用系统身份，不拿交接令牌当 PM 授权。

### 5.2 HTTP 与代码

| HTTP | 冻结处理 |
|---|---|
| `200` | GET 正常；POST 预检返回 `preview`（可 `blocked=true`），或执行 `applied` / `partial` / `noop`。`partial` 即已改业务数据且仍阻塞。 |
| `401` / `403` | `UNAUTHENTICATED`；`PROJECT_VIEW_FORBIDDEN`、`ISSUE_VIEW_FORBIDDEN`、`PROJECT_ARCHIVED`、`COMMENT_FORBIDDEN`、`ISSUE_WRITE_FORBIDDEN`、`FIELD_WRITE_FORBIDDEN`、`TEST_ROLE_REQUIRED`（仅 actor 权限）、`ASSIGNEE_ACCEPT_REQUIRED`（真实守卫适用时）。无业务投影。 Relay 认证失败不是 Mira RBAC 的 403。 |
| `404` / `422` | `ISSUE_NOT_FOUND` / `PROJECT_NOT_FOUND`；`INVALID_REQUEST`（畸形 JSON、内容或参数类型错误等；返回校验字段键，不回显输入）。 |
| `409` | 没有业务变更的真实阻塞：第 3 节相关代码，加 `NOT_APPLICABLE`、`NO_SUPPORTED_TRANSITION`、`NO_ELIGIBLE_SIGNERS`、`LEGACY_WAIT_ACTIVE`、`WORKFLOW_EDGE_NOT_ALLOWED`（边检查不通过）、`PARENT_TRANSITION_REQUIRED`、`REOPEN_REASON_REQUIRED` / `OPEN_SUBTASKS`（若真实守卫触发）；包含 `result.outcome=blocked`；顶层 `code/detail/fields` 镜像 `result.reasons[0]` 的 `code/message/fields`。`STALE_WRITE`、`receipt_required`、`world_state_drifted` 单列、`result=null`。映射已有 `transition_gate` 到对应具体字段/类别及 `TRANSITION_FIELDS_REQUIRED`；`software_pending` 映为 `SOFTWARE_NOT_READY`，不得触发等待写入。 |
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
{"action":"sync_software_and_handoff","dry_run":false,"expected_version":7,"receipt_token":"<本 actor 同单同动作刚取得的预检令牌>"}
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

中文控制台对 `SWJIRA-2048` 提供「待上机验证」「截止日 +3 天」及重置；+3 是基于最近受权读取日期的 **3 个自然日**，无日期/超界则按钮禁用。用同一个受权 `POST /api/mock/issues/{key}` 提交算出的 `due_date` 和最新 `expected_version/expected_generation`，不得加无鉴权捷径；过期后只刷新、操作者重新确认，不静默重试写。改的是 Mock 快照，不是 Mira 截止或基线，I3a 不读该服务。

```json
{"assignee":"演示软件工程师","tester":"演示测试人","status":"待上机验证","due_date":"2026-12-03"}
```

沙箱 `scripts/demo/seed_competition_sandbox.py --reset` 复用 [seed_local_cases.py 的建样例函数](../../scripts/demo/seed_local_cases.py#L214-L279) 与 [Case 3 的关联及阶段](../../scripts/demo/seed_local_cases.py#L329-L371)。只允显式指定的一次性本地演示 DB、Mock 地址、沙箱模式；不盲调现有 reset，它会重建 `ELEC/MECH/PROD` 等项目并修改模板/我的工作（[seed main](../../scripts/demo/seed_local_cases.py#L457-L534)）。确认非生产非共享库，重置锁保证不并发，以真实鉴权 reset API 协调两端；不宣称跨进程原子，任一步失败显式报错并允许同一沙箱重跑。输出规范单号（按现场生成的键，不硬编码序号），核对 Case 3 ↔ `SWJIRA-2048`，Case 1 ↔ `2099`、Case 2 ↔ `2100`，Case 4/5 做起草/返工。用假用户通过真的提议、确认/拒绝、工作流流转、基线发布和风险分析/处置业务入口生成可归因 `AgentAction`、`ActivityLog`、`ScheduleRiskEvent`；不要直接塞历史行、调整审计时间凑图或调用真实外部业务/邮件。单元测试可注入样本数据验证公式，演示必须用真实路径生成的**沙箱记录**，不是生产效果。实际邮件发送在沙箱禁用或只用测试 sink。`0033` 迁移成功后，播种的首批 ledger 只来自上述受权真实业务入口，不基于预演补写；之后显式运行 §4.3 Meta 脚本另追加构建出处。整个重置只重建一次性实验环境，不以业务 API 清证据链；独立说明 Mira/Mock 的失败恢复，不因一侧成功宣称双方原子。

### 7.2 UI 挂载、导航与性能

- [App 路由](../../web/src/App.tsx#L11-L29) 已懒加载 Summary、Timeline 和 IssuePage；[IssuePage](../../web/src/pages/IssuePage.tsx#L1-L12) 复用 [IssueDetail 的 IssueBody](../../web/src/components/IssueDetail.tsx#L662-L669)，在其活动区前（[实际锚点](../../web/src/components/IssueDetail.tsx#L1129)）挂 `web/src/components/DeliveryLoopPanel.tsx`，使独立页与复用详情入口一致。[项目 Summary](../../web/src/pages/Summary.tsx#L115-L132) 摘要视图挂 `web/src/components/DeliveryMetricsCard.tsx`，两模式同位置，在 ongoing 用清晰的不适用提示。所有新增视图各自 `React.lazy` + `Suspense`／局部错误边界，按详情、摘要或卡片展开再加载；入口不静态导入新组件、大图或新大依赖。
- 交接四段徽标配文字（不只靠颜色）、角色、阻塞和详情、方案审查理由及可折叠事件。`SchemeSign` 增量懒挂 L0 影响域徽标与纯文本接口要点；旧、异常或无证据不显示“无影响”，仍显示真实应签专业，不给非重点专业标免签。按 `code` 翻译；完整键盘与焦点路径。人工交接先做 §5 预检，显示目标、阻塞、是否仅同步/重复，再显式确认；仅 `preview_intent=sync_only` 显示“仅同步，不转测”，红/无回执无执行。Toast 区分“转测成功”“仅同步，未转测”“未改变”“没有权限”；真实部分成功也失效 `['issue', key]`、`['comments', key]`、`['activity', key]`、`['delivery-loop', key]`、`['delivery-metrics', projectKey]`、`['delivery-ledger', projectKey]`，不靠另一个有副作用的基线 GET 补写。403 不显示旧数据，撤权／切换账号清缓存；加载、空态、失败各自呈现。
- `AiPanel` 的本人确认卡懒加载 `web/src/components/ActionReceipt.tsx`（亦可复用到 §5 的 UI），显示字段 Diff、业务裁决/缺项、预计通知/不等于送达、工作日影响、指纹短码。绿色 `ready` 允许本人确认，红色 `blocked` 只可拒绝或补齐后重预演，黄色表示漂移、无有效回执或预演不可用，均须有文字说明；严格依 `can_confirm` 禁确认。遇 `world_state_drifted`、`receipt_required` 或 `STALE_WRITE` 不自动重试写，提示“现场状态已变，请重新预演”或重新发起；点击 `/repreview` 换新卡 ID/回执，不能沿用旧卡/令牌；403/404 清目标缓存，终态仅显示授权历史和真实执行结果。
- 项目 Summary 的项目管理员区懒加载 `DeliveryLedgerCard.tsx`，与指标卡分开。列表显示产品/Meta（分组不改变验链范围）；点击“校验证据链”独立请求 §4.3，成功展示条数与观察到的末端哈希，空链区别于已留证；断链标 `broken_seq`/原因，503/403 分别为不可校验/不可见，不显示绿盾。追加发生后旧校验标为旧快照，刷新需用户操作；不展示原卡 payload 或项目范围之外的日志。
- S4 链接 `/projects/{projectKey}/timeline?cascade=1&focus={issueKey}`；基线具备 [Summary 级联深链](../../web/src/pages/Summary.tsx#L157-L165) 和 [Timeline 初始化、focus 归因](../../web/src/pages/Timeline.tsx#L263-L289)。拟补同路由 query 改变时仍同步打开/关闭、首次按焦点突出本单相关建议（`CascadeDrawer` 的 [当前默认全选](../../web/src/components/CascadeDrawer.tsx#L106-L115) 不能误作本单建议已选），并有无命中空态，不自动提交。基线 [useCascade](../../web/src/components/CascadeDrawer.tsx#L61-L67) 在 Timeline、Summary 和抽屉共用的是会写风险事件的 `POST /schedule/analysis`，不是纯 GET；本期三处自动读取统一改用 [GET `/api/projects/{key}/schedule/cascade`](../../backend/routers/reports.py#L88-L101)，避免挂载/深链时隐式登记风险。管理员需看已登记状态和锁版本时由 [GET `/schedule/risks`](../../backend/routers/reports.py#L142-L151) 只读补齐，按建议行 `id` 对 `source_issue_id`、`kind=schedule_delay`；没有可靠匹配时显示“未登记”，无版本不得发风险决策，已登记状态不冒充本次预测。非管理员仅获取建议，不拉风险决策详情、不将未加载状态显示为零。PM 如需显式登记，使用单独确认的既有 `/schedule/analysis`，刷新建议和风险记录；非管理员仅有读路径，禁用现有抽屉自动触发的 [admin preview](../../web/src/components/CascadeDrawer.tsx#L119-L156) 及写控件。PM 另走既有 `POST /schedule/cascade/preview`、`/apply`，保留 `analysis_token` 与逐项 `expected_lock_version`，默认不联动优先级；旧 token 是 `stale:true` / `stale_analysis`，单项版本冲突 `skipped.reason=stale_issue`，刷新后需重新确认（[真实保护](../../backend/services/schedule_cascade.py#L724-L790)），不得拿本单 `issue_version` 代替。`ongoing` 无深链、不请求任何项目级排期能力。
- 四道门：`npm run i18n:check`（新增译文进 `web/src/locales/en/`，含空态/代码理由）、`npm run typecheck`、`npm test`、`npm run build`。[package.json](../../web/package.json#L6-L15) 的 build 调 `bundle:check`；[check-bundle.mjs](../../web/scripts/check-bundle.mjs#L44-L69) 以当前 `index-*.js` 非 gzip 原始字节 `<=580000` 为硬门，不是 [Vite 900 kB 告警](../../web/vite.config.ts#L13-L21)。C 必须记实际产物大小、Design Review 与键盘结果，不以阶段 1 静态值冒充构建。

## 8. 里程碑、QA 与未决验证

| 交接 | 里程碑与验收 |
|---|---|
| A → B（人工确认后） | 先验证隔离与拒绝路径、相关 writer 的并发门、`0033` SQLite/PG 迁移与编码向量，再 TDD 写最窄变体及各契约。隔离/并发未证实不得开放绿卡；实际结构化响应、迁移结果、Mock 启动/重置、试验局限写入 `02-backend-handoff.md`。`.venv/bin/ruff check <changed files>` 与 `.venv/bin/pytest -q <related tests>`（含 agent、scheme、software readiness、schedule cascade）均为交接门。 |
| B → C | 以本 PRD 和 `02` 的实测接口接入 §7 视图；Design Review 检查颜色之外提示、键盘、焦点、权限/陈旧状态；四道前端检查全过，非 gzip 入口 `<=580000` 字节。`03-frontend-handoff.md` 记结果、包体和稳定 E2E 选择器。 |
| `01–03` → D | `tests/backend/test_delivery_loop.py` 冻结下列 10 类；Playwright `web/e2e/competition-delivery-loop.spec.ts` 在空闲端口 `PATH="../.venv/bin:$PATH" METJIRA_E2E_PORT=18820`：登录 → ELEC-94（或播种输出同一用例实际键）在 C 缺验证标准且软件未就绪、本人转测红卡 → Mock 就绪后受权 `sync_only`（仍缺标准，不转测）→ 补验证标准、重预演取绿卡 → 本人确认、真实进入 T → 查交接/影响域 → Summary 验链/指标与时间线抽屉。Chrome DevTools 核 Console/网络无非预期错误或 5xx；用 `/code-review` 审 `baseline-pre-comp..HEAD`，完成 QA → 分派 B/C 修复（独立 fix commit） → QA 复测；`04-qa-delivery-report.md` 记录证据，提交后独立执行 Meta 导入与验链（§4.3）。 |

按 [06 的十类后端边界](../../../06-Qoder多Agent开发计划.md#L107-L120)，v1 验收作为各组内细例保留，不以 UI 文案代替真实断言：

| # | 必测组 | 验收断言 |
|---|---|---|
| 1 | **I1 正常预演回执与零副作用** | 真写路径生成字段 Diff/门禁通过/预计通知/交期/指纹，前后独立连接比 Issue/业务号、watcher、审批、日志、快照、Notification、Outbox、ledger 均零增量；外部邮件/线程/SSE/cache spy 均零。验证 SQLite 物理 BEGIN、PostgreSQL 隔离与技术 sequence 允许空洞，触发 Outbox 去重 savepoint 成功 RELEASE/冲突分支不逃逸。对注入失败检查同一 Session 标志/临时行、内外回滚、下一次请求无污染；不以 close 掩盖 commit。另对比 §5 纯预检无 flush、无 AgentAction，只允许显式 Relay。 |
| 2 | **I1 门禁红卡不可确认** | 软件未到「待上机验证」强推测试、应签角色/字段缺失；先过 actor 权限才能出 200 blocked 红卡。构造 `prepare` 设 wait 再抛、runner 部分 flush 后被拒，在同一隔离会话观察并回滚，真实/替代请求无 flag。保存一张卡不写账本；授权实际 confirm 被拒绝（或主动 reject）才有一次终态裁决；重复/反向审查不写第二条，receipt 保留。§5 红门禁实际请求结构化 409，催办定向仅一条评论、合规 @/站内通知和审计，停用、跨项目、无评论权、并发去重为负例。 |
| 3 | **I1 世界状态漂移保护** | 分别改本单 `lock_version`、三票、关联/Relay payload、成员/通知偏好、模板、可见依赖、基线或规则日，确认为 409 `world_state_drifted`（撤权为硬错误），无实际写/账本；稳定输入重算同哈希。覆盖源更新与确认并发（旧 PATCH/调度/邻项、SQLite 与 PG）、晚回包和超时，冲突确实回滚；验证 repreview 新 ID、旧卡/错误作用域/过期或调包的直接令牌失败、无回执旧写卡拒绝；本人成功回放不重复执行。 |
| 4 | **I1 危险工具隔离** | `apply_workflow`、`apply_cascade` 不进沙盒不执行提交；`scheme_action` LLM、METROLOGY XP、隐式 `sync_snapshot`、详情 GET、层级联动、任意回调/另起 Session 和 `commit/rollback` 注入尝试均失败且无残留；无未知异常假红/假绿，无法抑制 hook fail-closed，纯读替代不复用旧确认。 |
| 5 | **I5 追加与全链篡改检出** | `0032 → 0033` SQLite/PG 各只加一张表和约束；并发分项目追加、真实写/账本原子、连续 seq、规范字节向量/空链/分页一致性和权限；仅在隔离合成库以直接 SQL 改一个被哈希的字段，verify 立即 `valid=false` 且命中 `broken_seq`，另测 gap/前哈希/格式错误与无可信旧 head 的尾删局限。追加/业务任一失败双回滚，不得静默丢证据。 |
| 6 | **I5 Meta-DELIVER 写入及校验** | 有效 A 1B、B/C/D commit 及祖先校验；工作树脏字节不改变从 commit blob 取的摘要；错误来源/缺交付或虚假测试拒绝，`not_run` 如实；同事务导入有序四条、同锁并发重跑不增量，同键冲突不改；用 API 核验构建与产品分组、整链仍绿。 |
| 7 | **I2-L0 影响域与 fail-closed 重签** | 旧发布稿解锁后提交，核同次真实审查、审计两数组、有序约束和通知；子集也清三票及签名，不涉软件维持只需电气/工艺；纯措辞不清、首发/未改不捏造，LLM 离线/语义矛盾或标注畸形不降低门禁，状态重置不冒充 LLM、旧审计安全回退、不泄漏原文。 |
| 8 | **I3a 反事实准确性与零写库** | 固定时钟和日历下对照两次真实 `suggest_cascade` 的 forecast/per-node 输出（自然日输入、工作日差、有余量差为 0、正负差、环/缺排期/已结束、旧日逾期、非法过去日期及多匹配）；只在可见图回报下游，baseline 不变，不写 risk/issue/outbox/ledger、不外呼。验证旧 PM 的双版本 stale/skipped、仅 PM apply、原级联抽屉无自动写；独立链、环和缺基线不污染 S4 本单归因。 |
| 9 | **权限与模式隔离** | 非测试角色强推/同步/干跑先 403、无卡/外呼/审计；无项目读权但可看原单、跨 actor 卡、不可见对象、归档和 ACL 不完整项目，均不给越权回执/验链。`ongoing` 保留 S1–S3，S4/I3a 不适用、指标 risk 为 null；断言 GET/POST/Agent/前端均不访问基线、排期及风险数据，不把软件日期冲突当项目风险。 |
| 10 | **Mock 转测与效能指标聚合** | 实际 HTTP 测回环/Host/Origin/API Key/no-store/版本与 generation，+3 与重置都走受权 UI 同契约；开发中只可合法部分同步，精确「待上机验证」成功后从 C 转测，D/缺字段/旧 wait/同内容/Relay 错误安全，新 GET 从不外呼。走完 S1–S4、锚点错误不猜，凭可信轨迹重算。指标核三组去重、可见留存、未关联 AI 不阻塞/不计假卡、重入时间窗/缺 refs、风险枚举、0/0、最近事件排序与十条限额。 |

实施与测试门：现存详情 GET、scheduler 与真实写的并发/审计来源不可混同，旧 wait flag 可能独立触发入测；定制模板覆盖、历史留存、真实收件条件、全链运行预算与入口字节仍需 B/C/D 实测。阶段 4B 在隔离基线复核计划指出的 [`test_help_kb.py`](../../tests/backend/test_help_kb.py) 和 [`test_software_readiness.py::test_create_cannot_start_in_testing`](../../tests/backend/test_software_readiness.py)，记录根因及修复前后；本阶段未实测。发布、生产配置和真实数据均不在本期。本阶段在书面设计人工评审处停止。
