# 心泉科研生态系统 v13.0（Xinquan Research Ecosystem）

Antigravity 原生 **「极简守护层 + 同级平铺可 70% 真实换代科研主管 `Gen-N` + 七阶段严格专职隔离 18 角色子 Agent 群（含独立训练速度极致压缩/算子优化阶段 `PERF_OPT` 与 `PERF_OPT`→`EXP_EXECUTION` 跨阶段 SHA-256 防偷改锁） + 蓝色常驻联网只读外援硬闸门（`codex --search exec -s read-only`，`gpt-6.3-astra` / `max`，阶段 1–7 全必过）」** 科研生态系统：

- **七阶段 18 角色严格专职隔离 + 零绕过运行时硬锁**：
  - **跨阶段治理（3 角色）**：`xq_chief_session`、`xq_handoff_auditor`、`xq_archivist_scribe`
  - **阶段 1 `SURVEY`（3 角色）**：`xq_literature_scout` + `xq_survey_synthesizer` ↔ `xq_baseline_inspector`（+ 外援联网 `SURVEY_SEARCH_PLAN` & 必过 `SURVEY_REVIEW`）
  - **阶段 2 `IDEA_DESIGN`（2 角色）**：`xq_theory_architect` ↔ `xq_idea_redteam_reviewer`（+ 外援 `IDEA_DISCUSSION` & 必过 `IDEA_REVIEW`）
  - **阶段 3 `EXP_PLAN`（2 角色）**：`xq_experiment_designer` ↔ `xq_plan_fairness_auditor`（+ 外援必过 `PLAN_REVIEW` + `CONFIG_REVIEW`）
  - **阶段 4 `CODE_IMPL`（2 角色，按 `experiment_id`）**：`xq_research_engineer`（Golden Reference）↔ `xq_code_auditor`（+ 外援必过 `CODE_REVIEW`）
  - **阶段 5 `PERF_OPT`（2 角色，按 `experiment_id` · 极致提速与算子优化）**：`xq_perf_kernel_engineer`（Profiler/Roofline/Triton/CUDA/Ascend C）↔ `xq_perf_equiv_auditor`（数值等价 + Roofline 榨干 + 反作弊计时 + 基线公平）（+ 外援联网 `PERF_STRATEGY` & 必过 `PERF_OPT_REVIEW`）
  - **阶段 6 `EXP_EXECUTION`（2 角色，按 `experiment_id`）**：`xq_exp_runner`（禁私改过审算子）↔ `xq_experiment_auditor`（+ 外援必过 `RUN_AUDIT_REVIEW` / `CONFIG_REVIEW` & 阶段 5 锁定指纹实时校验）
  - **阶段 7 `VERIFY_CONCLUDE`（2 角色）**：`xq_result_verifier`（前后双闸）↔ `xq_paper_writer`（+ 外援必过 `FINAL_REVIEW`）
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
