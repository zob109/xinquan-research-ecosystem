# 心泉科研生态系统 v12（Xinquan Research Ecosystem）

Antigravity 原生 **「极简守护层 + 同级平铺可 70% 真实换代科研主管 `Gen-N` + 五阶段严格专职隔离 15 角色子 Agent 群 + 实验失败斩杀科学阶段回退」** 科研生态系统：

- **五阶段 15 角色严格专职隔离（代码级硬门禁，彻底零混用）**：
  - **跨阶段治理（3 角色）**：`xq_chief_session`（唯一独立科研主管 `xhigh`）、`xq_handoff_auditor`（10 闸 6 红线换代审核员）、`xq_archivist_scribe`（学术档案与斩杀尸检编纂员）
  - **阶段 1 `SURVEY`（3 角色）**：`xq_literature_scout`（专项文献调研员）+ `xq_survey_synthesizer`（前沿综述综合员）↔ `xq_baseline_inspector`（文献与基线纠察员）
  - **阶段 2 `IDEA_DESIGN`（2 角色）**：`xq_theory_architect`（理论与 Idea 架构师）↔ `xq_idea_redteam_reviewer`（Idea 理论红队审稿人）
  - **阶段 3 `EXP_PLAN`（2 角色）**：`xq_experiment_designer`（实验方案设计师）↔ `xq_plan_fairness_auditor`（实验方案公平性预审官）
  - **阶段 4 `EXP_EXECUTION`（3 角色，按实验组绑定）**：`xq_research_engineer`（算法实现工程师）↔（`xq_code_auditor` 代码审核员 + `xq_experiment_auditor` 执行公平审核员）
  - **阶段 5 `VERIFY_CONCLUDE`（2 角色）**：`xq_result_verifier`（统计与结果验真员）↔ `xq_paper_writer`（顶会论文与实验报告编纂员）
- **失败斩杀与知识保留型科学阶段回退 (`live_runtime.rewind_stage`)**：当实验效果太差触发 Kill Criteria 斩杀 Idea 时，自动生成并落盘《斩杀尸检报告》（`vault/POSTMORTEM_*.json` + `state["killed_ideas"]`），100% 保留全部实证论文、失败日志与科研主管，自动回收后续阶段专职子会话并安全退回 `EXP_PLAN` / `IDEA_DESIGN` / `SURVEY` 带着避坑清单开启下一轮迭代（杜绝失忆重踩旧坑）；同时完整保留 `rollback_checkpoint()` 磁盘快照硬回溯。
- **10 闸 6 红线交接审计引擎** (`handoff_auditor.py`)：总分 `>= 90` 且 6 条致命红线 0 失分、严禁自审、禁用模糊词，任意节点达 `>= 70%` 强制即时换代并沉淀人生轨迹与人生总结入沉淀库。
- **真实 arXiv 防幻觉 + 同行评审接收状态强核验** (`paper_fetcher.py`)：强制落盘原文校验 64 位 SHA-256，显式区分 `✓ 已接收 · <顶会/期刊+年份>` / `⏳ 投稿在审（尚未接收）` / `⚠️ 未接收 · 仅 arXiv 预印本`。
- **官方黑底蓝绿 15 角色圆形简笔画大屏** (`assets/`)：纯黑底 `#030609` + 6 页签紧凑界面 + 15 角色独立圆形 SVG 简笔画人物 + 零重叠动态布局 + 点击节点右侧抽屉直看实况与完整 I/O + 沉淀库斩杀尸检档案。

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
