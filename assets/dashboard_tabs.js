    function renderStageTab() {
      const currStage = STATE.research_stage || "IDLE";
      const currIdx = hasOwn(STAGE_META, currStage) ? STAGE_META[currStage].idx : 0;
      const iterNo = safeNum(STATE.research_iteration, 1);
      const killedCnt = asArr(STATE.killed_ideas).length;
      const rewindCnt = asArr(STATE.stage_rewinds).length;
      const killedExpCnt = asArr(STATE.experiments).filter(e => e && ["KILLED_BY_REWIND", "KILLED_BRANCH", "TERMINATED", "ARCHIVED"].includes(e.status)).length;
      const extGate = getExternalGateMeta();
      const quickCmds = currStage === "SURVEY"
        ? [
            "呼请联网外援 Codex (SURVEY_SEARCH_PLAN) 扩展检索词、强基线与最新顶会清单",
            "提交综述与论文清单送审 SURVEY_REVIEW（核查遗漏基线与接收状态）",
            "查岗：同步全部在岗子会话实况并刷新大屏",
            "演练 70% 上下文换代：让工作交接审核员按 10 闸 6 红线严审"
          ]
        : currStage === "CODE_IMPL"
          ? [
              "完成 Golden Reference 代码与 2 步健康探针并锁存数值指纹",
              "送审 CODE_REVIEW（内部 code_auditor + 外援 Codex 双过审）",
              "批准进入阶段 5 (PERF_OPT) 把训练速度极致压缩",
              "全局急停并终止全部后台 Subagent"
            ]
        : currStage === "PERF_OPT"
          ? [
              "运行 Profiler 定位 Top-K 热点算子并呼请外援 Codex (PERF_STRATEGY) 制定算子融合方案",
              "提交优化算子源码、Golden 误差对照与 Roofline 基准送审 PERF_OPT_REVIEW",
              "仅需调整算法正确性：回退至阶段 4 (CODE_IMPL)",
              "全局急停并终止全部后台 Subagent"
            ]
        : currStage === "EXP_EXECUTION" || currStage === "VERIFY_CONCLUDE"
          ? [
              "实验效果触发 Kill 线：斩杀当前 Idea 并科学回退至阶段 2（保留全部论文与尸检教训）",
              "训练速度偏慢：保留 Idea 并回退至阶段 5 (PERF_OPT) 压榨算子与吞吐",
              "仅实验方案有缺陷：保留当前 Idea 并科学回退至阶段 3 重构实验方案",
              "全局急停并终止全部后台 Subagent"
            ]
          : [
              "批准进入下一阶段（自动封存上阶段专职节点并启用本阶段专职角色）",
              "若当前方案不可行：科学回退至上一阶段并沉淀失败教训",
              "查岗：同步全部在岗子会话实况并刷新大屏",
              "全局急停并终止全部后台 Subagent"
            ];
      return `
        <div class="space-y-3">
          <div class="net-stage">
            <div class="px-3 py-2 border-b border-teal-500/15 flex flex-wrap items-center justify-between gap-2 text-xs bg-[#060d14]/90">
              <div class="flex flex-wrap items-center gap-2">
                <span class="live-dot" style="background:${STATE.global_frozen ? "#fb7185" : "#2dd4bf"}"></span>
                <span class="font-semibold xq-teal">Antigravity 全真后台多会话生态（不占左侧项目栏）</span>
                <span class="pill pill-cyan">👆 点击任意节点查看真实会话 I/O 与工具轨迹</span>
                <span class="mono xq-muted">${getActiveStageAgents().length} 真实会话 · ${asArr(STATE.papers).length} 实盘论文 · ${asArr(STATE.audits).length} 严审 · ${asArr(STATE.archived_agents).length} 沉淀</span>
              </div>
              <div class="flex flex-wrap items-center gap-1.5">
                ${killedExpCnt ? `<button class="btn py-0.5 px-2" data-act="toggle-killed-exps">${ui.showKilledExps ? "🪦 收起已斩杀分支" : "🪦 展开已斩杀探索"} (${killedExpCnt})</button>` : ""}
                <button class="btn btn-amber-soft py-0.5 px-2" data-act="open-timeline">⏳ 时间节点 (${asArr(STATE.checkpoints).length})</button>
                <button class="btn py-0.5 px-2" data-act="zoom-out">−</button>
                <button class="btn py-0.5 px-2" data-act="zoom-in">+</button>
                <button class="btn py-0.5 px-2" data-act="zoom-reset">重置</button>
              </div>
            </div>
            ${STATE.global_frozen ? `<div class="px-3 py-1.5 bg-rose-950/50 border-b border-rose-500/35 text-xs flex flex-wrap items-center justify-between gap-2"><span class="xq-rose font-semibold">⛔ 全局急停冻结中：${esc(STATE.freeze_reason || "等待最高权限用户解冻")}</span><button class="btn btn-emerald-soft py-0.5 px-2" data-copy-cmd="解冻科研生态系统并恢复推进">▶ 复制解冻指令</button></div>` : ""}
            <div class="net-scroll" style="max-height: 54vh;">${buildNetworkSVG()}</div>
          </div>

          <!-- 七阶段门控与科学回退状态条 -->
          <div class="xq-panel px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="font-semibold xq-teal mr-1">七阶段专职门控：</span>
              ${STAGE_ORDER.map((sid, i) => {
                const n = i + 1;
                const cls = currIdx > n ? "pill-emerald" : currIdx === n ? "pill-xhigh" : "pill-slate";
                const pre = currIdx > n ? "✓ " : currIdx === n ? "● " : "🔒 ";
                return `<span class="pill ${cls}">${pre}${esc(STAGE_META[sid].short)}</span>${i < STAGE_ORDER.length - 1 ? '<span class="xq-muted">→</span>' : ""}`;
              }).join("")}
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="pill pill-cyan mono">迭代 #${iterNo}</span>
              <span class="pill ${extGate.pillCls}">外援·Codex：${esc(extGate.badgeText)}</span>
              ${killedCnt ? `<span class="pill pill-rose font-semibold">🪦 已斩杀 Idea ${killedCnt} 项</span>` : ""}
              ${rewindCnt ? `<span class="pill pill-amber mono">↩ 回退 ${rewindCnt} 次</span>` : ""}
              ${STATE.stage_gate?.circuit_breaker_alert ? `<span class="pill pill-rose font-semibold">⚠️ 防死循环熔断预警</span>` : ""}
              ${STATE.stage_gate ? `<span class="pill pill-amber">${esc(STATE.stage_gate.title || "")}</span>` : ""}
            </div>
          </div>

          <!-- 真实主会话指挥台说明 + 真实对话实录（绝无假聊天框！） -->
          <div class="xq-panel p-3.5 space-y-2.5 text-xs">
            <div class="flex flex-wrap items-center justify-between gap-2 border-b border-teal-500/15 pb-2">
              <div class="flex items-center gap-2.5">
                ${renderRoleSVG("chief_director", 36, "cyan")}
                <div>
                  <div class="flex flex-wrap items-center gap-1.5">
                    <span class="font-semibold">极简守护壳 ↔ ${STATE.chief_generation ? `独立科研主管 Gen-${STATE.chief_generation}` : "独立科研主管（待命）"}</span>
                    <span class="pill pill-emerald">⚡ 独立真会话 · 可 70% 无感换代</span>
                    <span class="pill pill-cyan mono">同级平铺防误杀</span>
                    <span class="pill pill-xhigh mono">${esc(STATE.default_model || "Gemini 4 Neon")}</span>
                  </div>
                  <div class="xq-muted">你在左侧同一个 Antigravity 聊天框发令，外层极简守护壳自动转发给当前在岗的独立主管子会话（满 70% 时经 10 闸严审自动换代 Gen-(N+1) 接棒且绝不误杀在岗科研下属）。</div>
                </div>
              </div>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="xq-muted">点选复制常用命令发往主聊天框：</span>
              ${quickCmds.map(c => `<button class="btn py-0.5 px-2" data-copy-cmd="${esc(c)}">📋 ${esc(c)}</button>`).join("")}
            </div>
            <div class="space-y-2 max-h-[240px] overflow-y-auto pr-1">
              ${asArr(STATE.chief_chat).filter(m => m && typeof m === "object").map(m => {
                const isU = m.sender === "user";
                return `<div class="flex items-start gap-2 ${isU ? "flex-row-reverse" : ""}">${renderRoleSVG(isU ? "user_supreme" : "chief_director", 30, isU ? "cyan" : "teal")}<div class="max-w-[86%] space-y-1"><div class="flex items-center gap-1.5 ${isU ? "justify-end" : ""}"><span class="font-semibold ${isU ? "xq-cyan" : "xq-teal"}">${esc(m.sender_label)}</span><span class="mono xq-muted">${esc(m.timestamp || "")}</span></div><div class="${isU ? "chat-user" : "chat-chief"} px-3 py-2 whitespace-pre-line">${esc(m.text)}</div></div></div>`;
              }).join("") || `<div class="xq-sub p-3 xq-muted text-center">等待你在左侧主聊天框向唯一科研主管下达第一条真实指令…</div>`}
            </div>
          </div>
        </div>
      `;
    }

    function renderAcceptanceBadge(p) {
      const st = String(p.acceptance_status || "STATUS_UNVERIFIED");
      if (st === "ACCEPTED") {
        return `<span class="pill pill-emerald font-semibold">✓ 已接收 · ${esc(p.accepted_venue || "已同行评审")}</span>`;
      }
      if (st === "UNDER_REVIEW") {
        return `<span class="pill pill-amber font-semibold">⏳ 投稿在审（尚未接收）</span>`;
      }
      if (st === "PREPRINT_UNREVIEWED") {
        return `<span class="pill pill-rose font-semibold">⚠️ 未接收 · 仅 arXiv 预印本</span>`;
      }
      return `<span class="pill pill-rose font-semibold">❓ 接收状态未核实（暂按未接收）</span>`;
    }

    function renderPapersTab() {
      const papers = asArr(STATE.papers).filter(p => p && typeof p === "object");
      const accCnt = papers.filter(p => p.acceptance_status === "ACCEPTED").length;
      const revCnt = papers.filter(p => p.acceptance_status === "UNDER_REVIEW").length;
      const preCnt = papers.length - accCnt - revCnt;
      return `
        <div class="space-y-3 text-xs">
          <div class="xq-panel p-3.5 flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-3">
              ${renderRoleSVG("paper_vault", 42, "teal")}
              <div>
                <div class="text-sm font-semibold xq-teal">真实磁盘论文实证库（已实盘拉取校验 ${papers.length} 篇）</div>
                <div class="xq-muted">每篇论文均经 arXiv API 实盘拉取校验 64 位 SHA-256，并<strong class="xq-amber">强制标明是否已被同行评审接收</strong>（严禁把未接收预印本混同为顶会录用）。</div>
              </div>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="pill pill-emerald font-semibold">✓ 已接收 ${accCnt} 篇</span>
              ${revCnt ? `<span class="pill pill-amber font-semibold">⏳ 在审 ${revCnt} 篇</span>` : ""}
              <span class="pill pill-rose font-semibold">⚠️ 仅预印本/未接收 ${preCnt} 篇</span>
            </div>
          </div>
          ${papers.length ? papers.map(p => {
            const authStr = Array.isArray(p.authors) ? p.authors.slice(0, 6).map(x => asStr(x)).join(", ") : asStr(p.authors);
            const metrics = asArr(p.extracted_metrics);
            const hparams = asArr(p.key_hyperparams);
            return `
            <div class="xq-panel p-3.5 space-y-2">
              <div class="flex flex-wrap items-start justify-between gap-2 border-b border-teal-500/15 pb-2">
                <div class="space-y-1 min-w-0 flex-1">
                  <div class="flex flex-wrap items-center gap-1.5">
                    ${renderAcceptanceBadge(p)}
                    <span class="pill pill-emerald">✓ 原文已落盘</span>
                    <span class="mono font-semibold xq-cyan">${esc(p.paper_id)}</span>
                    <span class="pill pill-teal mono">arXiv:${esc(p.arxiv_id)}</span>
                    ${p.submitted_date ? `<span class="pill pill-slate mono">提交 ${esc(p.submitted_date)}</span>` : ""}
                  </div>
                  <div class="text-sm font-semibold">${esc(p.title)}</div>
                  <div class="xq-muted">${esc(authStr)} · 拉取会话：<span class="xq-teal">${esc(p.fetched_by)}</span> · ${esc(p.fetched_at || "")}</div>
                </div>
                <div class="flex gap-1.5">
                  ${/^https?:\/\//i.test(asStr(p.source_url)) ? `<a href="${esc(p.source_url)}" target="_blank" rel="noopener noreferrer" class="btn py-0.5 px-2">arXiv 摘要 ↗</a>` : ""}
                  ${/^https?:\/\//i.test(asStr(p.pdf_url)) ? `<a href="${esc(p.pdf_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-teal py-0.5 px-2">PDF 原文 ↗</a>` : ""}
                </div>
              </div>
              <div class="xq-sub px-2.5 py-1.5 flex flex-wrap justify-between gap-2">
                <span><strong class="${p.acceptance_status === "ACCEPTED" ? "xq-emerald" : "xq-amber"}">接收状态核验依据：</strong>${esc(p.acceptance_evidence || "未核实，请基线纠察员补查 arXiv comment / journal_ref")}</span>
                ${p.journal_ref ? `<span class="mono xq-emerald">journal_ref: ${esc(p.journal_ref)}</span>` : (p.arxiv_comment ? `<span class="mono xq-muted">comment: ${esc(asStr(p.arxiv_comment).slice(0, 80))}</span>` : "")}
              </div>
              <div class="xq-sub p-2 mono flex flex-wrap justify-between gap-2">
                <span>磁盘路径：<strong class="xq-teal">${esc(p.local_path)}</strong> (${(safeNum(p.size_bytes, 0) / 1024).toFixed(1)} KB)</span>
                <span class="xq-muted">SHA-256: <span class="xq-cyan">${esc(asStr(p.sha256).slice(0, 28))}…</span></span>
              </div>
              ${p.abstract_excerpt ? `<div class="xq-sub p-2.5"><span class="xq-teal font-semibold">原文摘要：</span>${esc(p.abstract_excerpt)}</div>` : ""}
              <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
                <div class="xq-sub p-2.5"><div class="font-semibold xq-emerald mb-1">核验核心指标与实测效果</div><ul class="list-disc pl-4 space-y-0.5">${metrics.map(x => `<li>${esc(x)}</li>`).join("") || "<li>详见落盘原文</li>"}</ul></div>
                <div class="xq-sub p-2.5"><div class="font-semibold xq-cyan mb-1">关键方法与超参口径</div><ul class="list-disc pl-4 space-y-0.5">${hparams.map(x => `<li>${esc(x)}</li>`).join("") || "<li>详见落盘原文</li>"}</ul></div>
              </div>
            </div>`;
          }).join("") : `<div class="xq-panel p-6 text-center xq-muted">暂无落盘论文。请在左侧主聊天框命令主管启动阶段 1 调研。</div>`}
        </div>`;
    }

    function renderAuditsTab() {
      const audits = asArr(STATE.audits).filter(a => a && typeof a === "object");
      const extConsults = asArr(STATE.external_consults).filter(x => x && typeof x === "object");
      const extCls = (v) => ["ADVISORY_PASS", "APPROVE", "ARBITRATION_APPROVED"].includes(v) ? "pill-emerald" : ["ADVISORY_CONCERNS", "REVISE", "STALE"].includes(v) ? "pill-amber" : ["ADVISORY_BLOCKER", "REJECT_FATAL", "ARBITRATION_NEEDED", "ERROR"].includes(v) ? "pill-rose" : v === "DISCUSSION_NOTE" ? "pill-cyan" : "pill-blue";
      const extGate = getExternalGateMeta();
      const perExpKeys = Object.keys(extGate.perExperiment || {}).filter(k => extGate.perExperiment[k] && typeof extGate.perExperiment[k] === "object");
      const extMarkup = `
        <div class="xq-panel p-3.5 space-y-2.5 border border-blue-500/30">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-semibold xq-blue">🧠 外援专家闸门台账（本地 Codex · gpt-6.3-astra / max）</span>
              <span class="pill pill-blue">蓝色常驻 · 免生命周期换代</span>
              <span class="pill ${extGate.pillCls} mono">${esc(extGate.stage)}/#${extGate.iteration}：${esc(extGate.status)}${extGate.mandatory ? "（必过）" : "（按需）"}</span>
              ${extGate.openBlockerCount ? `<span class="pill pill-rose mono">必改 ${extGate.openBlockerCount} 项</span>` : ""}
              ${extGate.staleFiles.length ? `<span class="pill pill-amber mono">指纹过期 ${extGate.staleFiles.length} 文件</span>` : ""}
              <span class="pill pill-blue mono">${extConsults.length} 次</span>
            </div>
            <button class="btn btn-blue-soft py-0.5 px-2" data-copy-cmd="请调用外援专家 Codex (gpt-6.3-astra / max, mode=GATE_REVIEW) 只读正式送审当前阶段产出并输出结构化 JSON 裁定，写入大屏">📋 正式送审指令</button>
          </div>
          ${perExpKeys.length ? `<div class="flex flex-wrap items-center gap-1.5"><span class="xq-muted">分实验组独立闸门（阶段 4/5/6）：</span>${perExpKeys.map(k => { const ev = extGate.perExperiment[k]; const cls = ev.status === "APPROVED" ? "pill-emerald" : ["NEEDS_REVISION", "STALE"].includes(ev.status) ? "pill-amber" : ["BLOCKED", "ARBITRATION", "ERROR"].includes(ev.status) ? "pill-rose" : "pill-blue"; return `<span class="pill ${cls} mono">${esc(k)}: ${esc(ev.status)}${ev.open_blocker_count ? `(${ev.open_blocker_count})` : ""}</span>`; }).join("")}</div>` : ""}
          ${extConsults.length ? extConsults.map(c => {
            const bis = asArr(c.blocking_issues).filter(b => b && typeof b === "object");
            const mns = asArr(c.minor_notes).filter(m => m && typeof m === "object");
            const fcnt = (c.file_hashes && typeof c.file_hashes === "object") ? Object.keys(c.file_hashes).length : 0;
            return `
            <div class="xq-sub p-3 space-y-1.5">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="pill ${extCls(c.verdict)} mono">${esc(c.verdict)}</span>
                  <span class="pill ${c.mode === "DISCUSSION" ? "pill-cyan" : "pill-blue"} mono">${esc(c.mode || "GATE_REVIEW")}</span>
                  <span class="mono font-semibold xq-blue">${esc(c.consult_id)}</span>
                  <span class="pill pill-slate mono">${esc(c.kind)}${c.review_round ? `·R${safeNum(c.review_round, 1)}` : ""}</span>
                  ${c.experiment_id ? `<span class="pill pill-teal mono">${esc(c.experiment_id)}</span>` : ""}
                  ${c.stage ? `<span class="pill pill-slate mono">${esc(c.stage)}/#${safeNum(c.iteration, 1)}</span>` : ""}
                  <span class="font-semibold">${esc(c.title)}</span>
                </div>
                <span class="mono xq-muted">${esc(c.model || "gpt-6.3-astra")} / ${esc(c.effort || "max")} · ${safeNum(c.duration_sec, 0)}s · ${esc(c.created_at || "")}</span>
              </div>
              <div class="xq-muted">发起方：${esc(c.requested_by || "唯一科研主管")}${fcnt ? ` · 指纹绑定 ${fcnt} 份文件` : ""}${bis.length ? ` · 必改 ${bis.length} 项` : ""}${mns.length ? ` · 建议 ${mns.length} 条` : ""}${c.session_id ? ` · session=${esc(tailId(c.session_id, 12))}` : ""}</div>
              ${c.downgraded_reason ? `<div class="xq-amber">⚠ 安全降级：${esc(c.downgraded_reason)}</div>` : ""}
              ${asArr(c.dropped_files).filter(Boolean).length ? `<div class="xq-amber mono">⚠ 较上轮移除文件：${esc(asArr(c.dropped_files).filter(Boolean).join("、"))}</div>` : ""}
              ${bis.length ? `<div class="space-y-1">${bis.map(b => { const isFix = asStr(b.status).toUpperCase() === "FIXED"; return `<div class="p-1.5 rounded ${isFix ? "bg-[#062019] border border-emerald-500/35" : "bg-[#1a0910] border border-rose-500/30"}"><span class="pill ${isFix ? "pill-emerald" : "pill-rose"} mono">${esc(b.id)}·${esc(b.status || "OPEN")}</span> <span class="mono xq-muted">${esc(b.location || "")}</span> ${esc(b.description || "")}</div>`; }).join("")}</div>` : ""}
              ${mns.length ? `<div class="xq-muted">建议（不阻断）：${mns.map(m => `[${esc(m.id)}] ${esc(m.note || "")}`).join("；")}</div>` : ""}
              <div class="p-2 rounded bg-[#050b11] border border-blue-500/25 whitespace-pre-wrap">${esc(c.response_body || c.error || c.summary || "")}</div>
              ${c.report_md_path ? `<div class="mono xq-muted">落盘报告：${esc(c.report_md_path)}</div>` : ""}
            </div>`;
          }).join("") : `<div class="xq-muted text-center p-2">尚无外援审核记录。阶段 1–7 推进前均须获蓝色联网外援「外援·Codex」APPROVE（阶段 0 按需）；点击主图主管右侧蓝色节点可切换「正式送审」或「协作讨论」。</div>`}
        </div>`;
      return `
        <div class="space-y-3 text-xs">
          <div class="xq-panel p-3"><span class="text-sm font-semibold xq-teal">全生态真实严审台账（共 ${audits.length} 份）</span></div>
          ${audits.length ? audits.map(a => {
            const avCls = ["VETO_BLOCKER", "REJECT"].includes(a.verdict) ? "pill-rose" : a.verdict === "SUPREME_OVERRIDE" ? "pill-amber" : a.verdict === "PASS" ? "pill-emerald" : "pill-slate";
            return `
            <div class="xq-panel p-3.5 space-y-2">
              <div class="flex flex-wrap items-center gap-1.5">
                <span class="pill ${avCls} mono">${esc(a.verdict)}</span>
                <span class="mono font-semibold xq-cyan">${esc(a.audit_id)}</span>
                <span class="pill pill-slate">${esc(a.audit_type)}</span>
                <span class="font-semibold text-sm">${esc(a.target_subject)}</span>
              </div>
              <div class="xq-muted">审核会话：${esc(a.auditor_role)} → 审查对象：${esc(a.target_label)} · ${esc(a.created_at || "")}</div>
              <div class="xq-sub p-2.5">${esc(a.summary)}</div>
              ${asArr(a.findings).filter(f => f && typeof f === "object").map(f => `<div class="xq-sub p-2"><span class="pill ${f.resolved ? "pill-emerald" : "pill-rose"}">${esc(f.severity || "INFO")}</span> <strong>${esc(f.category || "")}</strong>：${esc(f.description || "")} <div class="mono xq-muted mt-0.5">溯源：${esc(f.evidence_ref || "")}</div></div>`).join("")}
            </div>`;
          }).join("") : `<div class="xq-panel p-6 text-center xq-muted">尚无严审记录。</div>`}
          ${extMarkup}
        </div>`;
    }

    function renderHandoffsTab() {
      const hos = asArr(STATE.handoffs).filter(h => h && typeof h === "object");
      if (!hos.length) return `<div class="xq-panel p-6 text-center space-y-2 text-xs"><div class="flex justify-center">${renderRoleSVG("handoff_auditor", 48, "amber")}</div><div class="text-sm font-semibold">尚无 70% 上下文代际交接单</div><p class="xq-muted">当任意真实后台会话（含独立科研主管 Gen-N）上下文达到 70% 或你发令演练 70% 换代时，工作交接审核员真实会话将执行 10 闸 6 红线严审并把全文与逐项得分公开展示在此。</p></div>`;
      return `<div class="space-y-3 text-xs">${hos.map(h => `
        <div class="xq-panel p-3.5 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-teal-500/15 pb-2">
            <div class="flex flex-wrap items-center gap-1.5"><span class="mono font-semibold xq-cyan">${esc(h.handoff_id)}</span><span class="font-semibold">${esc(h.outgoing_label)} → ${esc(h.incoming_label)}</span><span class="pill ${h.status === "APPROVED_TRANSFERRED" ? "pill-emerald" : h.status === "APPROVED_READY_TRANSFER" ? "pill-cyan" : "pill-rose"}">${esc(h.status)}</span></div>
            <span class="mono xq-amber">触发水位 ${safeNum(h.trigger_context_pct, 70)}%</span>
          </div>
          ${asArr(h.audit_history).filter(a => a && typeof a === "object").map(a => {
            const vterms = asArr(a.vague_terms_detected);
            const gscores = asArr(a.gate_scores).filter(g => g && typeof g === "object");
            const revs = asArr(a.required_revisions);
            return `
            <div class="xq-sub p-3 space-y-2">
              <div class="flex flex-wrap justify-between items-center gap-2 font-semibold">
                <span>Round ${esc(a.review_round)} · ${esc(a.auditor_label)}</span>
                <span class="${a.verdict === "PASS" ? "xq-emerald" : "xq-rose"} mono">${esc(a.total_score ?? 0)}/100 · ${esc(a.verdict)}</span>
              </div>
              ${vterms.length ? `<div class="xq-rose">⛔ 命中模糊词：${esc(vterms.join("、"))}</div>` : ""}
              ${gscores.length ? `<div class="grid grid-cols-1 md:grid-cols-2 gap-1.5">${gscores.map(g => `<div class="p-2 rounded bg-[#050b11] border border-teal-500/15"><div class="flex justify-between gap-1"><span><span class="mono font-semibold">${esc(g.gate_id)}</span> ${esc(g.gate_name)} ${g.fatal ? '<span class="pill pill-rose">红线</span>' : ""}</span><span class="mono font-semibold ${g.passed ? "xq-emerald" : "xq-rose"}">${esc(g.score ?? 0)}/${esc(g.weight ?? 0)}</span></div><div class="xq-muted mt-0.5">${esc(g.findings)}</div></div>`).join("")}</div>` : ""}
              ${revs.length ? `<div class="xq-amber">整改清单：${esc(revs.join("；"))}</div>` : `<div class="xq-emerald">✓ 10 闸 6 红线全项达标放行，准予同级换代与封存。</div>`}
            </div>`;
          }).join("")}
        </div>`).join("")}</div>`;
    }

    function renderVaultTab() {
      const arch = asArr(STATE.archived_agents).filter(a => a && typeof a === "object");
      const killed = asArr(STATE.killed_ideas).filter(k => k && typeof k === "object");
      const rewinds = asArr(STATE.stage_rewinds).filter(r => r && typeof r === "object");
      if (!arch.length && !killed.length && !rewinds.length) return `<div class="xq-panel p-6 text-center space-y-2 text-xs"><div class="flex justify-center">${renderRoleSVG("vault_node", 48, "teal")}</div><div class="text-sm font-semibold">智能体与斩杀尸检沉淀库当前为空</div><p class="xq-muted">待任意真实会话达 70% 换代封存、阶段切换归档，或实验触发 Kill 线斩杀 Idea 回退阶段时，其人生总结与《斩杀尸检报告》将永久沉积于此，防止后续迭代失忆重踩旧坑。</p></div>`;
      const killedMarkup = killed.length ? `
        <div class="xq-panel p-3.5 space-y-2.5 border border-rose-500/30">
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-rose-500/20 pb-2">
            <span class="text-sm font-semibold xq-rose">🪦 已斩杀 Idea 尸检档案（共 ${killed.length} 项 · 回退阶段永久避坑铁律）</span>
            <span class="pill pill-amber mono">科学阶段回退 ${rewinds.length} 次</span>
          </div>
          ${killed.map(k => {
            const kCrit = asArr(k.triggered_kill_criteria);
            const kLess = asArr(k.do_not_repeat_lessons);
            const kAssets = asArr(k.reusable_assets);
            return `
            <div class="xq-sub p-3 space-y-2">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="pill pill-rose mono font-semibold">${esc(k.kill_id)}</span>
                  <span class="font-semibold text-sm">${esc(k.idea_id)} · ${esc(k.codename)}</span>
                  <span class="pill pill-amber mono">${esc(k.killed_from_stage)} ↩ ${esc(k.rewound_to_stage)}</span>
                </div>
                <span class="mono xq-muted">${esc(k.killed_at || "")} · ${esc(k.authorized_by || "")}</span>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
                <div class="p-2 rounded bg-[#050b11] border border-rose-500/20"><div class="font-semibold xq-rose mb-1">触发证伪 Kill Criteria 与实测败因</div><div>${esc(k.empirical_metrics_summary || "")}</div>${kCrit.length ? `<div class="mt-1 flex flex-wrap gap-1">${kCrit.map(c => `<span class="pill pill-rose mono">${esc(c)}</span>`).join("")}</div>` : ""}<div class="xq-muted mt-1">根因：${esc(k.root_cause_analysis || "")}</div></div>
                <div class="p-2 rounded bg-[#050b11] border border-amber-500/20"><div class="font-semibold xq-amber mb-1">禁止重踩清单（继任阶段强制继承）</div><ul class="list-disc pl-4 space-y-0.5">${kLess.map(x => `<li>${esc(x)}</li>`).join("") || "<li>无</li>"}</ul>${kAssets.length ? `<div class="xq-emerald mt-1">可复用资产：${esc(kAssets.join("；"))}</div>` : ""}</div>
              </div>
              ${k.vault_file ? `<div class="mono xq-muted">尸检落盘：${esc(k.vault_file)}</div>` : ""}
            </div>`;
          }).join("")}
        </div>` : "";
      const rewindsMarkup = rewinds.length ? `
        <div class="xq-panel p-3.5 space-y-2 border border-amber-500/25">
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-amber-500/20 pb-2">
            <span class="text-sm font-semibold xq-amber">↩ 科学阶段回退时间线（共 ${rewinds.length} 次 · 保留全部实证资产）</span>
          </div>
          ${rewinds.map(rw => `
            <div class="xq-sub p-2.5 space-y-1">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="pill pill-amber mono font-semibold">${esc(rw.rewind_id)}</span>
                  <span class="pill pill-slate mono">${esc(rw.rewind_kind || "STAGE_REWIND")}</span>
                  <span class="font-semibold mono">${esc(rw.from_stage)} ↩ ${esc(rw.to_stage)}</span>
                  <span class="pill pill-cyan mono">迭代 #${safeNum(rw.iteration_after, 1)}</span>
                  ${rw.kill_id ? `<span class="pill pill-rose mono">${esc(rw.kill_id)}</span>` : ""}
                  ${rw.consecutive_rewind_warning ? `<span class="pill pill-rose font-semibold">⚠️ 熔断预警</span>` : ""}
                </div>
                <span class="mono xq-muted">${esc(rw.timestamp || "")} · ${esc(rw.checkpoint_id || "")}</span>
              </div>
              <div>${esc(rw.reason || "")}</div>
              <div class="mono xq-muted">触发者：${esc(rw.triggered_by || "")} · 回收节点：${asArr(rw.archived_agent_ids).length} 位</div>
            </div>`).join("")}
        </div>` : "";
      const archMarkup = arch.map(a => {
        const ls = (a.life_summary && typeof a.life_summary === "object") ? a.life_summary : {};
        const traj = asArr(a.life_trajectory).filter(e => e && typeof e === "object");
        return `
        <div class="xq-panel p-3.5 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-teal-500/15 pb-2">
            <div class="flex items-center gap-2.5">${renderRoleSVG(a.role_id, 42, "teal")}<div><div class="flex flex-wrap items-center gap-1.5"><span class="font-semibold text-sm">${esc(displayName(a))}</span><span class="pill pill-slate mono">已退役封存</span><span class="pill pill-teal mono">ctx ${esc(fmtTok(a.context_used_tokens))} / ${esc(fmtTok(a.context_limit_tokens || 512000))}</span>${a.handoff_id ? `<span class="pill pill-teal mono">${esc(a.handoff_id)}</span>` : ""}${a.archived_by ? `<span class="pill pill-cyan">编纂：${esc(a.archived_by)}</span>` : ""}</div><div class="mono xq-muted">原会话 ${esc(a.conversation_id || "")} · 归档于 ${esc(a.archived_at || "")}${a.successor_id ? ` · 继任 ${esc(a.successor_id)}` : ""}</div></div></div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
            <div class="xq-sub p-2.5"><div class="font-semibold xq-emerald mb-1">人生总结 · 核心贡献</div><ul class="list-disc pl-4 space-y-0.5">${asArr(ls.core_contributions).map(x => `<li>${esc(x)}</li>`).join("") || "<li>无</li>"}</ul></div>
            <div class="xq-sub p-2.5"><div class="font-semibold xq-rose mb-1">人生总结 · 拦截隐患</div><ul class="list-disc pl-4 space-y-0.5">${asArr(ls.defects_intercepted).map(x => `<li>${esc(x)}</li>`).join("") || "<li>无</li>"}</ul></div>
            <div class="xq-sub p-2.5"><div class="font-semibold xq-amber mb-1">人生总结 · 踩坑反思</div><ul class="list-disc pl-4 space-y-0.5">${asArr(ls.mistakes_and_reflections).map(x => `<li>${esc(x)}</li>`).join("") || "<li>无</li>"}</ul></div>
            <div class="xq-sub p-2.5"><div class="font-semibold xq-cyan mb-1">人生总结 · 给继任者忠告</div><ul class="list-disc pl-4 space-y-0.5">${asArr(ls.advice_to_successor).map(x => `<li>${esc(x)}</li>`).join("") || "<li>无</li>"}</ul></div>
          </div>
          ${traj.length ? `<div class="space-y-1"><div class="font-semibold xq-teal">生前人生轨迹（${traj.length} 条）</div>${traj.map(e => `<div class="xq-sub p-2 flex justify-between gap-2"><span><strong>[${esc(e.phase)}]</strong> ${esc(e.summary)} — <span class="xq-muted">${esc(e.detail)}</span></span><span class="mono xq-muted">${esc(e.context_pct ?? 0)}%</span></div>`).join("")}</div>` : ""}
        </div>`;
      }).join("");
      return `<div class="space-y-3 text-xs">${killedMarkup}${rewindsMarkup}${archMarkup}</div>`;
    }

    function renderLogsTab() {
      const q = asStr(ui.logSearch).trim().toLowerCase();
      const logs = [...asArr(STATE.logs)].filter(l => l && typeof l === "object").reverse().filter(l => {
        if (ui.logCat !== "ALL" && l.category !== ui.logCat) return false;
        if (q && !`${asStr(l.action)} ${asStr(l.actor_label)} ${asStr(l.target_label)} ${asStr(l.detail)} ${asStr(l.verdict)}`.toLowerCase().includes(q)) return false;
        return true;
      });
      const cats = ["ALL", "GOAL", "STAGE_GATE", "STAGE_REWIND", "IDEA_KILL", "DISPATCH", "SUBAGENT", "PAPER_GROUNDING", "AUDIT", "EXTERNAL_EXPERT", "HANDOFF", "ARCHIVE", "TIME_TRAVEL", "EMERGENCY_STOP", "SYSTEM"];
      return `
        <div class="space-y-3 text-xs">
          <div class="xq-panel p-2.5 flex flex-wrap gap-2">
            <input id="log-q-in" class="xq-input flex-1 min-w-[160px]" value="${esc(ui.logSearch)}" placeholder="按会话、角色、论文号或关键字检索真实日志..." />
            <select id="log-cat-sel" class="xq-input w-44">${cats.map(c => `<option value="${c}" ${ui.logCat === c ? "selected" : ""}>类别：${c}</option>`).join("")}</select>
          </div>
          ${logs.map(l => {
            const vCls = ["VETO_BLOCKER","REJECT","BLOCKED","ROLLED_BACK","KILLED_REWOUND","KILLED_BRANCH","REWOUND","FROZEN","COMPACTION_ALERT","CIRCUIT_BREAKER_ALERT","ADVISORY_BLOCKER","REJECT_FATAL","ARBITRATION_NEEDED","ERROR"].includes(l.verdict)
              ? "pill-rose"
              : ["THRESHOLD_HIT","SUPREME_OVERRIDE","SANITIZED","ADVISORY_CONCERNS","REVISE","STALE"].includes(l.verdict)
                ? "pill-amber"
                : ["PASS","APPROVED","CONCLUDED","VERIFIED","RESUMED","ADOPTED","REGISTERED","ARCHIVED","DELIVERED","OK","ADVISORY_PASS","APPROVE","ARBITRATION_APPROVED"].includes(l.verdict)
                  ? "pill-emerald"
                  : l.verdict === "DISCUSSION_NOTE" ? "pill-cyan" : "pill-slate";
            return `<div class="xq-panel p-3 space-y-1"><div class="flex flex-wrap justify-between gap-2"><div class="flex flex-wrap items-center gap-1.5"><span class="mono xq-muted">#${esc(l.seq ?? 0)}</span><span class="pill pill-slate">${esc(l.category)}</span><span class="mono xq-cyan font-semibold">${esc(l.action)}</span><span class="pill ${vCls}">${esc(l.verdict)}</span></div><span class="mono xq-muted">${esc(l.timestamp)} · ctx ${esc(l.actor_context_pct ?? 0)}%</span></div><div class="font-medium">${esc(l.actor_label)} <span class="xq-teal">→</span> ${esc(l.target_label)}</div><div>${esc(l.detail)}</div></div>`;
          }).join("")}
        </div>`;
    }

