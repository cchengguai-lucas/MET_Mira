# Agent C 前端交接 · DELIVER

分支 `feat/deliver-loop`；赛前基线 `4e6371223dd04c023dd5aa32f9d2cd6ee175bd14`；承接 [PRD v2](01-prd-architecture.md) 与 [02 后端交接](02-backend-handoff.md)。以下记录前端实际实现、四道门结果、包体、Design Review 结论和冻结的 E2E 选择器；未启动真实后端/浏览器，浏览器可视与键盘逐项结果留给 Agent D。

## 1. 交付内容

| 视图 | 位置与懒加载 | 行为 |
|---|---|---|
| `ActionReceipt` | `web/src/components/ActionReceipt.tsx`，经懒加载的 `AiPanel` / `DeliveryLoopPanel` 引用 | 字段 Diff（旧值删除线、新值高亮）、业务裁决与缺项、预计通知（不等于送达）、交期影响、世界指纹短码。严格按 `can_confirm` 禁用确认；红/黄/绿分别带文字，不只靠颜色。 |
| `DeliveryLedgerCard` | `web/src/components/DeliveryLedgerCard.tsx`，Summary 内 `React.lazy` | 独立请求 `/ledger/verify`，成功显示条数、末端序号/短哈希与绿盾；断链显示 `broken_seq` 与原因、红盾；请求失败时不展示旧验链结果。账本 `head_seq` 在验链后继续追加时，旧结果标为过期并提示重新校验（`ledger-stale`），刷新需用户手动点击。产品/Meta 两个页签只做分组，不改变验链范围。 |
| `DeliveryMetricsCard` | `web/src/components/DeliveryMetricsCard.tsx`，Summary 内 `React.lazy` | 门禁拦截率、AI 采纳率、风险闭环率、平均交接耗时；`null` 样本显示 `—` 而非 0%。`ongoing` 模式显示不适用提示且风险闭环率为 `—`。 |
| `DeliveryLoopPanel` | `web/src/components/DeliveryLoopPanel.tsx`，`IssueDetail` 内 `React.lazy` | 四阶段徽标（文字 + 语义色）、责任方、阻塞/证据、下一步动作。先 `dry_run:true` 预演，再带 `expected_version + receipt_token` 确认；`world_state_drifted` / `STALE_WRITE` 清空旧回执并提示重新预演，不自动重试。确认后失效 issue/comments/activity/delivery-loop/metrics/ledger 查询，并按结果区分 toast：转测成功、仅同步未转测、未改变、部分完成、403 无权限。 |
| `SchemeSign` 增量 | `web/src/components/SchemeSign.tsx` | L0 影响域徽标与纯文本接口要点；L1 接口矛盾 409 以 `role="alert"` 阻断提交，字段与汇总走 `tServer`/`t` 翻译。 |

- 所有新增大组件均不在入口静态导入；`ActionReceipt` 复用同一份组件，测试 ID 保持一致。
- `web/src/deliveryLocales.ts` 以副作用模块把交付字典合并进共享的 `EN` / `EN_SERVER`，使交付译文只进入懒加载分块，而不挤占入口字典。

## 2. 四道门与包体

在 `web/` 执行并通过：

- `npm run i18n:check`：107 个文件、2999 条译文。
- `npm run typecheck`：通过。
- `npm test`：13 个测试文件、46 项全部通过（含交付组件 13 项）。
- `npm run build`：Vite 构建、`bundle:check`、`assets:prune` 全部通过。
- `npm run theme:check`：Mira 主题 3 个上游文件同步。

非 gzip 实际产物（本次构建）：

| 产物 | 字节 | 预算 |
|---|---:|---:|
| 入口 JS `index-*.js` | 577,603 | 580,000 |
| Reports JS | 23.8 kB | 625 kB |
| 全局 CSS `index-*.css` | 214,963 | 220,000 |
| Home 路由 CSS | 17,238 | 18,000 |
| 全部 CSS 分块 | 261,379 | 262,000 |

为压回预算，本轮同时清理了重复的英文词条与已无引用的旧规则/选择器（`.issue-props`、`.test-result`、`.field-label`、未使用的 `wf-agent-chip` 变体等），并把交付卡片的少量布局改用既有 `.card/.card-pad/.col/.row.wrap/.badge/.summary-counts` 与局部内联样式；未引入新依赖。

