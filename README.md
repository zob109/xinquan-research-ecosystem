# 心泉科研生态系统（Xinquan Research Ecosystem）

Antigravity 原生 **「极简守护层 + 同级平铺可 70% 真实换代科研主管 `Gen-N` + 后台真实 Subagent 群」** 科研生态系统：

- **同级平铺防误杀拓扑**：外层极简守护壳同级挂载唯一独立科研主管 `Gen-N (xhigh)` 与全部专家子会话 (`high`)，主管满 70% 上下文经 10 闸 6 红线严审换代为 `Gen-(N+1)` 时，所有在岗调研员/纠察员/审核员 100% 存活不受影响。
- **10 闸 6 红线交接审计引擎** (`handoff_auditor.py`)：总分 `>= 90` 且 6 条致命红线 0 失分、严禁自审、禁用模糊词，旧代退役自动沉淀人生轨迹与人生总结入沉淀库。
- **真实 arXiv 防幻觉 + 同行评审接收状态强核验** (`paper_fetcher.py`)：强制落盘论文原文校验 64 位 SHA-256，并显式区分 `✓ 已接收 · <顶会/期刊+年份>` / `⏳ 投稿在审（尚未接收）` / `⚠️ 未接收 · 仅 arXiv 预印本`，严防未经评审的预印本结论误导科研判断。
- **官方黑底蓝绿圆形简笔画大屏** (`assets/`)：纯黑底 `#030609` + 6 页签紧凑界面 + 圆形 SVG 简笔画人物 + 点击任意子 Agent 节点右侧抽屉直看实况与完整 I/O + 论文实证库接收状态强标徽章。

## 一键在任意新/旧会话同步最新版

```bash
# 首次拉取（任意新/旧会话均可免登录直接拉取）
git clone https://github.com/zob109/xinquan-research-ecosystem.git /home/antigravity/xinquan-research-ecosystem

# 后续任意旧会话 1 秒无损同步（保留全部 runtime_state/ 论文、子会话与检查点）
git -C /home/antigravity/xinquan-research-ecosystem pull --ff-only
python3 /home/antigravity/xinquan-research-ecosystem/scripts/sync_to_workspace.py --target /home/antigravity/xinquan_research_ecosystem
```

## 运行单元测试

```bash
python3 -m unittest discover -s tests -v
```
