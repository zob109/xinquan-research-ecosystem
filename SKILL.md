---
name: xinquan-research-ecosystem
description: 运行「心泉科研生态系统 v13.8」（自包含跨会话同步完整包：Antigravity 原生「极简守护层 + 同级平铺可 70% 真实换代科研主管 Gen-N + 七阶段严格专职隔离 18 角色子 Agent 群〔新增独立训练速度极致压缩/算子优化阶段 `PERF_OPT`；铁律 6 全链路事件驱动非阻塞 DAG 调度 + SSH 防静默死挂看门狗；主管及阶段 2/3 构思角色 `inherit`，其余默认推荐 `Gemini Helium (XHigh)`〕 + 零闪烁纯只读 2.5s 上下文热更新与 `>=600s` 停滞预警服务 `live_context_watcher.py` + 蓝色常驻免生命周期换代联网外援专家 Codex（默认 `codex --search exec -s read-only`、`gpt-6.3-astra` / 全局默认 `high` 可切回 `max`：阶段 1–7 全部必过出口闸门 + `SURVEY_SEARCH_PLAN` 联网扩检索 + `PERF_STRATEGY`/`PERF_OPT_REVIEW` 极致提速与算子验收 + `PERF_OPT`→`EXP_EXECUTION` 跨阶段 SHA-256 防偷改锁 + 阶段 4/5/6 逐实验组隔离 + 10 轮返修熔断用户仲裁 + 讨论/送审彻底解耦）」）：内置全部 10 个核心脚本与官方唯一黑底蓝绿圆形简笔画大屏前端资产，严禁另行手写前端。
---
# 心泉科研生态系统 v13.8（Antigravity 原生 · 七阶段严格专职隔离 + 全链路非阻塞 DAG 调度 + 全阶段联网蓝色外援）

> **⛔ 最高优先级铁律 1 — 前端视觉零篡改红线（违者直接视为失败！）**
> 1. **绝对禁止**任何会话自行手写、精简、重画或另起炉灶设计 HTML / CSS / SVG 前端界面！
> 2. **绝对禁止**用纯文字矩形框/列表蓝图框替代角色形象，也**严禁在主界面平铺冗长的子 Agent 卡片墙撑爆页面**！必须 **100% 原封不动、一字不改** 解包本技能内置的 4 个前端资产（`assets/dashboard_shell.html`、`assets/dashboard_graph.js`、`assets/dashboard_tabs.js`、`assets/dashboard_interaction.js`），并**唯一通过** `live_runtime.render_dashboard(state)` 注入 `state.json` 生成侧边栏大屏！
> 3. **官方大屏必须完整保留**以下全部特征：
>    - 纯黑底 `#030609` + 蓝绿主题 + 顶部 6 页签导航（`🕸 真实多会话生态` / `📚 论文实证库` / `🛡 严审台账` / `🔄 70%交接监管` / `🏛 沉淀库` / `📜 清晰日志`）；
>    - 紧凑自上而下生态网络图 + **18 角色独立圆形纯代码 SVG 简笔画人物形象**（含 70% 红色刻度环、右上角百分比胶囊、`xhigh`/`high` 思考强度徽章、运行中节点左上角呼吸青灯与「● 正在干活」标识）；
>    - 拓扑结构严格为：`最高权限用户（你）` → `极简守护与换代外壳` → `独立科研主管 Gen-N (xhigh)` → 当前阶段专属子会话群 & `论文实证库` & `沉淀库（含斩杀尸检档案与灰阶可折叠已探索斩杀分支）`；
>    - **已斩杀实验分支灰阶折叠保留探索脉络**：被阶段回退（`KILLED_BY_REWIND`）或局部止损（`KILLED_BRANCH`）斩杀的实验绝不抹除，默认收起为沉淀库旁低饱和度灰阶节点 `🪦 已探索斩杀(N)`，工具栏可一键切换展开为灰阶虚线实验框，点击直达沉淀库尸检档案；
>    - **点击任意子 Agent 圆形节点**，右侧即刻滑出固定高度抽屉，顶部直接展示 **「● 正在干活 / ✓ 已交付」实况状态栏（`state_detail`）+ 单节点查岗按钮**与原生精确 API Token 水位（含平台隐式压缩掉崖预警），主体展示该子会话的完整输入 Prompt、本步执行工具动作、完整输出正文、交付件路径与人生轨迹；
>    - **`📚 论文实证库` 页签**顶部汇总展示 `✓ 已接收 X 篇` / `⏳ 在审 Y 篇` / `⚠️ 仅预印本/未接收 Z 篇`，每张论文卡片醒目渲染接收状态颜色徽章与 `接收状态核验依据`；
>    - **`🏛 沉淀库` 页签**同步展示 **「🪦 已斩杀 Idea 尸检档案」**、**「↩ 科学阶段回退时间线」**与退役智能体人生总结。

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
> 3. **一票否决（`VETO_BLOCKER`）与验真入库**：阶段 1 `xq_baseline_inspector` 必须对漏标接收状态、或把未接收 arXiv 预印本与已接收顶会论文混为一谈的调研报告/基线表直接签发 **`VETO_BLOCKER`**；程序层统一通过 **`live_runtime.register_paper(state, paper, require_acceptance_verified=True)`**（内置调用 `paper_fetcher.verify_paper_grounding()` + 去版本号去重）强制卡口入库。

