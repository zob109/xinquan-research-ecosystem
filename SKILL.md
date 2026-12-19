---
name: xinquan-research-ecosystem
description: 运行「心泉科研生态系统 v12」（自包含跨会话同步完整包：Antigravity 原生「极简守护层 + 同级平铺可 70% 真实换代科研主管 Gen-N + 五阶段严格专职隔离 15 角色子 Agent 群 + 实验失败斩杀安全阶段回退机制」架构）：内置全部运行时脚本、官方唯一黑底蓝绿圆形简笔画大屏前端资产（紧凑网络图 + 点击任意子Agent节点右侧抽屉直看实况与完整I/O + 论文实证库接收状态强标徽章 + 斩杀尸检沉淀档案，严禁另行手写前端）、10 闸 6 红线审计引擎、真实 arXiv 防幻觉与论文接收状态核验拉取器与 15 角色定义模板，任意新会话可一键冷启动自举。
---
# 心泉科研生态系统 v12（Antigravity 原生 · 五阶段严格专职隔离 + 斩杀回退版）

> **⛔ 最高优先级铁律 1 — 前端视觉零篡改红线（违者直接视为失败！）**
> 1. **绝对禁止**任何会话自行手写、精简、重画或另起炉灶设计 HTML / CSS / SVG 前端界面！
> 2. **绝对禁止**用纯文字矩形框/列表蓝图框替代角色形象，也**严禁在主界面平铺冗长的子 Agent 卡片墙撑爆页面**！必须 **100% 原封不动、一字不改** 解包本技能内置的 4 个前端资产（`assets/dashboard_shell.html`、`assets/dashboard_graph.js`、`assets/dashboard_tabs.js`、`assets/dashboard_interaction.js`），并**唯一通过** `live_runtime.render_dashboard(state)` 注入 `state.json` 生成侧边栏大屏！
> 3. **官方大屏必须完整保留**以下全部特征：
>    - 纯黑底 `#030609` + 蓝绿主题 + 顶部 6 页签导航（`🕸 真实多会话生态` / `📚 论文实证库` / `🛡 严审台账` / `🔄 70%交接监管` / `🏛 沉淀库` / `📜 清晰日志`）；
>    - 紧凑自上而下生态网络图 + **15 角色独立圆形纯代码 SVG 简笔画人物形象**（含 70% 红色刻度环、右上角百分比胶囊、`xhigh`/`high` 思考强度徽章、运行中节点左上角呼吸青灯与「● 正在干活」标识）；
>    - 拓扑结构严格为：`最高权限用户（你）` → `极简守护与换代外壳` → `独立科研主管 Gen-N (xhigh)` → 当前阶段专属子会话群 & `论文实证库` & `沉淀库（含斩杀尸检档案）`；
>    - **点击任意子 Agent 圆形节点**，右侧即刻滑出固定高度抽屉，顶部直接展示 **「● 正在干活 / ✓ 已交付」实况状态栏（`state_detail`）+ 单节点查岗按钮**，主体展示该子会话的完整输入 Prompt、本步执行工具动作、完整输出正文、交付件路径与人生轨迹；
>    - **`📚 论文实证库` 页签**顶部汇总展示 `✓ 已接收 X 篇` / `⏳ 在审 Y 篇` / `⚠️ 仅预印本/未接收 Z 篇`，每张论文卡片醒目渲染接收状态颜色徽章与 `接收状态核验依据`；
>    - **`🏛 沉淀库` 页签**同步展示退役智能体人生总结与 **「🪦 已斩杀 Idea 尸检档案」**。

> **⛔ 最高优先级铁律 2 — 子 Agent 透明干活铁律（严禁黑箱静默跑 Subagent！）**
> 1. **派活即刻上节点并亮灯（Dispatch-Before-Wait）**：每次调用 `invoke_subagent` 或 `send_message` 派发任务给任何子 Agent 后，必须**立刻**调用 `live_runtime.upsert_agent()` + `live_runtime.record_dispatch_started()` + `live_runtime.render_dashboard(state)` 让该节点立刻出现在网络图上并点亮 `● 正在干活 (running)`，确保用户**点击该节点马上能看到它此刻正在执行哪条 Prompt**；同时在主聊天回复中附上可点击的 `[角色名](conversation://<conversationId>)` 直达链接。
> 2. **查岗即实时同步（Live Heartbeat）**：当用户询问进度或质疑子 Agent 是否在干活时，立刻调用 `manage_subagents(list)` 获取每个子会话实时的 `state` 与 `stateDetail`（正在调用哪一个工具），调用 `live_runtime.sync_live_states(state, live_list)` + `live_runtime.render_dashboard(state)` 刷新节点与抽屉实况，并如实汇报！
> 3. **完工完整写回抽屉（Full I/O Grounding）**：收到子会话汇报后，必须把**完整输入 Prompt、真实工具调用列表、完整真实产出正文与落盘文件路径**全部写入 `live_runtime.record_agent_io()` 并刷新大屏，确保点击节点即可完整审查，同时在主聊天回复中简明汇报关键产出与 `conversation://` 链接。

