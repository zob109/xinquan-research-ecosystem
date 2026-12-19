---
name: xinquan-research-ecosystem
description: 运行「心泉科研生态系统」（自包含跨会话同步完整包：Antigravity 原生「极简守护层 + 同级平铺可 70% 真实换代科研主管 Gen-N + 后台真实 Subagent 群」架构）：内置全部运行时脚本、官方唯一黑底蓝绿圆形简笔画大屏前端资产（紧凑网络图 + 点击任意子Agent节点右侧抽屉直看实况与完整I/O + 论文实证库接收状态强标徽章，严禁另行手写前端）、10 闸 6 红线审计引擎、真实 arXiv 防幻觉与论文接收状态核验拉取器与 10 角色定义模板，任意新会话可一键冷启动自举。
---
# 心泉科研生态系统（Antigravity 原生 · 自包含跨会话同步版）

> **⛔ 最高优先级铁律 1 — 前端视觉零篡改红线（违者直接视为失败！）**
> 1. **绝对禁止**任何会话自行手写、精简、重画或另起炉灶设计 HTML / CSS / SVG 前端界面！
> 2. **绝对禁止**用纯文字矩形框/列表蓝图框替代角色形象，也**严禁在主界面平铺冗长的子 Agent 卡片墙撑爆页面**！必须 **100% 原封不动、一字不改** 解包本技能内置的 4 个前端资产（`assets/dashboard_shell.html`、`assets/dashboard_graph.js`、`assets/dashboard_tabs.js`、`assets/dashboard_interaction.js`），并**唯一通过** `live_runtime.render_dashboard(state)` 注入 `state.json` 生成侧边栏大屏！
> 3. **官方大屏必须完整保留**以下全部特征：
>    - 纯黑底 `#030609` + 蓝绿主题 + 顶部 6 页签导航（`🕸 真实多会话生态` / `📚 论文实证库` / `🛡 严审台账` / `🔄 70%交接监管` / `🏛 沉淀库` / `📜 清晰日志`）；
>    - 紧凑自上而下生态网络图 + **圆形纯代码 SVG 简笔画人物形象**（含 70% 红色刻度环、右上角百分比胶囊、`xhigh`/`high` 思考强度徽章、运行中节点左上角呼吸青灯与「● 正在干活」标识）；
>    - 拓扑结构严格为：`最高权限用户（你）` → `极简守护与换代外壳` → `独立科研主管 Gen-N (xhigh)` → 同级在岗专家子会话 & `论文实证库` & `沉淀库`；
>    - **点击任意子 Agent 圆形节点**，右侧即刻滑出固定高度抽屉，顶部直接展示 **「● 正在干活 / ✓ 已交付」实况状态栏（`state_detail`）+ 单节点查岗按钮**，主体展示该子会话的完整输入 Prompt、本步执行工具动作、完整输出正文、交付件路径与人生轨迹；
>    - **`📚 论文实证库` 页签**顶部汇总展示 `✓ 已接收 X 篇` / `⏳ 在审 Y 篇` / `⚠️ 仅预印本/未接收 Z 篇`，每张论文卡片醒目渲染接收状态颜色徽章与 `接收状态核验依据`。

> **⛔ 最高优先级铁律 2 — 子 Agent 透明干活铁律（严禁黑箱静默跑 Subagent！）**
> 1. **派活即刻上节点并亮灯（Dispatch-Before-Wait）**：每次调用 `invoke_subagent` 或 `send_message` 派发任务给任何子 Agent 后，必须**立刻**调用 `live_runtime.upsert_agent()` + `live_runtime.record_dispatch_started()` + `live_runtime.render_dashboard(state)` 让该节点立刻出现在网络图上并点亮 `● 正在干活 (running)`，确保用户**点击该节点马上能看到它此刻正在执行哪条 Prompt**；同时在主聊天回复中附上可点击的 `[角色名](conversation://<conversationId>)` 直达链接。
> 2. **查岗即实时同步（Live Heartbeat）**：当用户询问进度或质疑子 Agent 是否在干活时，立刻调用 `manage_subagents(list)` 获取每个子会话实时的 `state` 与 `stateDetail`（正在调用哪一个工具），调用 `live_runtime.sync_live_states(state, live_list)` + `live_runtime.render_dashboard(state)` 刷新节点与抽屉实况，并如实汇报！
> 3. **完工完整写回抽屉（Full I/O Grounding）**：收到子会话汇报后，必须把**完整输入 Prompt、真实工具调用列表、完整真实产出正文与落盘文件路径**全部写入 `live_runtime.record_agent_io()` 并刷新大屏，确保点击节点即可完整审查，同时在主聊天回复中简明汇报关键产出与 `conversation://` 链接。