> **⛔ 最高优先级铁律 4 — 七阶段严格专职角色隔离与全链路运行时硬锁红线（严禁跨阶段混用、自签 PASS、绕开审核或假换代！）**
> 1. **18 角色严格单阶段解耦**：全生态分为 **3 个跨阶段治理角色**（唯一主管、工作交接审核员、学术档案与沉淀编纂员，绝不兼干业务）与 **15 个单阶段专属角色**——**每个专业角色仅归属唯一阶段**，严禁跨阶段混用！
> 2. **全链路代码级硬拦截**：`live_runtime.upsert_agent()`、`record_dispatch_started()`、`register_audit()`、`advance_stage()`、`conclude_research()`、`retire_completed_agent()`、`audit_runtime_handoff()`、`complete_agent_rotation()`、`kill_experiment()` 与 `rewind_stage()` 在代码层硬锁：
>    - `ECOSYSTEM_FROZEN`：全局急停冻结态严禁建节点、派活、入库论文、注册/斩杀实验、签审计、10 闸交接审计、换代、推阶段、结题或无 `unfreeze=True` 回退；
>    - `SINGLETON_ROLE_VIOLATION` & `ROUTER_CONVERSATION_ISOLATION_VIOLATION` / `DUPLICATE_CONVERSATION_ID_VIOLATION` / `ROTATION_REUSED_OLD_CONVERSATION_ID`：唯一主管单例不可并存；严禁子 Agent 复用外层守护壳 `router_conversation_id`，严禁两活跃角色共用同一 `conversation_id` 伪装双审，换代严禁复用旧代 `conversation_id` 假换代；
>    - `STAGE_ROLE_ISOLATION_VIOLATION` / `STAGE_GATE_BLOCKED` / `AGENT_INACTIVE_OR_KILLED`：跨阶段建节点、向残留旧阶段节点或已终止死节点派活一律硬拦截；
>    - `AUDITOR_ROLE_REQUIRED_FOR_STAGE` / `INVALID_AUDIT_VERDICT`：仅本阶段专职审稿官（`STAGE_AUDITOR_ROLES[stage]`）可签发官方审计单（彻底堵死作者/设计师伪造 PASS）；严审覆写按**时间新→旧 + `(audit_track, experiment_id)`** 精确隔离（旧 PASS 绝不吞掉更新 VETO，`EXP-2` 过审绝不误消 `EXP-1` 否决）；
>    - `STAGE_EXIT_DUAL_AUDIT_INCOMPLETE` / `STAGE4_EXPERIMENT_AUDIT_INCOMPLETE` / `STAGE4_NO_SURVIVING_EXPERIMENTS`：阶段 4/5/6 (`CODE_IMPL` / `PERF_OPT` / `EXP_EXECUTION`) 出口硬锁要求**每个存活实验组**齐备本阶段专职审核员 PASS 放行单（全部实验已斩杀时禁止空手推进，必须 `rewind_stage()`）；
>    - `STAGE5_VERIFIER_GATE1_REQUIRED` / `STAGE5_DUAL_GATE_INCOMPLETE`：阶段 7 (`VERIFY_CONCLUDE`) 未获 `xq_result_verifier` 有效第一闸 `RESULT_VERIFICATION PASS` 前严禁派发 `xq_paper_writer` 成文；结题必须调用 **`live_runtime.conclude_research(state, ...)`** 核验第一闸 + 第二闸 `FINAL_MANUSCRIPT_AUDIT PASS` 双闸全通过；
>    - `CONTEXT_70PCT_HARD_LOCK`：任意节点达 `>= 70%`（由真实 `PLANNER_RESPONSE` 精确 API Token 测算）后，严禁继续派发科研业务任务（仅允许 `is_handoff_draft_task=True` 起草 10 闸交接包）；
>    - `HANDOFF_AUDIT_REQUIRED_FOR_NEXT_GEN` / `HANDOFF_AUDIT_REQUIRED_FOR_REPLACEMENT`：严禁绕开 `xq_handoff_auditor` 直接偷开 `generation >= 2` 继任者，也严禁把满 70% 前任直退入库后伪装 `Gen-1` 偷开同阶段同岗替代节点（必须先经 `audit_runtime_handoff()` 获 `PASS` 并走 `complete_agent_rotation()`！）；
>    - `ARCHIVIST_SCRIBE_REQUIRED` / `LIFE_SUMMARY_INCOMPLETE` + `POSTMORTEM_INJECTION_REQUIRED`：**严禁直接调用内部 `_archive_agent_to_vault()` 糊弄业务结项退役**！一次性完工退役必须调用公开 `retire_completed_agent(..., archivist_agent_id=...)` 经在岗活跃 `xq_archivist_scribe` 核验真实非空人生总结落盘；存在历史《斩杀尸检报告》时，阶段 2/3 派活必带尸检避坑引用。
> 3. **阶段顺序推进多轮严审门控与自动清场**：每次获用户批准进入下一阶段时，必须调用 **`live_runtime.advance_stage(state, next_stage)`**，引擎先核验本阶段所有未闭环 `VETO_BLOCKER`/`REJECT` 已清零且存在全部必审角色 `PASS` 终裁（兼容 `R1 VETO → R2 PASS` 多轮覆写链，且已斩杀实验分支不阻塞存活分支），再自动封存上一阶段专职节点并返回 `cids_to_kill` 供守护层回收（100% 保护唯一科研主管与治理角色存活）。

