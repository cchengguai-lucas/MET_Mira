# DELIVER（全流程交付）角度：黑客松 / GitHub 加分素材

> 位置：`E:\MET\Hackathon\docs\prepared\`  
> 日期：2026-12-02  
> 用途：从「全流程交付」赛道外部水位，提炼**可加分点**；对照 Mira 已有能力，避免再把聊天建单/多 Agent 分饰当创新。  
> 赛道确认：Mira 走 **DELIVER**（见 `竞赛文档/AI编程比赛参赛指南.md`、`Qoder_赛事开发执行手册.md`）。

---

## 0. 官方 DELIVER 在要什么（锚点）

参赛指南方向二要点：

- 痛点：需求到上线**断节**
- Agent：需求→方案→编码→测试→构建→部署→回滚串起来；**人定目标 + 关键审批**
- 演示要有：**真实副作用 + 可控 + 可审计**
- 形态：不是「软件 + AI 插件」，Agent 是主干逻辑之一

码上 2027 公开叙事也强调：端到端跑通、可治理、可度量；「写得快」不等于「交得出去」。

---

## 1. 外部反复出现的「交付加分母题」（按锋利度）

下列不是功能清单，是**评委听得懂的交付差异化**。已在多场黑客松/开源交付项目里重复出现。

### 母题 1：交接契约（Handoff Contract）——谁交给谁、交什么才算交到

| 代表 | 加分点 |
|------|--------|
| **SiliconYOLO**（Berkeley AI Hackathon，软硬协同） | Track B **未收到冻结产物不得开工**：op-graph / quant scales / golden vectors；人在环强制契约 |
| **brainforge handoff playbook** / **agentic-ops** | 交接不是聊天；是带 Objective / Constraints / Acceptance / Evidence / Next owner 的**持久包** |
| **handoff-loop**（GitHub） | 每阶段写 handoff 文件就停，人审完再进下一阶段 |
| **DevBand** | 每阶段结构化事件：角色、handoff、完成状态；最终可下载 **PR-ready 交付包** |

**对 Mira：** 你们已有跨系统软件快照、「待上机验证」全等、交接编排卡。加分不是再聊天，而是把「软件→硬件/测试」说成**契约产物**：缺快照/未到状态 = 未交货，下游不得转测。

### 母题 2：放行门 ≠ 测试绿（Release / Confidence Gate）

| 代表 | 加分点 |
|------|--------|
| **PRism**（Microsoft AI Dev Days 大奖） | 多 Agent「发布门」：不是 pass/fail，而是 **Deployment Confidence Score + 人话风险简报** |
| **GraphFlow**（黑客松） | CI 是图；失败向下游传播；确定性 `PASS/WARN/FAIL`；**LLM 只解释、不裁决**；不安全发版 HTTP 409 |
| **Launch Control**（GitLab AI Hackathon） | MR 上链式 Agent + **policy-as-code 风险分** |
| **ReleaseGuard / Confidence Gate** 类 | 就绪分、严重度、建议；指标来自确定性流水线，模型只写可读说明 |
| **FlakeWarden**（AgentHack） | 高/低置信自动结案，中间带才上 Agent；**写回必须人批**；负向对照防止「真缺陷被自动治愈」 |

**对 Mira：** 已有门禁拦截指标。加分切口可以是：摘要页一个 **「可否进入下一交付阶段」分数/裁决**（会签、软件就绪、级联待确认、角色）——Agent 解释原因，**裁决本身用规则算**。

### 母题 3：建议层 vs 结算层（Agent 能动口，不能动账）

| 代表 | 加分点 |
|------|--------|
| **GlobePlanner**（阿里云×Atlas×Qoder 冠军） | 行程 DAG + 级联重规划；**结算确定性**（钱/账不许幻觉） |
| **compass SDLC**（GitHub） | Agent 可计划/修 PR；**无人拥有 merge/deploy 权**；保护分支 + Environment reviewers |
| **Impri / 各类 Agent Deploy Gate** | 不可逆动作才闸；预览/测试不闸；凭证放在审批后才可见的环境里 |

**对 Mira：** 级联 `analysis_token`、会签、软件全等——已是结算。加分靠**显式命名 + 一次拒一次放对照**，不是新画空 DAG。

### 母题 4：断节缝合（跨角色 / 跨系统一口气跑通）

| 代表 | 加分点 |
|------|--------|
| **Dust/Qonto 黑客松一等奖** | 非技术人口述问题 → Spec → PR → CI → 临时环境；缝的是「等进 Sprint」那一刀 |
| **DevCore**（GDG Best Workflow Innovation） | plan → approval → code → review → validation → GitHub PR；强调生成代码之后还有交付管线 |
| **SpectreAI**（AgentHack BPMN 第一） | 故障报告 → 调查 → Draft PR；低置信进 Action Center；知识库每轮回写 |

**对 Mira：** 真断节是 **机电 Jira ↔ 软件 Jira ↔ 会签 ↔ 转测**。加分应锤这条缝，而不是再缝「聊天→建单」（后者太红海）。

### 母题 5：可审计交付物（交得出去的东西，不是聊完就散）

| 代表 | 加分点 |
|------|--------|
| **DevBand / Codex Swarm / agentic-ops** | 最终是 **audit-ready 包**：发布说明、证据指针、审批记录、下一步 |
| **LORE**（GitLab）等 | 「像产品」：防环、测试厚、知识可留 |

**对 Mira：** 「Agent 生成交付风险/交接简报 → 确认 → 落库可打开」仍有效，但是**工程/演示加分**，单独当创新偏弱；宜挂在母题 2 或 4 下当产物。

### 母题 6：人闸要稀、要真（不是每步都点头）

外部共识（compass、Impri、FlakeWarden、QCon 产业讨论）：

- 闸**不可逆/有外部副作用**的步骤  
- 不做「每步确认」→ 否则训练出橡皮图章  
- Agent 不得自批自合并；凭证与写权限分离  

**对 Mira：** 已有确认卡；加分点是讲清**哪些动作必须人批、哪些 Agent 只读/只建议**，并现场证明 Agent 绕不过。

### 母题 7：已饱和（再做难当创新主菜）

- 纯聊天建 Issue / ChatOps 填表  
- PM/Dev/QA 多 Agent 分饰演戏  
- 通用编码 Agent（Issue→PR）无领域闸  
- 「我们用了 Qoder」当创新（只算生态）  
- 依赖图换皮、无结算对照  

---

## 2. 和 Mira 存量的对照（哪些值得抢）

| 外部母题 | Mira 已有 | 两天可切的加分切片 | 创新浓度（相对） |
|----------|-----------|-------------------|------------------|
| 交接契约 | Mock 软件快照、全等就绪、handoff 阶段 | 把「未到待上机验证 = 未交货」做成契约展示 + 拒转测 | 中高（贴 DELIVER+机电） |
| 放行/置信门 | 门禁、metrics、409 | 「阶段放行裁决 + 人话原因」；Agent 只解释 | 中高 |
| 建议 vs 结算 | token apply、会签、角色门 | 命名 + 拒/放对照戏 | 中（偏主张，机制已有） |
| 断节缝合 | 4 段闭环 Demo | 路演只锤跨系统缝；少讲看板名词 | 中（演示策略） |
| 审计交付物 | 确认写库、activity | 一页交接/风险简报落库 | 中低（需挂主主张下） |
| 攻破→测试 | 有门禁测试 | 仅当有真逃逸或诚实改称「拦截即测试」 | 视做法 |
| 指纹确认门 | 普通确认卡 | hash 绑 payload | 中（控制面，故事窄） |

---

## 3. 对「比赛加分」的务实建议（DELIVER 专用）

1. **主叙事对准「跨系统交付断节」**，不要对准「AI 填 Jira」。  
2. **创新句优先选自母题 1 或 2**（契约交货 / 阶段放行裁决），二者都和已有代码同向。  
3. **每个加分点必须能指证**：副作用（状态真变/真不变）+ 审计（日志/落库）+ 人闸（谁批的）。  
4. 聊天建单、导演层、简报 = **生态/工程/认知**加分，不要写进创新定义。  
5. 两天只做一个锋利切片 + Floor 全绿，优于三个半成品故事。

---

## 4. 参考链接（便于点开）

- Dust/Qonto 获奖：https://dust.tt/blog/ai-agents-hackathon-winners  
- GlobePlanner：https://www.webintravel.com/globe-planner-wins-the-alibaba-cloud-x-atlas-agentic-ai-hackathon-at-wit-singapore/  
- AgentHack 获奖架构：https://www.uipath.com/community-blog/community-news/agenthack-2026-winning-architectures  
- PRism / AI Dev Days：https://techcommunity.microsoft.com/blog/azure-events/announcing-the-ai-dev-days-hackathon-winners/4513528  
- GraphFlow：https://devpost.com/software/graphflow-release-safety-intelligence  
- SiliconYOLO 软硬交接门：https://devpost.com/software/assistantai  
- compass SDLC 人闸：https://github.com/dshakes/compass/blob/main/docs/09-sdlc.md  
- handoff-loop：https://github.com/itcodingtech/handoff-loop  
- DevBand：https://lablab.ai/submissions/r982lylic5k29ezr617dwkvb  
- 码上 2027 公开页（叙事）：https://www.cdiac.cn/article/detail?id=37677  

---

## 5. 讨论用短清单（可直接勾）

若只从 DELIVER 外部水位挑「更可能加分」且贴 Mira：

- [ ] **跨系统交货契约**：软件未到约定状态 = 未交货，下游硬拒（母题 1）  
- [ ] **阶段放行裁决 + 置信/原因**：规则算、Agent 讲（母题 2）  
- [ ] **建议/结算分栏对照戏**（母题 3，薄但省工期）  
- [ ] **交得出去的一页交付物**（母题 5，挂在上面某一条下）  
- [ ] 不做：多 Agent 分饰、纯聊天建单当创新、空 DAG 可视化当创新  