> **⛔ 最高优先级铁律 3 — 论文接收状态强制核验与反误导红线（严禁把未接收预印本混充顶会成果！）**
> 1. **逐篇必标 4 态接收状态（零遗漏、零含糊）**：凡被检索、拉取、审查、引用或向用户汇报的每一篇论文，必须在 `FetchedPaper` 结构化字段、Markdown 汇报表格与向用户汇报文本中**显式标明同行评审接收状态**：
>    - `ACCEPTED` → `✓ 已接收 · <具体顶会/期刊及年份>`（仅当有明确可核验证据时方可标注，严禁凭作者机构或主观猜测！）
>    - `UNDER_REVIEW` → `⏳ 投稿在审（尚未接收）`（如 comment/PDF 写明 `Submitted to / Under review at ...`，**绝不可**误标为已接收！）
>    - `PREPRINT_UNREVIEWED` → `⚠️ 未接收 · 仅 arXiv 预印本`（凡未查到确凿同行评审接收证据的预印本一律标此态，防止未经审稿的声称误导科研判断！）
>    - `UNVERIFIED` → `❓ 接收状态未核实`（严格审计不通过，须立刻补验）
> 2. **两阶段强制核验流程**：
>    - **第一阶段（arXiv 官方元数据）**：调用 `paper_fetcher.py`（`fetch_paper_from_arxiv` / `fetch_arxiv_acceptance_batch` / `infer_acceptance_from_arxiv`）抓取 `<arxiv:comment>` 与 `<arxiv:journal_ref>` 并落盘 `acceptance_status`、`accepted_venue`、`arxiv_comment`、`journal_ref`、`acceptance_evidence`。
>    - **第二阶段（防漏报交叉复核）**：由于 arXiv 元数据常滞后于实际录用，对关键基线与核心结论论文必须进一步核验 PDF 首页页眉/页脚顶会声明、官方会议录（PMLR / NeurIPS / ICLR / ICML / ACL / OpenReview）或官方仓库录用公告，并在 `acceptance_evidence` 写明精确溯源；若两阶段均无明确录用证据，则严格定性为 `PREPRINT_UNREVIEWED`。
> 3. **一票否决（`VETO_BLOCKER`）**：`xq_baseline_inspector` 必须对漏标接收状态、或把未接收 arXiv 预印本与已接收顶会论文混为一谈的调研报告/基线表/主管汇报直接签发 **`VETO_BLOCKER`** 打回重写；程序层通过 `paper_fetcher.verify_paper_grounding(..., require_acceptance_verified=True)` 强制卡口。

---

## 零、新会话一键冷启动自举 & 旧会话 Git 一键热同步（必须最先严格按序执行）

> **🚀 推荐极速通道 — 官方 GitHub 公开仓库一键同步（任意新/旧会话免登录 `git pull`）**：
> 官方公开仓库：`https://github.com/zob109/xinquan-research-ecosystem.git`（仅含纯净框架与前端资产，不含 `runtime_state/`）
> ```bash
> # 首次拉取（或已存在则自动更新）
> if [ -d /home/antigravity/xinquan-research-ecosystem/.git ]; then
>   git -C /home/antigravity/xinquan-research-ecosystem pull --ff-only
> else
>   git clone https://github.com/zob109/xinquan-research-ecosystem.git /home/antigravity/xinquan-research-ecosystem
> fi
> # 无损同步全部 9 个官方文件到工作区（100% 保留已有 runtime_state/ 论文、子会话与检查点！）
> python3 /home/antigravity/xinquan-research-ecosystem/scripts/sync_to_workspace.py --target /home/antigravity/xinquan_research_ecosystem
> ```
> 若当前环境无法直连 GitHub，可无缝降级使用下方内置的 6 批 `get_skill_resources` 离线自举通道（两者字节与 SHA-256 100% 逐位一致）。

本技能内置 9 个模块化资源文件（均零硬编码会话 ID），解包后必须核对字节数/SHA-256 前缀完全一致（严禁删改）：

| 资源文件 | 落盘目标（相对 `<Workspace>/xinquan_research_ecosystem/`） | 字节数 | SHA-256 前缀 |
| :--- | :--- | ---: | :--- |
| `references/subagent_specs.json` | （仅用于读取并调用 `define_subagent`） | 14800 | `e148d7e2071a` |
| `scripts/models.py` | `models.py` | 13117 | `2ed2b62ea8db` |
| `scripts/paper_fetcher.py` | `paper_fetcher.py` | 16970 | `7d1e1a6eba69` |
| `scripts/handoff_auditor.py` | `handoff_auditor.py` | 16716 | `eef2cd9daaeb` |
| `scripts/live_runtime.py` | `live_runtime.py` | 40874 | `e643b272c645` |
| `assets/dashboard_shell.html` | `assets/dashboard_shell.html` | 8020 | `9c157d486036` |
| `assets/dashboard_graph.js` | `assets/dashboard_graph.js` | 25068 | `5f35726b7d35` |
| `assets/dashboard_tabs.js` | `assets/dashboard_tabs.js` | 20212 | `b49722eea4e4` |
| `assets/dashboard_interaction.js` | `assets/dashboard_interaction.js` | 16100 | `6e00bae3ba6c` |