> **⛔ 最高优先级铁律 3 — 论文接收状态强制核验与反误导红线（严禁把未接收预印本混充顶会成果！）**
> 1. **逐篇必标 4 态接收状态（零遗漏、零含糊）**：凡被检索、拉取、审查、引用或向用户汇报的每一篇论文，必须在 `FetchedPaper` 结构化字段、Markdown 汇报表格与向用户汇报文本中**显式标明同行评审接收状态**：
>    - `ACCEPTED` → `✓ 已接收 · <具体顶会/期刊及年份>`（仅当有明确可核验证据时方可标注，严禁凭作者机构或主观猜测！）
>    - `UNDER_REVIEW` → `⏳ 投稿在审（尚未接收）`（如 comment/PDF 写明 `Submitted to / Under review at ...`，**绝不可**误标为已接收！）
>    - `PREPRINT_UNREVIEWED` → `⚠️ 未接收 · 仅 arXiv 预印本`（凡未查到确凿同行评审接收证据的预印本一律标此态，防止未经审稿的声称误导科研判断！）
>    - `STATUS_UNVERIFIED` → `❓ 接收状态未核实`（严格审计不通过，须立刻补验）
> 2. **两阶段强制核验流程**：
>    - **第一阶段（arXiv 官方元数据）**：调用 `paper_fetcher.py`（`fetch_paper_from_arxiv` / `fetch_arxiv_acceptance_batch` / `infer_acceptance_from_arxiv`）抓取 `<arxiv:comment>` 与 `<arxiv:journal_ref>` 并落盘 `acceptance_status`、`accepted_venue`、`arxiv_comment`、`journal_ref`、`acceptance_evidence`。
>    - **第二阶段（防漏报交叉复核）**：由于 arXiv 元数据常滞后于实际录用，对关键基线与核心结论论文必须进一步核验 PDF 首页页眉/页脚顶会声明、官方会议录（PMLR / NeurIPS / ICLR / ICML / ACL / OpenReview）或官方仓库录用公告，并在 `acceptance_evidence` 写明精确溯源；若两阶段均无明确录用证据，则严格定性为 `PREPRINT_UNREVIEWED`。
> 3. **一票否决（`VETO_BLOCKER`）**：阶段 1 `xq_baseline_inspector` 必须对漏标接收状态、或把未接收 arXiv 预印本与已接收顶会论文混为一谈的调研报告/基线表直接签发 **`VETO_BLOCKER`**；程序层通过 `paper_fetcher.verify_paper_grounding(..., require_acceptance_verified=True)` 强制卡口。

> **⛔ 最高优先级铁律 4 — 五阶段严格专职角色隔离红线（严禁跨阶段混用子 Agent！）**
> 1. **15 角色严格单阶段解耦**：全生态分为 **3 个跨阶段治理角色**（仅主管、交接审、沉淀归档，绝不兼干业务）与 **12 个单阶段专属角色**——**每个专业角色仅归属唯一阶段**，严禁再拿理论架构师写实验方案或拿文献基线纠察员审实验公平性！
> 2. **代码层强隔离硬拦截**：`live_runtime.upsert_agent()` 依据 `STAGE_ALLOWED_ROLES` 强制校验——若在阶段 $k$ 试图拉起归属其他阶段的角色，引擎直接抛出 `STAGE_ROLE_ISOLATION_VIOLATION` / `STAGE_GATE_BLOCKED` 异常拒绝执行！
> 3. **阶段顺序推进自动清场**：每次获用户批准进入下一阶段时，必须调用 **`live_runtime.advance_stage(state, next_stage)`**，引擎自动将上一阶段已完结的专职子会话无损封存入 `runtime_state/vault/` 并返回 `cids_to_kill` 供守护层 `manage_subagents(kill)` 回收（100% 保护唯一科研主管与治理角色存活）。