> **⛔ 最高优先级铁律 5 — 实验失败斩杀、局部止损与科学阶段回退红线（严禁带病硬拗，也严禁无尸检弃坑或失忆重踩旧坑！）**
> 1. **阶段 4/5/6 单分支局部止损**：若 `CODE_IMPL` / `PERF_OPT` / `EXP_EXECUTION` 并行运行多个里程碑实验组、仅某一条分支触发 Kill 线，调用 **`live_runtime.kill_experiment(state, exp_id, reason=..., postmortem={...})`** 仅斩杀并置灰折叠该分支（回收该组专属子会话），其余并行实验与当前阶段进度 100% 保留。
> 2. **整路证伪与强制尸检科学回退**：当阶段 3 硬件预审或阶段 4/5/6/7 实测证伪当前 Idea 时，获最高权限用户批复后调用 **`live_runtime.rewind_stage(state, target_stage, reason=..., killed_idea={...})`** 执行非破坏性科学回退：
>    - **强制尸检闸门**：凡从阶段 3/4/5/6/7 跨阶段退回 `IDEA_DESIGN` / `SURVEY`（非 `rewind_kind='SCOPE_RESET'`），代码硬性要求传入完整 `killed_idea`（`idea_id` / 失败指标 / `root_cause_analysis` / `do_not_repeat_lessons`），永久原子落盘 `runtime_state/vault/POSTMORTEM_<IDEA>_<KILL_ID>.json`；
>    - **100% 保留资产 + 灰阶保留探索轨迹**：保留全部已核验论文、审计单与科研主管存活；挂起实验标为 `KILLED_BY_REWIND` 并在大屏自动置灰折叠（不抹除探索痕迹）；先写 `stage_rewinds` 再原子落盘检查点 `CP-XXX`；
>    - **防死循环熔断预警**：累计斩杀 `>= 2` 项或回退 `>= 3` 次自动拉响 `REWIND_CIRCUIT_BREAKER_ALERT`，提醒升级回退阶段 1 或人工战略复盘；
>    - **强制防失忆继承**：回退后新一轮阶段 2/3 派活受 `POSTMORTEM_INJECTION_REQUIRED` 硬门禁保护，杜绝失忆重蹈覆辙！