当你在**全新会话**中启动心泉科研生态系统（或升级已有旧版前端）时：
1. **分 6 批无截断拉取技能内置资源**（可并行调用，每批均低于 41 KB、100% 零截断）：
   - 批次 A：`get_skill_resources(name="xinquan-research-ecosystem", filenames=["references/subagent_specs.json", "scripts/models.py"])`
   - 批次 B：`get_skill_resources(name="xinquan-research-ecosystem", filenames=["scripts/paper_fetcher.py", "scripts/handoff_auditor.py"])`
   - 批次 C：`get_skill_resources(name="xinquan-research-ecosystem", filenames=["assets/dashboard_shell.html", "assets/dashboard_interaction.js"])`
   - 批次 D：`get_skill_resources(name="xinquan-research-ecosystem", filenames=["assets/dashboard_graph.js"])`
   - 批次 E：`get_skill_resources(name="xinquan-research-ecosystem", filenames=["assets/dashboard_tabs.js"])`
   - 批次 F：`get_skill_resources(name="xinquan-research-ecosystem", filenames=["scripts/live_runtime.py"])`
2. **原样落盘并校验完整性**：
   - 将拉取到的 8 个代码与前端文件**原样逐字写入**上表对应的 `<Workspace>/xinquan_research_ecosystem/` 路径，不得改写、不得删减注释或 SVG 人物路径。
   - 落盘后核对 `assets/` 4 个文件均存在且 `live_runtime.load_dashboard_template()` 正常装配。
3. **注册原生 Subagent 角色**：按 `references/subagent_specs.json` 逐条调用 `define_subagent`（至少注册 `xq_chief_session`、`xq_literature_scout`、`xq_baseline_inspector`、`xq_theory_architect`、`xq_handoff_auditor`、`xq_archivist_scribe`；也可一次性注册全部 10 个，但**阶段 1–3 绝对禁止 `invoke_subagent` 阶段 4+ 角色**）。
4. **初始化空状态并渲染唯一官方侧边栏大屏**：
   ```python
   import sys
   sys.path.insert(0, "<Workspace>/xinquan_research_ecosystem")
   import live_runtime as lr

   state = lr.create_empty_state(
       project_name="心泉科研空间（待立项）",
       default_model="Gemini 4 Neon",
       router_conversation_id="<Current Conversation ID>",
       artifact_dir="<Current Artifact Directory Path>",
   )
   lr.create_checkpoint(state, label="空生态初始化", trigger="INITIAL")
   lr.save_state(state)
   out_html = lr.render_dashboard(state)
   ```
   首次展示大屏时，用 `write_to_file` 将 `out_html` 内容原封不动以 `ArtifactMetadata(UserFacing=True, RequestFeedback=False)` 写入 `<Current Artifact Directory Path>/xinquan_research_ecosystem.html`（此后每次调用 `lr.render_dashboard(state)` 自动覆盖刷新同一份侧边栏大屏并镜像至 `web/index.html`）。
5. **拉起唯一独立科研主管 Gen-1**：当用户下达首个科研任务时，调用 `invoke_subagent(TypeName="xq_chief_session", Role="Chief Director Gen-1", Model="inherit", Prompt=...)`，立刻用 `lr.upsert_agent()` + `lr.record_dispatch_started()` + `lr.render_dashboard(state)` 在网络图点亮该节点并在聊天中附 `[Chief Director Gen-1](conversation://<cid>)` 链接。

---

## 一、核心拓扑（Sibling-Pool 同级平铺，彻底解决主管 70% 换代难题）

1. **外层主会话 = 极简传令与生命周期守护壳（Router & Lifecycle Guardian）**：
   - 保持极轻上下文（不做重度论文精读与大段代码展开），只负责：
     1) 将用户的自然语言指令 `send_message` 原封不动转发给当前在岗的**独立科研主管 `Gen-N`**（`state["active_chief_conversation_id"]`）；
     2) 按主管输出的结构化调度令，在**同级平铺池（Sibling Pool）**执行 `invoke_subagent` / `send_message` / `manage_subagents(kill)`；
     3) 严格执行「透明干活铁律」（派活即亮节点、查岗即同步实况、完工完整写回抽屉），调用 `live_runtime.track_session_tokens()` 监测**包括科研主管在内**的每个真实后台子会话上下文水位，并同步调用 `live_runtime.render_dashboard(state)` 刷新右侧大屏。