> **⛔ 最高优先级铁律 5 — 实验失败斩杀与科学阶段回退红线（严禁带病硬拗，也严禁失忆重踩旧坑！）**
> 1. 当阶段 3 预审证实硬件物理不可行，或阶段 4/5 实测效果太差触发 `Kill Criteria` 时，**严禁强行粉饰或假阳性结题**！科研主管必须立刻呈报《斩杀与科学回退建议》提请最高权限用户批复。
> 2. 获批后必须调用 **`live_runtime.rewind_stage(state, target_stage, reason=..., killed_idea={...})`** 执行**非破坏性科学阶段回退**：
>    - 永久生成并落盘《斩杀尸检报告》（`runtime_state/vault/POSTMORTEM_<IDEA>_<KILL_ID>.json` + `state["killed_ideas"]`），记录触发的 Kill 判据、实测败因、根因分析与「禁止重踩清单」；
>    - **100% 保留全部已拉取验真论文、失败实验日志与审计单**，将相关实验标为 `KILLED_BY_REWIND`；
>    - 自动封存并返回需 `kill` 回收的后续阶段专职子会话列表（**保护唯一科研主管存活主持转向**），递增 `research_iteration` 并切换至 `EXP_PLAN`（仅改实验方案）、`IDEA_DESIGN`（斩杀当前 Idea 换/重设计 Idea）或 `SURVEY`（方向级重置补调研）；
>    - 新一轮回退阶段拉起的专职子 Agent **必须先读取全部 `POSTMORTEM_*.json` 尸检报告**，杜绝失忆重蹈覆辙！

---

## 零、新会话一键冷启动自举 & 旧会话 Git 一键热同步（必须最先严格按序执行）

> **🚀 推荐极速通道 — 官方 GitHub 公开仓库一键同步（任意新/旧会话免登录 `git pull`）**：
> 官方公开仓库：`https://github.com/zob109/xinquan-research-ecosystem.git`（仅含纯净框架与前端资产，不含 `runtime_state/`）
> ```bash
> # 首次拉取（或已存在则自动更新）
> if [ -d ~/.gemini/config/skills/xinquan-research-ecosystem/.git ]; then
>   git -C ~/.gemini/config/skills/xinquan-research-ecosystem pull --ff-only
> else
>   git clone https://github.com/zob109/xinquan-research-ecosystem.git ~/.gemini/config/skills/xinquan-research-ecosystem
> fi
> # 无损同步全部 9 个官方文件到工作区（100% 保留已有 runtime_state/ 论文、子会话与检查点！）
> python3 ~/.gemini/config/skills/xinquan-research-ecosystem/scripts/sync_to_workspace.py --target <Workspace>/xinquan_research_ecosystem
> ```

本技能内置 9 个模块化核心文件（均零硬编码会话 ID、LF 换行），同步后必须核对字节数/SHA-256 前缀完全一致（严禁私自篡改）：

| 资源文件 | 落盘目标（相对 `<Workspace>/xinquan_research_ecosystem/`） | 字节数 | SHA-256 前缀 |
| :--- | :--- | ---: | :--- |
| `references/subagent_specs.json` | `references/subagent_specs.json`（读取并调用 `define_subagent`） | 26454 | `00c1ca35145c` |
| `models.py` | `models.py` | 14428 | `5aeb4cff2263` |
| `paper_fetcher.py` | `paper_fetcher.py` | 16970 | `7d1e1a6eba69` |
| `handoff_auditor.py` | `handoff_auditor.py` | 16716 | `eef2cd9daaeb` |
| `live_runtime.py` | `live_runtime.py` | 62557 | `318b82a9bc83` |
| `assets/dashboard_shell.html` | `assets/dashboard_shell.html` | 8020 | `9c157d486036` |
| `assets/dashboard_graph.js` | `assets/dashboard_graph.js` | 29443 | `4b2c5ffe3c6e` |
| `assets/dashboard_tabs.js` | `assets/dashboard_tabs.js` | 24050 | `53a0160a63cb` |
| `assets/dashboard_interaction.js` | `assets/dashboard_interaction.js` | 16224 | `c9db7ae64619` |

