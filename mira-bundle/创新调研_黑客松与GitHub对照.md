# 创新调研：黑客松获奖 / GitHub Agent 项目对照（再回答「什么才算新」）

> 位置：`E:\MET\Hackathon\docs\prepared\`  
> 日期：2026-12-01  
> 目的：用户觉得「红队门禁 / 等待链」仍偏平庸；用外部素材加压，找出更不平庸、仍可贴 Mira+DELIVER+两天 60% 的方向。  
> ①③ 原文另见：`创新候选_红队门禁与等待链.md`

---

## 1. 先承认：哪些已经「卷穿了」（再做就不叫创新）

在 GitHub / 黑客松里，下列叙事**几乎人人都在讲**，评委听觉疲劳：

| 已饱和方向 | 代表 |
|------------|------|
| 聊天建 Issue / ChatOps 填表 | 各类 Jira/Linear 助手 |
| 多角色 Agent（PM/Dev/QA 分饰） | MetaGPT、GPT-Pilot、无数 hackathon |
| 通用编码 Agent（Issue→PR） | OpenHands、SWE-agent、Devika、Copilot coding agent |
| 普通 HITL：确认卡片再写库 | HumanLayer、多数企业 Agent demo |
| 依赖/状态看板换皮 | Jira Roadmaps、各种 status page |
| 「我们用了 Qoder/Cursor」当创新 | 生态分可以，创新分不行 |

结论：  
**纯聊天建单、普通等待链卡片、预制三连击拦截**——相对上述清单，确实偏平庸。可做工程/生态，难撑 40 分创新主菜。

---

## 2. 获奖项目真正「新」在哪（素材）

### GlobePlanner（阿里云×Atlas，冠军）
- **点子**：行程建成 **DAG**；延误级联重算；**结算层确定性**（钱/账不能靠 LLM 幻觉）。  
- **新意**：不是「多 Agent 聊天」，而是 **Agentic 重规划 + Deterministic Settlement Gate**。  
- **对 Mira 的启示**：你们已有 `blocks` 级联 + `analysis_token` 乐观锁 + 不可变基线——这非常接近 Globe 的骨架，但**产品身份仍像 Jira**。若把叙事改成「软硬件交付 DAG + 确定性放行层」，比「红队按钮」更不平庸，且大量代码已存在。

### Gauntlet（UiPath AgentHack 大奖思路）
- 红方 Coach **每轮变异攻击**；打穿的攻击自动进入 **永久回归测试**；修复建议给人审，不自动瞎补丁。  
- **新意**：红队不是演示脚本，是 **「攻破 → 固化成测试资产」闭环**。  
- GitHub 同类：`eka1357/gauntlet`（攻到破 → 合成 policy-as-code → 再测证明）、`killerk3emstar/bouncer`（每次 tool call 过策略网关）、NeMo Agent Hardener。

### LORE（GitLab AI Hackathon 大奖）
- 组织知识多 Agent + router + **防环** + 测试堆很厚；评委评「像产品不像黑客松」。  
- **新意**：问题解决的是「人走知识走」，不是又一个助手。

### Bouncer / LLM Control Layer（HackYeah 等）
- 创新在 **控制面**：tool allowlist、参数约束、lethal trifecta、注入与动作分离拦阻。  
- **启示**：创新可以不在「多一个业务功能」，而在 **「Agent 每一次副作用都被契约卡住」**。

### 白泽（小鹏，业务人员×Qoder）
- 深领域风险因子 + Agent 处置；创新来自 **领域深度**，不是 UI 花活。  
- **启示**：Mira 的领域深点应是 **机电软硬协同约束**，不是通用 PM。

### CamTrace 等
- 物理世界副作用（机械臂）——与你们赛道不合，但说明：评委吃「真实世界咬合力」。

---

## 3. 对 ① 红队 / ③ 等待链 的加严判决

| 候选 | 相对外部水位 | 判决 |
|------|--------------|------|
| ① 预制三连击闯关 | 低于 Gauntlet / gauntlet 开源循环 | **平庸版红队**；除非加上「攻破→固化回归 / 变异攻击」 |
| ③ 等待链卡片 | 低于 Globe DAG 叙事与企业依赖图 | **平庸版可视化**；除非变成「交付 DAG + 确定性结算」的主界面隐喻 |

可以留作 Demo 润滑，**不宜再当创新主张的天花板**。

---

## 4. 更不平庸、仍可能两天切 60% 的方向（按推荐序）

### A. 「交付 DAG + 确定性结算层」（强烈建议重新锚定）
**主张**（学 GlobePlanner）：  
软硬件交付不是看板列，而是 **带跨系统谓词的 DAG**；Agent 只许提出改期/重排，**转测/会签放行/apply 必须是确定性结算**（字符串全等「待上机验证」、token、角色），LLM 不得直接改关键状态。

**为何不平庸**：把已有级联/门禁升维成赛场听得懂的架构口号；和冠军同构，但场景换成机电。  
**60%**：一张「交付 DAG」视图（用现有 blocks+Case）+ 明确标注 Settlement vs Suggestion + 一次 apply/一次转测对照。  
**赛期 Qoder 任务**：把结算层可视化/API 收口，并写进提交说明。

### B. 「攻破即测试资产」（红队升级版，学 Gauntlet）
**主张**：每次门禁拦截或红队成功绕过，一键 **晋升为永久 pytest/e2e**；仓库测试集随攻击变强。  
**为何比①强**：闭环是「安全/质量资产增长」，不是三次 409。  
**60%**：拦截事件 → 生成一条测试草稿 → 人确认写入 `tests/` 或竞赛 e2e。  

### C. 「Agent 副作用指纹门」（学 AgentOG / Bouncer 缩小版）
**主张**：待确认卡片绑定 **payload hash**；确认瞬间若参数被篡改/过期则拒绝；关键工具调用走「允许列表+参数契约」。  
**为何不平庸**：创新在控制论，不在业务表单。  
**60%**：只罩 `create_issue` / `cascade apply` / `transition` 三处之一。

### D. 「领域契约编译」（政策即代码）
口语/表单 → 一条可执行契约挂项目（如软件就绪谓词）；与 Bouncer 的 policy-as-code 同族，但挂在交付域。  
两天只做 **1 条契约 + 1 个强制点**，避免做成规则引擎大全。

### E. 不建议当主创新
- 再做一个编码 Agent / 多 Agent 分饰（OpenHands/MetaGPT 红海）  
- 只做聊天建单  
- 只做等待链美化  

---

## 5. 对「创新 40 分」的务实策略（修订）

1. **创新主张只选一个锋利句**（优先 A 或 B），路演反复锤。  
2. ①③ 若做，降级为 A/B 的 **演示道具**，不写进创新定义。  
3. 工程 30：旧闭环 + 能试异常。  
4. 生态 30：赛期 Qoder 必须对应 A/B 的可见 commit 与使用记录。  
5. 60% 够用：评委要的是 **sharp idea + 可指证切片**，不是做完平台。

---

## 6. 参考链接（便于你自己点开）

- GlobePlanner 报道：https://www.webintravel.com/globe-planner-wins-the-alibaba-cloud-x-atlas-agentic-ai-hackathon-at-wit-singapore/  
- GitLab LORE：https://about.gitlab.com/blog/gitlab-ai-hackathon-2026-meet-the-winners/  
- UiPath AgentHack / Gauntlet 思路：https://www.uipath.com/community-blog/community-news/agenthack-2026-winning-architectures  
- GitHub `eka1357/gauntlet`：https://github.com/eka1357/gauntlet  
- GitHub `killerk3emstar/bouncer`：https://github.com/killerk3emstar/bouncer  
- HITL hackathon showcase：https://sf.aitinkerers.org/hackathons/h_tV5wkIy3tdE/showcase  
- OpenHands（编码 Agent 红海参照）：https://github.com/OpenHands/OpenHands  

---

## 7. 待你拍板

在加压后，更值得当创新主菜的是：

- **A 交付 DAG + 确定性结算**（最贴 Mira 存量、最像冠军结构）  
- **B 攻破→回归资产**（最像「红队但不平庸」）  
- **C 副作用指纹门**（最小切片、控制面创新）

选定后，再写「两天 60% 范围盒」执行单。
