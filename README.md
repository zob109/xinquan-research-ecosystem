# 心泉科研生态系统 v12.22（Xinquan Research Ecosystem）

Antigravity 原生 **「极简守护层 + 同级平铺可 70% 真实换代科研主管 `Gen-N` + 五阶段严格专职隔离 15 角色子 Agent 群 + 全模块深度零绕过硬锁（含审稿官 RBAC/禁跨实验组越权与跨角色覆写 VETO/禁子审稿员自签 SUPREME_OVERRIDE、阶段 4 逐存活实验组双审与全斩杀拦路、阶段 5 前后双闸与 `conclude_research`、真实会话 ID 强隔离与防重放/防跨分支偷交接单、G6 精确 ID 边界与 G8 量化口径词边界、`paper_fetcher` 否定撤稿与 `submission` 严判、渐进式压缩检测与假工具过滤、论文验真入库 `register_paper` 与 `sync_to_workspace` SHA-256 原子同步预检） + 新会话零残留自动清旧接管 + 实验失败斩杀安全阶段回退与灰阶可折叠探索分支」** 科研生态系统：

- **五阶段 15 角色严格专职隔离 + 零绕过运行时硬锁（代码级强制，零混用、零自签、零绕审、零假换代）**：
  - **跨阶段治理（3 角色）**：`xq_chief_session`（唯一独立科研主管 `xhigh` · 单例硬锁）、`xq_handoff_auditor`（10 闸 6 红线换代审核员 · 代码硬锁防偷开 `Gen-2`/同岗替代，并破除自身换代死锁）、`xq_archivist_scribe`（学术档案与沉淀编纂员 · `retire_completed_agent()` 波次完工封存与斩杀尸检必经编纂官，大屏未唤醒时显示灰阶待命态）
  - **阶段 1 `SURVEY`（3 角色）**：`xq_literature_scout`（专项文献调研员）+ `xq_survey_synthesizer`（前沿综述综合员）↔ `xq_baseline_inspector`（文献与基线纠察员）
  - **阶段 2 `IDEA_DESIGN`（2 角色）**：`xq_theory_architect`（理论与 Idea 架构师）↔ `xq_idea_redteam_reviewer`（Idea 理论红队审稿人 · 授权调用 `paper_fetcher.py` 落盘撞车反证论文）
  - **阶段 3 `EXP_PLAN`（2 角色）**：`xq_experiment_designer`（实验方案设计师）↔ `xq_plan_fairness_auditor`（实验方案公平性预审官）
  - **阶段 4 `EXP_EXECUTION`（3 角色，按里程碑实验组绑定）**：`xq_research_engineer`（算法实现工程师）↔（`xq_code_auditor` 代码审核员 + `xq_experiment_auditor` 执行公平审核员）；支持 `kill_experiment()` 单分支局部止损
  - **阶段 5 `VERIFY_CONCLUDE`（2 角色）**：`xq_result_verifier`（统计与结果验真员 · 前后双闸含 `FINAL_MANUSCRIPT_AUDIT` 终稿复核）↔ `xq_paper_writer`（顶会论文与实验报告编纂员）
- **失败斩杀、局部止损与知识保留型科学阶段回退 (`live_runtime.rewind_stage` / `kill_experiment`)**：跨阶段回退强制要求结构化《斩杀尸检报告》（`vault/POSTMORTEM_*.json`），100% 保留实证论文与失败日志，自动触发防死循环熔断预警与新一轮派活尸检注入硬校验；大屏将已斩杀实验分支**置灰折叠保留探索轨迹**（默认灰阶收起，一键可展开灰框并直跳尸检档案）。
- **原生精确 API Token 采收 + 10 闸 6 红线交接引擎** (`live_runtime.py` + `handoff_auditor.py`)：直接解析 Antigravity `PLANNER_RESPONSE` 精确 `input_tokens + cache_read_tokens + output_tokens`、压缩掉崖检测与最新现代工具调用；达 `>= 70%` 触发 `CONTEXT_70PCT_HARD_LOCK` 代码硬锁；G6 自动注入未闭环 `VETO_BLOCKER` 与已斩杀 `kill_id`。
- **真实 arXiv 防幻觉 + `%PDF` 魔数校验 + 同行评审接收状态强核验** (`paper_fetcher.py`)：拦截 HTML 限流页伪装 PDF 与否定句误判，强制校验 64 位 SHA-256 并显式区分 `✓ 已接收` / `⏳ 在审` / `⚠️ 仅预印本`。
- **蓝色常驻外援专家分级闸门与仲裁系统（v12.22：`external_expert.py` + `live_runtime.consult_external_expert()` + `get_external_expert_gate_status()` + `resolve_external_arbitration()`）**：大屏主管右侧**蓝色子 Agent 风格节点**「`外援·Codex`」（默认 **`gpt-6.3-astra` / `max`**，`-s read-only` 只读沙箱，**免参与 70% 生命周期换代与阶段回收**）。支持双模式彻底解耦（`GATE_REVIEW` 挂闸门 / `DISCUSSION` 自由讨论永不碰闸门）、关口分级（阶段 1 按需、阶段 2/3/4/5 必过）、阶段 4 逐存活 `experiment_id` 隔离、结构化 JSON 三档裁定（`APPROVE` 含非阻塞 `minor_notes` / `REVISE` / `REJECT_FATAL` + 防橡皮图章降级）、附件 SHA-256 防偷改 `STALE` 检测、自动证据包打包、同关口 Round ≥2 自动 `resume` 增量核销，以及双审冲突 / ≥3 轮打回熔断用户仲裁。
- **官方黑底蓝绿 15 角色圆形简笔画大屏** (`assets/`)：纯黑底 `#030609` + 6 页签紧凑界面 + 15 角色独立圆形 SVG 简笔画人物 + **前端阶段隔离兜底过滤（杜绝跨阶段与已急停旧节点上活跃画布）** + 灰阶可折叠已探索斩杀分支 + 全局冻结横幅 + 沉淀库斩杀尸检与回退时间线；新会话接管提供一键 `adopt_workspace_in_new_session()` 自动无损归档全部前序会话失效旧节点。

## 一键在任意新/旧会话同步最新版

```bash
# 首次拉取（任意新/旧会话均可免登录直接拉取）
git clone https://github.com/zob109/xinquan-research-ecosystem.git ~/.gemini/config/skills/xinquan-research-ecosystem

# 后续任意旧会话 1 秒无损同步（保留全部 runtime_state/ 论文、子会话、斩杀尸检与检查点）
git -C ~/.gemini/config/skills/xinquan-research-ecosystem pull --ff-only
python3 ~/.gemini/config/skills/xinquan-research-ecosystem/scripts/sync_to_workspace.py --target <Workspace>/xinquan_research_ecosystem
```

## 运行单元测试

```bash
python3 -m unittest discover -s tests -v
```