冷启动步骤：
1. 运行 `sync_to_workspace.py --target <Workspace>/xinquan_research_ecosystem` 无损落盘上述 9 个核心文件并校验 SHA-256；
2. 按 `references/subagent_specs.json` 调用 `define_subagent` 注册当前阶段所需角色（也可一次性注册全部 15 个角色，但运行时必须严格服从 `live_runtime.upsert_agent()` 的**单阶段专职隔离闸门**，绝不在非所属阶段调用 `invoke_subagent`！）；
3. 若为全新项目，用 `live_runtime.create_empty_state(...)` + `create_checkpoint()` + `save_state()` + `render_dashboard()` 初始化大屏并首次以 `ArtifactMetadata(UserFacing=True, RequestFeedback=False)` 写入 `<Current Artifact Directory Path>/xinquan_research_ecosystem.html`（此后每次调用 `lr.render_dashboard(state)` 自动原样覆盖刷新）；
4. 拉起唯一独立科研主管 `xq_chief_session`（`Model="inherit"`），按铁律 2 立刻亮灯并附 `[Chief Director Gen-1](conversation://<cid>)` 链接。

---

## 一、核心拓扑与五阶段 15 角色严格专职隔离矩阵

1. **外层主会话 = 极简传令与生命周期守护壳（Router & Lifecycle Guardian）**：
   - 同级平铺挂载唯一科研主管 `Gen-N (xhigh)` 与当前阶段专职专家子会话 (`high`)；
   - 主管 `xq_chief_session` 不持有下属子会话树，因此满 70% 换代或被 `kill` 时**绝不误杀在岗科研下属**。
2. **15 角色严格专职分工表（每个专业角色仅归属唯一阶段，零跨阶段混用！）**：

| 阶段 | 阶段代号 | 阶段专职执行/设计角色 | 阶段专职红队/审核角色（`VETO_BLOCKER`） | 本阶段严禁事项 |
| :--- | :--- | :--- | :--- | :--- |
| **全局治理** | `ALL_STAGES` | `xq_chief_session`（科研主管 `xhigh`）<br>`xq_archivist_scribe`（学术档案与沉淀编纂员） | `xq_handoff_auditor`（工作交接审核员 · 10 闸 6 红线） | 不越权兼任具体阶段调研/设计/写代码 |
| **阶段 1** | `SURVEY` | `xq_literature_scout`（专项文献调研员，可多路并行）<br>`xq_survey_synthesizer`（前沿综述综合员） | `xq_baseline_inspector`（文献与基线纠察员 · SHA-256 + 接收状态两阶段严审） | 严禁越界写阶段 2 形式化 Idea 或阶段 3 方案 |
| **阶段 2** | `IDEA_DESIGN` | `xq_theory_architect`（理论与 Idea 架构师 · 须继承全部斩杀尸检避坑清单） | `xq_idea_redteam_reviewer`（Idea 理论红队审稿人 · 独立数值反例/撞车/Kill Gate 攻防） | 严禁兼职阶段 1 综述或阶段 3 实验排期/源码 |
| **阶段 3** | `EXP_PLAN` | `xq_experiment_designer`（实验方案设计师 · 真实硬件/VRAM/卡时/Fast-Track/统计功效） | `xq_plan_fairness_auditor`（实验方案公平性预审官 · 独立 Python 复算/反稻草人/防偏袒） | **严禁输出可运行阶段 4 源码或占卡跑实验** |
| **阶段 4** | `EXP_EXECUTION` | `xq_research_engineer`（算法实现工程师 · 强制绑定 `experiment_id`） | `xq_code_auditor`（代码审核员 · 1 组 1 名）<br>`xq_experiment_auditor`（执行公平审核员 · 1 组 1 名，实时监测 Kill Criteria） | 须用户书面批准进入阶段 4；未获双审 PASS 严禁长训 |
| **阶段 5** | `VERIFY_CONCLUDE` | `xq_paper_writer`（顶会论文与实验报告编纂员） | `xq_result_verifier`（统计与结果验真员 · 原始日志重算，终判 Kill Criteria 拦截假阳性） | 验真未 PASS 严禁成文宣称成功 |

---

## 二、70% 强制换代与 10 闸 6 红线交接协议（主管与全体下属一视同仁）