2. **唯一科研主管 `Gen-1 → Gen-2 → …` = 独立 `xq_chief_session` 后台子会话**：
   - `xq_chief_session` 故意设置 `enable_subagent_tools: false`、**不持有下属子会话树**。
   - 原因：Antigravity 的 `manage_subagents(kill)` 会级联终止目标及其全部子孙会话；采用**同级平铺挂载**后，当 `科研主管 Gen-1` 满 70% 退役被 `kill` 时，**所有在岗调研员、纠察员、工程师与审核员 100% 存活不受影响**，无缝改向 `科研主管 Gen-2` 汇报。
   - 对用户而言：始终在左侧**同一个 Antigravity 聊天框**发号施令，左侧项目栏绝不刷屏。

---

## 二、铁律与五阶段门控

1. **零假模拟、零外部 API Key**：全部智能体均由 `invoke_subagent(Model="inherit")` 运行在用户自身 Antigravity 模型下；右侧 HTML 大屏为纯真实态势监控台（绝不内嵌假聊天框或外部 API Key 弹窗，严禁 `prompt()`/`confirm()`/`alert()`）。
2. **严格五阶段审批门控**（`IDLE → SURVEY → IDEA_DESIGN → EXP_PLAN → EXP_EXECUTION → VERIFY_CONCLUDE`）：
   - **阶段 1–3 绝对禁止**拉起 `xq_research_engineer`、`xq_code_auditor`、`xq_experiment_auditor`、`xq_result_verifier` 或创建任何实验子网！
   - 仅当最高权限用户明确批准进入阶段 4 后，才按实验组动态拉起（每组实验配 1 名专属代码审核员 + 1 名专属实验审核员）。
3. **反幻觉原文落盘与接收状态强制核验铁律**：
   - `xq_literature_scout` 与 `xq_baseline_inspector` 必须调用 `paper_fetcher.py` 真实联网检索最新 arXiv 论文并落盘 `runtime_state/paper_vault/`，运行 64 位 SHA-256 核验并强制完成两阶段同行评审接收状态核验（`ACCEPTED` / `UNDER_REVIEW` / `PREPRINT_UNREVIEWED`）；严禁凭记忆编造指标、拿过旧论文敷衍，或把未接收预印本混充顶会已接收成果。
4. **术语规范**：常规非 MoE 模型一律称「常规全参模型」或「非 MoE 主干」。

---

## 三、70% 强制换代与 10 闸 6 红线交接协议（主管与下属一视同仁）

一旦 `live_runtime.track_session_tokens()` 提示任意真实子会话（含 `科研主管 Gen-N`）达到 **`>= 70%`**（或用户发令提前演练/强制换代）：
1. 守护层通知即将退役的 `Gen-N` 锁停新任务，起草符合 10 闸 6 红线标准的交接包 JSON（实测事实 / 存疑 / 假设三分法、精确文件与 arXiv 溯源、已知坑与禁止项、冷启动断点、不变量红线清单、跨角色承诺、人生轨迹与人生总结）落盘至 `runtime_state/deliverables/handoff_<ID>.json`。
2. 守护层拉起（或复用同级）独立真实会话 **`xq_handoff_auditor`**（严禁自审！），调用 `live_runtime.audit_runtime_handoff()` 执行 `handoff_auditor.py` 10 闸 6 红线程序化打分 + 深度语义复核；总分 `< 90` 或 6 条致命红线任意失守即坚决 **`REJECT`** 打回重写，直至 **`PASS`**。
3. 审单 `PASS` 后，守护层执行 `invoke_subagent` **真正创建同型全新空上下文子会话 `Gen-(N+1)`**，喂入过审交接包路径使其冷启动接棒。
4. 守护层调用 `live_runtime.complete_agent_rotation()`（可配合 `xq_archivist_scribe` 核验），将 `Gen-N` 人生轨迹、人生总结与生前 I/O 永久封存入 `runtime_state/vault/`，把路由指针切换至 `Gen-(N+1)`，最后调用 `manage_subagents(kill, [old_conversation_id])` 回收旧代（所有同级在岗下属 100% 存活！）。

---

## 四、最高权限即时打断 / 全局急停 / 时间节点回溯

- **打断 / 全局急停**：用户发令即由守护层调用 `manage_subagents(kill / kill_all)` 终止真实会话，将 `state["global_frozen"] = True` 并立即刷新大屏。
- **时间节点回溯**：每轮关键决策前调用 `live_runtime.create_checkpoint()`；用户要求撤回或回溯时调用 `live_runtime.rollback_checkpoint()` 还原磁盘快照，并对返回的 `cids_to_kill` 列表执行 `manage_subagents(kill)`，随后重渲染大屏。