## 3. Design Review 与键盘

静态设计审查（`design-review` 规范）结论：

- **颜色之外的信息**：阶段状态、门禁结果、验链结果、交接结果均有文字；红/黄/绿语义色只做辅助。
- **层级与间距**：卡片标题 15 px、正文 12–13 px；网格间距复用 8/14 px 既有刻度；未新增重复的排版体系。
- **对比度与主题**：全部使用 `--text/--text-2/--text-3/--surface/--accent/--success/--warning/--danger` 令牌；深色模式无需单独硬编码。`--text-3` 仅用于次要说明，与既有 `.tiny.faint` 一致。
- **可达性**：错误 `role="alert"`，成功/验链 `role="status"`；盾牌 SVG `aria-hidden`；确认按钮使用原生 `disabled` 并在 `title` 给出门禁理由；页签与按钮均为原生可聚焦元素。
- **未完成项**：未在真实浏览器逐键走查（环境禁止在原始检出启动读取 `.env` 的后端）；建议 Agent D 按第 4 节选择器补键盘与可视回归。

## 4. 稳定 E2E 选择器

| 选择器 | 视图 | 断言点 |
|---|---|---|
| `action-receipt` | AiPanel / DeliveryLoopPanel | 预演回执容器 |
| `receipt-fingerprint` | ActionReceipt | 世界指纹短码 |
| `receipt-diff[data-field]` | ActionReceipt | 单个字段 Diff |
| `ledger-card` | Summary | 证据链卡片 |
| `ledger-verify` | Summary | 校验按钮 |
| `ledger-shield` / `ledger-broken` | Summary | 验链通过 / 断链 |
| `ledger-stale` | Summary | 验链后账本追加，旧结果过期提示 |
| `ledger-entry-{seq}` | Summary | 单条账本记录 |
| `metrics-card` | Summary | 指标卡 |
| `metrics-ongoing` | Summary | ongoing 不适用提示 |
| `delivery-loop` | IssueDetail | 四阶段面板 |
| `delivery-stage-{id}` | IssueDetail | 单阶段（`ready/done/blocked/...`） |
| `delivery-advance-{id}` | IssueDetail | 预演入口 |
| `delivery-preview` | IssueDetail | 预演与确认区 |
| `delivery-confirm` | IssueDetail | 显式确认 |
| `scheme-review-domains` | SchemeSign | L0 影响域与接口要点 |
| `scheme-conflict` | SchemeSign | L1 矛盾阻断 |

```json meta-test-facts
[
  {"check":"browser-visual","status":"not_run","summary":"未启动真实后端或浏览器：原始检出禁止加载 .env；改由 RTL 渲染测试与静态设计审查覆盖。"},
  {"check":"bundle-css","status":"passed","summary":"全部 CSS 分块 261,379 / 262,000 字节，全局 CSS 214,963 / 220,000。"},
  {"check":"bundle-entry","status":"passed","summary":"入口 JS 577,603 / 580,000 非 gzip 字节。"},
  {"check":"design-review","status":"passed","summary":"静态审查覆盖语义色外文字、层级、令牌对比度、role/aria 与原生禁用态。"},
  {"check":"e2e-playwright","status":"not_run","summary":"未执行 Playwright；第 4 节选择器已冻结，供 Agent D 复用。"},
  {"check":"frontend-tests","status":"passed","summary":"13 个测试文件、46 项通过；交付组件 13 项通过。"},
  {"check":"i18n-check","status":"passed","summary":"107 个文件、2999 条译文，含空态与后端 code 理由。"},
  {"check":"keyboard-browser","status":"not_run","summary":"未在真实浏览器逐键验证；确认/预演均为原生按钮，禁用态与 role 已标注。"},
  {"check":"theme-check","status":"passed","summary":"Mira 主题 3 个上游文件同步。"},
  {"check":"typecheck","status":"passed","summary":"tsc -b --noEmit 通过。"},
  {"check":"vite-build","status":"passed","summary":"build、bundle:check、assets:prune 全部通过。"}
]
```