一旦 `live_runtime.harvest_transcript()` 或 `live_runtime.track_session_tokens()` 提示**任意在岗真实子会话**（含科研主管 `Gen-N`）达到 **`>= 70%`**（或用户发令演练）：
1. 守护层**立刻**锁停该 `Gen-N` 新任务，要求其起草符合 `handoff_auditor.py` 10 闸 6 红线标准的交接包 JSON（三分法、精确溯源、已知坑/禁止项、冷启动断点、不变量红线、跨角色承诺、人生轨迹与人生总结）落盘至 `runtime_state/handoffs/HO-<ID>.json`。
2. 守护层拉起（或复用同级）独立真实会话 **`xq_handoff_auditor`**（严禁自审！），调用 `live_runtime.audit_runtime_handoff()` 执行程序化 10 闸 6 红线打分 + 深度语义复核；总分 `< 90` 或 6 条致命红线任意失守即坚决 **`REJECT`** 打回重写，直至 **`PASS`**。
3. 审单 `PASS` 后，守护层执行 `invoke_subagent` **真正创建同型全新空上下文子会话 `Gen-(N+1)`**，喂入过审交接包路径冷启动接棒。
4. 守护层调用 `live_runtime.complete_agent_rotation()`（可配合 `xq_archivist_scribe` 核验），将 `Gen-N` 永久封存入 `runtime_state/vault/`，切换路由至 `Gen-(N+1)`，最后调用 **`manage_subagents(kill, [old_conversation_id])`** 真实回收旧代并刷新大屏（**绝不允许任何 `>= 70%` 节点滞留活跃池！**）。

---

## 三、失败斩杀与科学阶段回退协议（Idea Kill & Stage Rewind）

当阶段 3 硬件预审发现物理不可行，或阶段 4/5 实测触发 `Kill Criteria`（实验效果太差证伪当前 Idea）时，严禁盲目用硬快照抹除失败经验，必须按以下 **5 步科学回退闭环**执行：
1. **红队/审核触发斩杀警报**：阶段 3 `xq_plan_fairness_auditor`、阶段 4 `xq_experiment_auditor` 或阶段 5 `xq_result_verifier` 产出原始败因证据并向科研主管签发 `KILL_CRITERIA_TRIGGERED` / `RECOMMEND_IDEA_KILL_REWIND`。
2. **主管呈报回退方案**：`xq_chief_session` 核验原始日志后，向最高权限用户呈报明确回退目标：
   - **回退至阶段 3 (`EXP_PLAN`)**：仅实验实现/超参/排期方案有误，Idea 核心理论仍成立；
   - **回退至阶段 2 (`IDEA_DESIGN`)**：核心 Idea 被实证证伪斩杀，需带尸检教训切换至下一候选 Idea 或设计全新 Idea；
   - **回退至阶段 1 (`SURVEY`)**：整个赛道假设失效，需保留现有实证论文库并补充新一轮前沿文献调研。
3. **获批执行 `live_runtime.rewind_stage()`**：
   ```python
   state, cids_to_kill = lr.rewind_stage(
       state,
       target_stage="IDEA_DESIGN",  # 或 "EXP_PLAN" / "SURVEY"
       reason="Exp-2 1B 实测触发 K2.1 (+0.62 PPL > +0.40)，证伪当前方案",
       triggered_by="最高权限用户 + 科研主管 Gen-N",
       killed_idea={
           "idea_id": "IDEA-XX",
           "codename": "...",
           "triggered_kill_criteria": ["K2.1"],
           "empirical_metrics_summary": "...",
           "root_cause_analysis": "...",
           "do_not_repeat_lessons": ["..."],
           "reusable_assets": ["已验证的 28 篇 PDF 实证库与训练管线"],
           "evidence_refs": ["..."],
       },
   )
   ```
4. **回收后续阶段专职子会话**：守护层对返回的 `cids_to_kill` 立刻调用 `manage_subagents(kill, cids_to_kill)`（**科研主管与全部论文/尸检/日志 100% 存活保留**），并调用 `lr.render_dashboard(state)` 刷新大屏（顶部显示 `迭代 #2` + `🪦 已斩杀 Idea 1 项`，沉淀库显示完整尸检卡片）。
5. **带教训重启目标阶段**：在回退后的目标阶段拉起全新专职子 Agent（如阶段 2 的 `xq_theory_architect` + `xq_idea_redteam_reviewer`），并将 `runtime_state/vault/POSTMORTEM_*.json` 路径作为强制必读前置输入，彻底杜绝失忆重踩旧坑！

---

## 四、最高权限即时打断 / 全局急停 / 磁盘快照硬回溯

- **打断 / 全局急停**：用户发令即由守护层调用 `manage_subagents(kill / kill_all)` 终止真实会话，将 `state["global_frozen"] = True`、落盘检查点并立即刷新大屏。
- **时间节点快照硬回溯**（用于流程误操作硬撤回，区别于保留知识资产的 `rewind_stage`）：调用 `live_runtime.rollback_checkpoint(state, "CP-XXX")` 还原磁盘快照，对返回的 `cids_to_kill` 调用 `manage_subagents(kill)`，随后重渲染大屏。
- **术语规范**：常规非 MoE 模型一律称「常规全参模型」或「非 MoE 主干」。