> **⛔ 最高优先级铁律 6 — 全链路事件驱动非阻塞 DAG 调度与远程命令防静默死挂看门狗（All-Non-Blocking Pipeline Law，严禁跨分片“等齐再推”！）**
> 1. **接口最小先行解耦（Two-Phase Unblock）**：凡存在共享 ABI/接口的模块，先交付并冻结最小接口立即回报放飞全部下游并发编码，再继续收尾自身其余文件，严禁做完整包才解封下游。
> 2. **开发 → 内部审稿非阻塞（Audit-on-Shard-Ready）**：任意互斥分片或无依赖子模块一完成自测交付（如阶段 5 的 E3→A2、E4+E5→A3），**下一轮立刻拉起对应内部红队/等价审核官开审**，严禁等其他无关工程师全部完工才一起开审！
> 3. **内部过审 → 外援槽位非阻塞（Stream-on-RedTeam-PASS）**：任意槽位对应的内部审核一签 `PASS`，**下一轮立刻用 `prepare_and_mark_slot_async()` + 后台 `run_external_slot_async.py` 非阻塞点亮该外援槽位开审**，严禁攒齐 3 槽内部审核再统一送审。
> 4. **外援认可 → 单槽立刻沉淀退役非阻塞（Retire-on-Slot-Approve）**：任意外援槽位一获 `APPROVE`（且零 `STALE`），立刻并发派发空闲 `xq_archivist_scribe` 归档并回收该槽已完工子智能体，严禁等 3/3 全票后扎堆清理。
> 5. **多份治理/返修全并行**：多份 10 闸交接单、沉淀档案与跨槽返修必须通过 `pick_governance_agent(..., exclude_ids=...)` 与独立工程师工位同步并发处理，绝不串行排队。
> 6. **远程 SSH/GPU 防静默死挂硬规矩 & 停滞救援**：
>    - 阶段 4/5/6 执行与审核角色凡执行远程 `ssh` / `scp` 命令，**必须**携带 `-o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3`、使用无缓冲 `python -u`，并在异步执行时显式设置合理 `NotificationTimeoutSeconds`（默认 `180–300s`），彻底杜绝 TCP 静默断连后无输出空挂数十分钟；
>    - 守护层/主管若发现任一 `running` 子会话超过 `8–10` 分钟无新事件推进（或大屏只读看门狗提示 `⚠ 停滞 Xm`），必须主动 `manage_subagents(list)` + 查其后台任务日志并立即 `send_message` 唤醒解死锁。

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
> # 无损同步全部 10 个官方文件到工作区（100% 保留已有 runtime_state/ 论文、子会话与检查点！）
> python3 ~/.gemini/config/skills/xinquan-research-ecosystem/scripts/sync_to_workspace.py --target <Workspace>/xinquan_research_ecosystem
> ```

本技能内置 10 个模块化核心文件（均零硬编码会话 ID / 用户名、LF 换行），同步后必须核对字节数/SHA-256 前缀完全一致（严禁私自篡改）：

| 资源文件 | 落盘目标（相对 `<Workspace>/xinquan_research_ecosystem/`） | 字节数 | SHA-256 前缀 |
| :--- | :--- | ---: | :--- |
| `references/subagent_specs.json` | `references/subagent_specs.json`（读取并调用 `define_subagent`） | 42182 | `3a354e5b3055` |
| `models.py` | `models.py` | 15737 | `9d76794654bb` |
| `paper_fetcher.py` | `paper_fetcher.py` | 23973 | `b51cbe40983e` |
| `handoff_auditor.py` | `handoff_auditor.py` | 22024 | `a184924c016d` |
| `external_expert.py` | `external_expert.py`（本地 Codex CLI `gpt-6.3-astra` 只读外援会诊，全局默认 `effort="high"` 可切回 `"max"`） | 59362 | `e71c11aee363` |
| `live_runtime.py` | `live_runtime.py` | 313532 | `c08121171f84` |
| `assets/dashboard_shell.html` | `assets/dashboard_shell.html` | 8409 | `fa953de35a99` |
| `assets/dashboard_graph.js` | `assets/dashboard_graph.js` | 75245 | `6e664a69fdd8` |
| `assets/dashboard_tabs.js` | `assets/dashboard_tabs.js` | 53053 | `e54f867bca5d` |
| `assets/dashboard_interaction.js` | `assets/dashboard_interaction.js` | 45820 | `a6234587a9c3` |

> 同步脚本 `scripts/sync_to_workspace.py` 同时自动无损同步流式异步 CLI 与零闪烁只读监听服务：`scripts/run_external_slot_async.py`（`9022 B` / SHA-256 前缀 `3269c506a8e2`）、`scripts/live_context_watcher.py`（`15343 B` / SHA-256 前缀 `73170cfd69d6`）。

冷启动 / 新会话接管步骤（必须严格按分支执行）：
1. 运行 `sync_to_workspace.py --target <Workspace>/xinquan_research_ecosystem` 无损落盘上述 10 个核心文件并校验 SHA-256；
2. 按 `references/subagent_specs.json` 调用 `define_subagent` 注册当前阶段所需角色（也可一次性注册全部 18 个角色，但运行时必须严格服从 `live_runtime.upsert_agent()` 的**单阶段专职隔离闸门**，绝不在非所属阶段调用 `invoke_subagent`！）；
3. **分支 A（全新项目）**：用 `live_runtime.create_empty_state(...)` + `create_checkpoint()` + `save_state()` + `render_dashboard()` 初始化大屏并首次以 `ArtifactMetadata(UserFacing=True, RequestFeedback=False)` 写入 `<Current Artifact Directory Path>/xinquan_research_ecosystem.html`；
4. **分支 B（新会话接管已有工作区 / 从旧 v10/v11 快照恢复 — 必做，杜绝旧基线纠察员与旧侦察员残留！）**：
   - 先调用 `st = lr.load_state()`（内置 `auto_sanitize=True` 自动清理跨阶段与 `FROZEN_KILLED` 历史节点）；
   - 如需从历史检查点（如 `CP-022`）起步，先调用 `st, _ = lr.rollback_checkpoint(st, "CP-XXX")`（已内置自动清理旧阶段遗留节点）；
   - **必须紧接着调用 `st = lr.adopt_workspace_in_new_session(st, router_conversation_id=<当前会话ID>, artifact_dir=<当前制品目录>, live_subagents=manage_subagents(list), unfreeze=True)`**：一次性把前序会话/云端所有不可达旧子会话无损封存入 `vault/`（100% 保留全部实证论文、严审单与尸检报告），随后 `lr.render_dashboard(st)`，确保主图 **0 旧会话幽灵节点**！
5. 拉起本会话全新的唯一独立科研主管 `xq_chief_session`（`Model="inherit"`），按铁律 2 立刻亮灯并附 `[Chief Director Gen-1](conversation://<cid>)` 链接。
6. **启动零闪烁纯只读实时上下文热更新服务（`IsDaemon=true` 常驻拉起）**：
   - 大屏首次渲染后，以 `run_command(..., IsDaemon=true)` 常驻启动：
     `python <Workspace>/xinquan_research_ecosystem/scripts/live_context_watcher.py --workspace <Workspace>/xinquan_research_ecosystem --port 18765`
   - 若多项目并发导致 `18765` 被占用，脚本会自动绑定 OS 空闲端口并将真实 URL 写入 `runtime_state/live_context_watcher.endpoint`（`render_dashboard()` 自动注入 `live_ctx_endpoint`；亦支持 `--port 0` 强制自动选口）；
   - 服务**纯只读**：每 2.5s 增量读取活跃子智能体 `transcript.jsonl` 并通过 `/live_ctx.json`（带 CORS）供前端原位补丁更新 SVG 进度环/百分比/Token 文本，同时计算 `idle_sec = now - transcript_mtime`，对 `live_state == "running"` 且 `idle_sec >= 600` 秒无新步记录的节点输出 `stalled: true, idle_sec: <int>`，前端原位高亮 `⚠ 停滞 Xm` 并在恢复写入后自动还原；**绝不写 `state.json`、绝不建 `.lock`、绝不重写 `.html`**（消除整页闪烁与 Windows `WinError 5` 锁冲突）。
7. **默认模型分层提速规范**：
   - 唯一科研主管（`xq_chief_session`）与阶段 2 Idea（`xq_theory_architect`）/ 阶段 3 Plan（`xq_experiment_designer`）构思类角色：保持 `Model="inherit"`（强推理主模型，如 Gemini 4 Neon）；
   - 其余工程实现、算子优化、代码/等价/实验审核、文献抓取以及 3 对治理席位（`xq_handoff_auditor` / `xq_archivist_scribe`）：默认推荐 `Model="Gemini Helium (XHigh)"`（兼顾高精度与显著提速；`live_runtime.upsert_agent()` 会通过 `_infer_effort_from_model()` 自动推断真实 `thinking_effort`，大屏在 `● 干活` 态同样保留真实模型名）；
   - 蓝色常驻外援 Codex：默认全局 `state["external_expert_model"]="gpt-6.3-astra"` 与 `state["external_expert_effort"]="high"`（可随时按需切回 `"max"`），历史审稿日志忠实保留当轮实际使用的 `effort`。

---

## 一、核心拓扑与七阶段 18 角色严格专职隔离矩阵

1. **外层主会话 = 极简传令与生命周期守护壳（Router & Lifecycle Guardian）**：
   - 同级平铺挂载唯一科研主管 `Gen-N (xhigh)` 与当前阶段专职专家子会话 (`high`)；
   - 主管 `xq_chief_session` 不持有下属子会话树，因此满 70% 换代或被 `kill` 时**绝不误杀在岗科研下属**；
   - **按需并行多开（仅主管单例，其余本阶段角色数量不限！）**：科研主管可根据任务体量与并行度自由申请拉起 N 个同角色并行子会话（不同 `agent_id` + 不同 `scope_tag`；阶段 4/5/6 亦可在同一 `experiment_id` 下按模块/算子/审稿维度多开），守护壳须按主管调度令同级并发拉起；单次子任务建议控制在 10–15 步内落盘汇报，避免单轮吃满 512K 平台强压。
2. **18 角色严格专职分工表（每个专业角色仅归属唯一阶段，零跨阶段混用！阶段 1–7 出口均必过蓝色联网外援 Codex）**：

| 阶段 | 阶段代号 | 阶段专职执行/设计角色 | 阶段专职红队/审核角色（`VETO_BLOCKER`） | 蓝色联网外援（`codex --search exec -s read-only`） |
| :--- | :--- | :--- | :--- | :--- |
| **全局治理** | `ALL_STAGES` | `xq_chief_session`（科研主管 `xhigh` · 单例锁）<br>`xq_archivist_scribe`（档案与沉淀编纂员 · **默认 3 席并行池**） | `xq_handoff_auditor`（工作交接审核员 · **默认 3 席并行池** · 10 闸 6 红线） | **3 槽位并发分片全票池**（`expert_slot=1/2/3`，免换代 · 出口闸门须 **3/3 全票 `APPROVE`** · `DISCUSSION` 独立保留） |
| **阶段 1** | `SURVEY` | `xq_literature_scout`（专项文献调研员）<br>`xq_survey_synthesizer`（前沿综述综合员） | `xq_baseline_inspector`（文献与基线纠察员 · `%PDF` + SHA-256 + 接收状态） | `SURVEY_SEARCH_PLAN`（联网扩检索）<br>**必过 `SURVEY_REVIEW`**（严审综述与漏检基线） |
| **阶段 2** | `IDEA_DESIGN` | `xq_theory_architect`（理论与 Idea 架构师 · 继承尸检避坑） | `xq_idea_redteam_reviewer`（Idea 理论红队审稿人 · 数值反例/撞车查重） | `IDEA_DISCUSSION`（头脑风暴）<br>**必过 `IDEA_REVIEW`**（联网查重与理论审查） |
| **阶段 3** | `EXP_PLAN` | `xq_experiment_designer`（实验方案设计师 · 禁输出源码） | `xq_plan_fairness_auditor`（实验方案公平性预审官） | **必过 `PLAN_REVIEW` + `CONFIG_REVIEW`** |
| **阶段 4** | `CODE_IMPL` | `xq_research_engineer`（算法实现工程师 · 绑 `experiment_id`，交付 Golden Reference） | `xq_code_auditor`（代码审核员 · 每组至少 1 名，可按 `scope_tag` 并行多开，锁定数值参考指纹） | **必过 `CODE_REVIEW`**（逐 `experiment_id` 隔离） |
| **阶段 5** | **`PERF_OPT`** | **`xq_perf_kernel_engineer`**（性能与算子优化工程师 · Profiler/Roofline/Triton/CUDA/Ascend C） | **`xq_perf_equiv_auditor`**（等价性与性能真实性严审官 · 每组至少 1 名，可按 `scope_tag` 并行多开） | `PERF_STRATEGY`（联网会诊融合算子方案）<br>**必过 `PERF_OPT_REVIEW`**（榨干 Roofline + 锁指纹进阶段 6） |
| **阶段 6** | `EXP_EXECUTION` | **`xq_exp_runner`**（实验执行与监控员 · 禁私改过审算子） | `xq_experiment_auditor`（执行公平审核员 · 每组至少 1 名，可按 `scope_tag` 并行多开，监测 Kill 线） | **必过 `RUN_AUDIT_REVIEW` / `CONFIG_REVIEW`**（校验阶段 5 锁定指纹防偷改） |
| **阶段 7** | `VERIFY_CONCLUDE` | `xq_paper_writer`（顶会论文与实验报告编纂员） | `xq_result_verifier`（统计与结果验真员 · 前后双闸） | **必过 `FINAL_REVIEW`**（原始日志↔终稿逐数复核） |

---

## 二、70% 强制换代与 10 闸 6 红线交接协议（主管与全体下属一视同仁）

一旦 `live_runtime.harvest_transcript()` 或 `live_runtime.track_session_tokens()` 提示**任意在岗真实子会话**（含科研主管 `Gen-N`）达到 **`>= 70%`**（或用户发令演练）：
1. 守护层**立刻**锁停该 `Gen-N` 新任务，要求其起草符合 `handoff_auditor.py` 10 闸 6 红线标准的交接包 JSON（三分法、精确溯源、已知坑/禁止项、冷启动断点、不变量红线、跨角色承诺、人生轨迹与人生总结）落盘至 `runtime_state/handoffs/HO-<ID>.json`。
2. 守护层调用 **`live_runtime.pick_governance_agent(state, "handoff_auditor", exclude_ids=...)`** 自动按 `idle` 优先 → 上下文最低 → 任务数最少 → 单调轮转选出最闲席位（严禁盯着 1 号席干到 70% 而让 2/3 号看戏；批量交接传 `exclude_ids` 并发分给 3 席），调用 `live_runtime.audit_runtime_handoff()`（可留空 `auditor_agent_id` 自动选席）执行程序化 10 闸 6 红线打分 + 深度语义复核；总分 `< 90` 或 6 条致命红线任意失守即坚决 **`REJECT`** 打回重写，直至 **`PASS`**。
3. 审单 `PASS` 后，守护层执行 `invoke_subagent` **真正创建同型全新空上下文子会话 `Gen-(N+1)`**，喂入过审交接包路径冷启动接棒。
4. 守护层调用 `live_runtime.complete_agent_rotation(..., archivist_agent_id=...)`（配合在岗 `xq_archivist_scribe` 核验真实人生总结），将 `Gen-N` 永久封存入 `runtime_state/vault/`，切换路由至 `Gen-(N+1)`，最后调用 **`manage_subagents(kill, [old_conversation_id])`** 真实回收旧代并刷新大屏（**绝不允许任何 `>= 70%` 节点滞留活跃池，也严禁绕过 10 闸偷开 `Gen-2` 或无交接单直接 `retire_completed_agent()`！**）。
5. **正确退役时机、强制 10 闸交接与治理双席实时亮灯铁律**：
   - **硬锁 A — 严禁内部红队过审即提前退役（`PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL`）**：未满 70% 且处于当前阶段的专职执行/审核工位（如 `research_engineer`、`code_auditor`、`perf_kernel_engineer`、`perf_equiv_auditor`、`exp_runner`、`experiment_auditor` 等），红队 `PASS` 后须保持 `live_state="idle"` 在岗待命，**直到对应外援槽位（`approved_slot` 指定槽或全 3/3 槽位）正式 `APPROVE` 且零 `STALE` 后**，才允许经 `archivist_scribe` 封存退役（默认 `require_external_approval=True`）；
   - **硬锁 B — 超 70% 严禁直退绕过交接（`OVER70_HANDOFF_AUDIT_REQUIRED`）**：待退役节点若 `context_pct >= 70%` 或处于 `HANDOFF_*` 锁定态，未传入已由在岗 `xq_handoff_auditor` 签发 `PASS` 的有效 `handoff_id` 时，`retire_completed_agent()` 直接抛出 `PermissionError`，严禁直退绕过 10 闸交接；
   - **硬锁 C — 同模块/同职责返修接棒血脉锁（`MODULE_HANDOFF_AUDIT_REQUIRED` / `GENERATION_MONOTONIC_VIOLATION`）**：同一 `(stage, iter, experiment_id, role_id, module_target/scope_tag)` 返修接棒（即使前任 `< 70%`）必须关联未消费的 `PASS` `handoff_id` 走正式换代且满足 `generation >= prev_gen + 1`，严禁换个新 `agent_id` 裸开绕过；
   - **强制冷启动注包**：拉起任何继任子智能体前必须调用 **`live_runtime.build_successor_bootstrap_prompt(state, handoff_id=..., new_task_brief=...)`**，将前任 10 闸 `PASS` 交接单路径、文件字节数与 `SHA-256[:12]` 指纹、精确断点 `exact_resume_breakpoint`、未闭环阻塞项 `unresolved_blockers`、沉淀库 `mistakes_and_reflections` 与 `advice_to_successor` 自动注包到首条 Prompt 头部；
   - **治理双席实时亮灯与零堆积铁律**：每次派发 `xq_handoff_auditor` / `xq_archivist_scribe` 必须先 `upsert_agent(..., live_state="running")` + `render_dashboard()` 让大屏实时亮灯与连线流动，完工立即翻回 `idle` + 刷大屏；每波过审或超 70% 工位立即处理释放，严禁大屏堆积；
   - 仅彻底获对应外援 `APPROVE`、`< 70%` 且不再需要同职责接棒的一次性完工工位，才经 `pick_governance_agent(state, "archivist_scribe")` 留空 `archivist_agent_id` 自动均衡走 `retire_completed_agent()` 封存退役。

---

## 三、失败斩杀与科学阶段回退协议（Idea Kill & Stage Rewind）

当阶段 3 硬件预审发现物理不可行，或阶段 4/5/6/7 实测触发 `Kill Criteria`（实验效果太差证伪当前 Idea）时，严禁盲目用硬快照抹除失败经验，必须按以下 **5 步科学回退闭环**执行：
1. **红队/审核触发斩杀警报**：阶段 3 `xq_plan_fairness_auditor`、阶段 4 `xq_code_auditor`、阶段 5 `xq_perf_equiv_auditor`、阶段 6 `xq_experiment_auditor` 或阶段 7 `xq_result_verifier` 产出原始败因证据并向科研主管签发 `KILL_CRITERIA_TRIGGERED` / `RECOMMEND_IDEA_KILL_REWIND`。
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

- **打断 / 全局急停 / 恢复**：用户发令即调用 `live_runtime.emergency_stop(state, reason=...)` 原子冻结全部状态、将全池节点标为 `FROZEN_KILLED` 并返回 `cids_to_kill` 供 `manage_subagents(kill_all / kill)` 清理；获批恢复时调用 `live_runtime.resume_ecosystem(state)`（必要时辅以 `live_runtime.sanitize_stage_agents(state)` 清理历史遗留僵尸节点）。
- **时间节点快照硬回溯**（用于流程误操作硬撤回，支持跨 OS 相对回退路径，区别于保留知识资产的 `rewind_stage`）：调用 `live_runtime.rollback_checkpoint(state, "CP-XXX")` 还原磁盘快照，对返回的 `cids_to_kill` 调用 `manage_subagents(kill)`，随后重渲染大屏。
- **术语规范**：常规非 MoE 模型一律称「常规全参模型」或「非 MoE 主干」。

---

## 五、蓝色常驻联网外援专家全阶段硬闸门（v13.6 · 本地 Codex CLI · `codex --search exec -s read-only` · `gpt-6.3-astra` / 全局默认 `high` 可切回 `max`）

外援专家 Codex 在大屏中以**主管右侧的 3 个并发蓝色子 Agent 风格节点**（`外援·Codex #1/#2/#3`，`expert_slot=1/2/3`，免 70% 生命周期换代、退场归档与阶段回退回收）常驻运行，底层通过 `external_expert.py` + `live_runtime.consult_external_expert_parallel()` / `consult_external_expert(..., expert_slot=..., shard_scope=...)` 调用本机 Codex CLI（可用 `live_runtime.get_external_expert_pool_status(state)` 查看 3 槽位负载、运行态、分片范围与全票状态）：
1. **3 槽流式异步（Stream-on-RedTeam-PASS）+ 3/3 全票通过硬锁（`EXTERNAL_GATE_REQUIRED_SLOTS = (1, 2, 3)`）**：
   - **红队过审即刻流式送审铁律**：开工即预先划定 3 槽互斥文件边界（`auto_pack_evidence=False`、`allow_shard_narrowing=True` 默认开启、`attached_files` 互不重叠，不把其他分片未定稿文件或汇总文件塞进本槽；仅当本槽自身声明文件变更才触发本槽 `STALE`），**任意槽位对应的内部红队审计官一出 `PASS`，下一轮立刻调用 `prepare_and_mark_slot_async()` + 后台 `run_command("python scripts/run_external_slot_async.py --req <req> --out <out> --artifact-html <html>", WaitMsBeforeAsync=1500)` 非阻塞点亮该外援槽位开审**，其余模块继续并发修改与审计，严禁攒齐所有模块才阻塞调用 `consult_external_expert_parallel()`；
   - **跨进程文件锁 `state.json.lock`**：`live_runtime.state_file_lock()`（Windows `msvcrt` / POSIX `fcntl`，线程可重入）保护 `load_state` / `save_state` / `mark_external_expert_slot_running` / `clear_external_expert_slot_running` / `record_external_consult_result` / `upsert_agent` / `retire_completed_agent` / `complete_agent_rotation` 原子读写；子进程仅在拿到有效裁定（`APPROVE` / `REVISE` / `REJECT_FATAL` / `DISCUSSION_NOTE`）后在锁下重读磁盘最新 `state.json` 并原子合入；若遇网络/风控等 `ERROR`，仅清理该槽 `RUNNING` 态、另存 `.err.log` 并返回退出码 `2`，**绝不覆盖原有效门控状态**；
   - **外援学术化表述、审稿范围收敛护栏与 Windows 只读沙箱护栏**：所有发给外援的审查 Prompt 及内部审计报告统一采用标准学术软件工程与数值复现术语，避免使用易触发上游内容风控误报的对抗性黑话；`CODE_REVIEW` 模板显式区分「核心算法与实验主路径文件」和「离线单线程静态辅助脚本」，在辅助脚本通过核心正确性与强制入口校验后聚焦真实影响实验可信度的缺陷，避免 10+ 轮脱离实际场景的 OS 内核级多线程故障注入 Fuzzing；`external_expert.py` 自动注入宿主精确 `sys.executable` 路径并禁止 Codex 在 Windows 只读沙箱内盲扫其他 conda/venv 环境加载原生 PyTorch/MKL DLL（防 `0xC0000005` 弹窗）；
   - **3 槽拆片跨分片旧 blocker 精确剥离**：`allow_shard_narrowing=True` 时，不仅不将移出本槽的其他分片文件误报为 `dropped_files`，还会精确剥离已明确归属其他活跃并发槽位且不涉及本槽文件的跨分片历史旧 blocker（排除公共只读 `config.py`，且严禁丢弃未归属任何其他槽位的无主 blocker 或单字母前缀误撞）；
   - 保留 `consult_external_expert_parallel()` 向后兼容；每个出口闸门仍须 **3 个必审槽位全部 `APPROVE`（或经 `resolve_external_arbitration(..., expert_slot=...)` 仲裁放行）且各自 `stale_files == []`、`conflict_detected == False`** 才准许推进阶段；
   - 历史兼容：旧 `state.json` 中无 `expert_slot` 的单槽记录与未分槽线程键默认严格归属 1 号槽位，绝不假均摊到 2/3 号槽位。
2. **默认启用实时联网检索 + 只读安全沙箱**：默认构造 `codex --search exec -s read-only`（`--search` 严格置于 `exec` 之前，实测兼容 `codex-cli 0.177.1` 的 `exec` 与 `exec resume`；可显式 `--no-web-search` 关闭）；`shell=False` + 敏感凭据自动拦截 + 全局急停冻结态禁止调用。**任何经 Codex 联网搜回的候选论文仍须经内部 `paper_fetcher.py` 实盘下载 PDF 并校验 64 位 SHA-256 与三态接收状态方可入库！**
3. **双模式彻底解耦**：
   - `mode="GATE_REVIEW"`（默认用于 `SURVEY_REVIEW` / `IDEA_REVIEW` / `PLAN_REVIEW` / `CODE_REVIEW` / `PERF_OPT_REVIEW` / `CONFIG_REVIEW` / `RUN_AUDIT_REVIEW` / `FINAL_REVIEW`）：正式送审挂分片闸门、绑定 SHA-256 指纹与自动证据包；
   - `mode="DISCUSSION"`（默认用于 `SURVEY_SEARCH_PLAN` / `PERF_STRATEGY` / `IDEA_DISCUSSION` / `CUSTOM`）：自由检索规划、算子策略会诊与头脑风暴沙箱，**永远不触碰、解锁或锁定闸门，也不替代 3 槽分片门控**。
4. **阶段 1–7 全部必过 + `PERF_OPT` 跨阶段全槽算子指纹锁**：
   - 仅阶段 0 `IDLE` 为 `OPTIONAL`；**阶段 1–7（含 `SURVEY` 与 `PERF_OPT`）全部必过 3/3 全票**；
   - 阶段 4 (`CODE_IMPL`) / 阶段 5 (`PERF_OPT`) / 阶段 6 (`EXP_EXECUTION`) 按存活 `experiment_id` 逐组独立核验 3/3 全票；
   - **阶段 5 `PERF_OPT` 极致提速硬标准**：`PERF_OPT_REVIEW` 强制审查 Roofline / MFU / 带宽利用率、融合与自定义算子（Triton/CUDA/Ascend C/Graph/编译/IO 预取）、Golden Reference 数值等价、反作弊计时与基线同等加速，只要仍有明显未榨干速度余量必须裁定 `REVISE`；
   - 从 `PERF_OPT` 推进至 `EXP_EXECUTION` 时自动将各实验组 **全部 3 槽** 过审算子/代码指纹并集快照至 `state["perf_locked_hashes"]`（含 `slot_locks` 支持多工作目录），阶段 6 若任一槽锁定的算子或核心代码被修改立即触发 `PERF_LOCK_MODIFIED` **`STALE`** 拦截！
5. **结构化 JSON 三档裁定 + 防橡皮图章 + 同槽增量续聊 + 10 轮返修仲裁熔断**：保持 v12.22 全套防绕过硬锁；`fresh_session=True` 仅清空本槽续聊上下文，绝不丢失历史 `OPEN` blocker 与文件移除告警；`resolve_external_arbitration(..., expert_slot=...)` 支持单槽或全槽仲裁（严禁对无送审记录的空槽位伪造放行）。
6. **大屏可视**：主图 3 个蓝色节点各自独立显示本槽状态（`✓认可` / `⚠整改(N项)` / `✗打回` / `⏳审稿中` / `↻过期` / `⚖仲裁` / `待审`）与 `shard_scope` 简称；严格遵循「只有正在工作的节点连线才流动」动效规则（仅正在跑 `GATE_REVIEW` 的槽位蓝线流动）；顶栏与抽屉明确显示 `外援全票门控：k/3 认可（#1... #2... #3...）`，点击单槽独立查看分片范围、`blocking_issues[]`、绑定文件哈希与 `_live.log` 流式日志。
