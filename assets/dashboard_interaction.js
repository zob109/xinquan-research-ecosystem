    function renderExternalExpertDrawer() {
      const items = asArr(STATE.external_consults).filter(x => x && typeof x === "object");
      const extGate = getExternalGateMeta();
      const extCls = (v) => v === "ADVISORY_PASS" ? "pill-emerald" : v === "ADVISORY_CONCERNS" ? "pill-amber" : ["ADVISORY_BLOCKER", "ERROR"].includes(v) ? "pill-rose" : v === "DISCUSSION_NOTE" ? "pill-cyan" : "pill-blue";
      const quickKinds = [
        ["PLAN_REVIEW", "审实验方案"],
        ["CODE_REVIEW", "审代码"],
        ["CONFIG_REVIEW", "审参数配置"],
        ["IDEA_DISCUSSION", "讨论 Idea"],
      ];
      return `
        <div class="drawer-mask" data-close-drawer="1">
          <div class="drawer-sheet" onclick="event.stopPropagation()">
            <div class="p-3.5 border-b border-blue-500/30 space-y-2.5 text-xs">
              <div class="flex items-start justify-between gap-2">
                <div class="flex items-center gap-3 min-w-0">
                  ${renderRoleSVG("external_expert", 46, "blue")}
                  <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-1.5">
                      <span class="text-sm font-semibold xq-blue">外援专家 · Codex</span>
                      <span class="pill pill-blue mono">max</span>
                      <span class="pill pill-blue mono">gpt-6.3-astra</span>
                      <span class="pill pill-slate">只读沙箱</span>
                      <span class="pill ${extGate.pillCls} mono">${esc(extGate.badgeText)}</span>
                    </div>
                    <div class="xq-muted">蓝色常驻审稿闸门（免 70% 生命周期换代与阶段回收；须获 ADVISORY_PASS 认可方可推进阶段，未获认可须整改重审，已记录 ${items.length} 次）</div>
                  </div>
                </div>
                <button class="btn py-1 px-2.5" data-close-drawer="1">✕</button>
              </div>
              <div class="xq-sub p-2 flex flex-wrap items-center justify-between gap-2 border border-blue-500/25">
                <span><strong class="xq-blue">当前闸门（${esc(extGate.stage)} / 迭代 #${extGate.iteration}）：</strong>${extGate.approved ? "已取得外援认可（ADVISORY_PASS），允许与内部审查官一同放行" : extGate.status === "BLOCKED" ? "致命打回（ADVISORY_BLOCKER），须整改重审通过后方可推进" : extGate.status === "NEEDS_REVISION" ? "存在问题（ADVISORY_CONCERNS），须修改重审至 ADVISORY_PASS" : extGate.status === "ERROR" ? "最近审核异常（ERROR），请重新送审" : "尚未取得本阶段外援认可（待审），推进下一阶段前必过此关"}</span>
                <span class="pill pill-blue mono">免换代·常驻</span>
              </div>
              <div class="flex flex-wrap gap-1.5">
                ${quickKinds.map(([k, lbl]) => `<button class="btn btn-blue-soft py-1 px-2" data-copy-cmd="请调用外援专家 Codex (gpt-6.3-astra / max, kind=${k}) 只读${lbl}并给出放行裁定 VERDICT，落盘且刷新大屏">📋 ${lbl}</button>`).join("")}
              </div>
            </div>
            <div class="flex-1 overflow-y-auto p-3.5 space-y-3 text-xs">
              ${items.length ? items.map((c, idx) => `
                <div class="io-card p-3 space-y-2 border border-blue-500/25">
                  <div class="flex flex-wrap justify-between gap-2 border-b border-blue-500/20 pb-1.5">
                    <div class="flex flex-wrap items-center gap-1.5"><span class="mono font-bold xq-blue">#${items.length - idx}</span><span class="pill ${extCls(c.verdict)} mono">${esc(c.verdict)}</span><span class="pill pill-slate mono">${esc(c.kind)}</span>${c.stage ? `<span class="pill pill-slate mono">${esc(c.stage)}/#${safeNum(c.iteration, 1)}</span>` : ""}<span class="font-semibold">${esc(c.title)}</span></div>
                    <span class="mono xq-muted">${esc(c.created_at || "")} · ${safeNum(c.duration_sec, 0)}s</span>
                  </div>
                  <div class="io-in-box p-2.5 space-y-1">
                    <div class="font-semibold xq-cyan">📥 会诊提问（发起方：${esc(c.requested_by || "唯一科研主管")}）</div>
                    <pre class="io-pre">${esc(c.prompt || "")}</pre>
                  </div>
                  <div class="${["ADVISORY_BLOCKER", "ERROR"].includes(c.verdict) ? "io-out-box-rose" : "io-out-box-blue"} p-2.5 space-y-1">
                    <div class="font-semibold xq-blue">📤 Codex (${esc(c.model || "gpt-6.3-astra")} / ${esc(c.effort || "max")}) 只读裁定与回复</div>
                    <pre class="io-pre">${esc(c.response_body || c.error || c.summary || "")}</pre>
                    <div class="flex flex-wrap gap-1 pt-1">
                      ${c.session_id ? `<button class="btn btn-blue-soft py-0 px-1.5" data-copy-cmd="继续追问外援专家 Codex (resume=${esc(c.session_id)}): ">🔄 复制续聊指令</button>` : ""}
                      ${c.report_md_path ? `<span class="pill pill-blue mono">${esc(c.report_md_path)}</span>` : ""}
                    </div>
                  </div>
                </div>`).join("") : `<div class="xq-sub p-4 xq-muted text-center">暂无审核记录。点击上方任意快捷按钮复制指令发往主聊天框即可送审本地 Codex（gpt-6.3-astra / max，蓝色常驻节点，免 70% 生命周期换代，未获 ADVISORY_PASS 认可阻断阶段推进）。</div>`}
            </div>
          </div>
        </div>`;
    }

    function renderAgentDrawer() {
      if (!ui.selectedAgentId) return "";
      if (ui.selectedAgentId === "NODE_EXTERNAL_CODEX") return renderExternalExpertDrawer();
      const ag = asArr(STATE.agents).find(a => a && a.agent_id === ui.selectedAgentId);
      if (!ag) return "";
      const p = safeNum(ag.context_pct, 0);
      const fill = p >= 70 ? "#fb7185" : p >= 60 ? "#fbbf24" : "linear-gradient(90deg,#14b8a6,#22d3ee)";
      const ios = asArr(ag.io_records).filter(r => r && typeof r === "object");
      const tools = asArr(ag.tool_calls).filter(t => t && typeof t === "object");
      const isRun = ag.live_state === "running";
      const isErr = ag.live_state === "errored" || ag.live_state === "killed";
      const isStopped = ag.live_state === "stopped";
      const statePill = isRun
        ? `<span class="pill pill-cyan mono"><span class="live-dot-pulse" style="background:#22d3ee"></span>正在干活 (running)</span>`
        : isErr
          ? `<span class="pill pill-rose mono">⛔ ${esc(ag.live_state)}</span>`
          : isStopped
            ? `<span class="pill pill-amber mono">⏸ 已停止/失联 (stopped)</span>`
            : `<span class="pill pill-emerald mono">✓ 已交付 (${esc(ag.live_state || "idle")})</span>`;

      let tabBody = "";
      if (ui.drawerTab === "io") {
        tabBody = ios.length ? ios.map((rec, i) => {
          const v = String(rec.output?.verdict || "DELIVERED");
          const bad = ["VETO_BLOCKER", "REJECT", "BLOCKED"].includes(v);
          const inProg = v === "IN_PROGRESS";
          const isPassLike = ["PASS", "APPROVED", "DELIVERED", "COMPLETED", "VERIFIED", "DONE", "READY"].includes(v) || v.startsWith("APPROVED_") || v.startsWith("PASS_");
          const vCls = bad ? "pill-rose" : inProg ? "pill-cyan" : v === "SUPREME_OVERRIDE" ? "pill-amber" : isPassLike ? "pill-emerald" : "pill-slate";
          const vTxtCls = bad ? "xq-rose" : inProg ? "xq-cyan" : v === "SUPREME_OVERRIDE" ? "xq-amber" : isPassLike ? "xq-emerald" : "xq-muted";
          const snapTools = (Array.isArray(rec.tool_calls_snapshot) ? rec.tool_calls_snapshot : (i === 0 ? tools : [])).filter(t => t && typeof t === "object");
          const recArts = asArr(rec.output?.artifacts);
          return `
            <div class="io-card p-3 space-y-2.5">
              <div class="flex flex-wrap justify-between gap-2 border-b border-teal-500/15 pb-1.5">
                <div class="flex flex-wrap items-center gap-1.5"><span class="mono font-bold xq-cyan">#${ios.length - i}</span><span class="font-semibold">${esc(rec.title)}</span><span class="pill ${vCls} mono">${inProg ? "● 执行中" : esc(v)}</span></div>
                <span class="mono xq-muted">${esc(rec.timestamp)} · ctx ${rec.context_pct ?? 0}%</span>
              </div>
              <div class="io-in-box p-2.5 space-y-1">
                <div class="font-semibold xq-cyan">📥 真实输入 Prompt（来源：${esc(rec.input?.from || "唯一科研主管")}）</div>
                <pre class="io-pre">${esc(rec.input?.prompt || "")}</pre>
              </div>
              ${snapTools.length ? `<div class="xq-sub p-2 space-y-1"><div class="font-semibold xq-teal">🔧 执行动作（${snapTools.length} 步）</div><div class="flex flex-wrap gap-1">${snapTools.map((t, ti) => `<span class="pill pill-slate mono">#${ti + 1} ${esc(t.tool)}${t.summary ? ` · ${esc(asStr(t.summary).slice(0, 36))}` : ""}</span>`).join("")}</div></div>` : ""}
              <div class="${bad ? "io-out-box-rose" : "io-out-box"} p-2.5 space-y-1">
                <div class="font-semibold ${vTxtCls}">${inProg ? "⏳ 当前执行进展" : `📤 真实会话输出（交付给：${esc(rec.output?.to || "唯一科研主管")}）`}</div>
                <div class="font-medium">${esc(rec.output?.summary || "")}</div>
                <pre class="io-pre">${esc(rec.output?.deliverable_body || "")}</pre>
                ${recArts.length ? `<div class="flex flex-wrap gap-1 pt-1">${recArts.map(a => `<span class="pill pill-teal mono">${esc(a)}</span>`).join("")}</div>` : ""}
              </div>
            </div>`;
        }).join("") : `<div class="xq-sub p-4 xq-muted text-center">该真实会话刚刚拉起，等待首条任务派发。</div>`;
      } else if (ui.drawerTab === "tools") {
        const excerpt = asArr(ag.transcript_excerpt);
        tabBody = `
          <div class="xq-panel p-3 space-y-2">
            <div class="font-semibold xq-teal">🔧 真实工具调用轨迹（共 ${tools.length} 条）</div>
            ${ag.state_detail ? `<div class="xq-sub p-2 mono xq-cyan">当前/最近实况：${esc(ag.state_detail)}</div>` : ""}
            <div class="mono xq-muted break-all">Transcript 路径：${esc(ag.transcript_uri || "后台子会话实录")}</div>
            ${tools.length ? tools.map((t, i) => `<div class="xq-sub p-2 flex justify-between gap-2"><span class="mono xq-cyan">#${i + 1} ${esc(t.tool)}</span><span class="xq-muted truncate">${esc(t.summary || t.timestamp || "")}</span></div>`).join("") : `<div class="xq-muted">暂无独立工具调用记录。</div>`}
          </div>
          ${excerpt.length ? `<div class="xq-panel p-3 space-y-1.5"><div class="font-semibold xq-teal">📜 真实 Transcript 原文摘录</div><pre class="io-pre">${esc(excerpt.join("\n"))}</pre></div>` : ""}`;
      } else {
        const traj = asArr(ag.life_trajectory).filter(e => e && typeof e === "object");
        tabBody = `<div class="xq-panel p-3 space-y-2"><div class="font-semibold xq-teal">在岗人生轨迹（${traj.length} 条）</div>${[...traj].reverse().map(e => `<div class="xq-sub p-2"><div class="flex justify-between"><span class="font-semibold">[${esc(e.phase)}] ${esc(e.summary)}</span><span class="mono xq-muted">${esc(e.context_pct ?? 0)}%</span></div><div class="xq-muted mt-0.5">${esc(e.detail)}</div></div>`).join("")}</div>`;
      }

      return `
        <div class="drawer-mask" data-close-drawer="1">
          <div class="drawer-sheet" onclick="event.stopPropagation()">
            <div class="p-3.5 border-b border-teal-500/20 space-y-2.5 text-xs">
              <div class="flex items-start justify-between gap-2">
                <div class="flex items-center gap-3 min-w-0">
                  ${renderRoleSVG(ag.role_id, 46, isErr ? "rose" : isStopped ? "amber" : isRun ? "cyan" : "teal")}
                  <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-1.5">
                      <span class="text-sm font-semibold">${esc(displayName(ag))}</span>
                      <span class="pill ${ag.thinking_effort === "xhigh" ? "pill-xhigh" : "pill-high"} mono">${esc(ag.thinking_effort)}</span>
                      ${statePill}
                    </div>
                    <div class="mono xq-muted truncate">Type: ${esc(ag.subagent_type)} · Model: ${esc(ag.model)}</div>
                    ${ag.conversation_id ? `<div class="flex items-center gap-1.5 mt-1"><span class="pill pill-cyan mono">conversation://${esc(tailId(ag.conversation_id, 18))}</span><button class="btn py-0 px-1.5" data-copy-cmd="conversation://${esc(ag.conversation_id)}">复制会话链接</button></div>` : ""}
                  </div>
                </div>
                <button class="btn py-1 px-2.5" data-close-drawer="1">✕</button>
              </div>
              <div class="xq-sub px-2.5 py-2 flex items-center justify-between gap-2">
                <div class="min-w-0"><span class="font-semibold ${isRun ? "xq-cyan" : "xq-teal"}">${isRun ? "⚡ 此刻正在干嘛：" : "📌 最近工作实况："}</span><span class="mono">${esc(ag.state_detail || (ios[0]?.title ? `已交付：${ios[0].title}` : "待命中"))}</span></div>
                <button class="btn py-0.5 px-2 shrink-0" data-copy-cmd="查岗：检查 ${esc(displayName(ag))} (${esc(ag.conversation_id || ag.agent_id)}) 此刻正在调用什么工具并刷新大屏">🔍 查岗</button>
              </div>
              <div class="space-y-1">
                ${(() => {
                  const usedTok = Math.max(0, safeNum(ag.context_used_tokens, 0));
                  const limTok = safeNum(ag.context_limit_tokens, 512000) || 512000;
                  const remTok = Math.max(0, limTok - usedTok);
                  const thPct = safeNum(ag.handoff_threshold_pct, 70);
                  const thTok = Math.round((limTok * thPct) / 100);
                  return `<div class="flex flex-wrap justify-between gap-1"><span class="xq-muted">真实 Transcript 上下文水位（${thPct}% 强制换代线 ${thTok.toLocaleString()}${ag.token_source === "exact_api" ? " · 精确API Token" : ""}）${ag.compaction_detected ? ' <span class="pill pill-rose font-semibold">⚠️ 检测到平台隐式压缩</span>' : ""}</span><span class="mono font-semibold xq-teal">当前 ${usedTok.toLocaleString()} / 总长 ${limTok.toLocaleString()} tok（${p.toFixed(1)}% · 剩余 ${remTok.toLocaleString()}）</span></div>`;
                })()}
                <div class="ctx-track"><div class="ctx-fill" style="width:${Math.max(0, Math.min(100, p))}%;background:${fill};"></div><div class="ctx-mark70"></div></div>
              </div>
              <div class="flex flex-wrap gap-1.5">
                <button class="btn ${ui.drawerTab === "io" ? "btn-teal" : ""} py-1 px-2.5" data-drawer-tab="io">⚡ 正在干嘛 / I/O (${ios.length})</button>
                <button class="btn ${ui.drawerTab === "tools" ? "btn-teal" : ""} py-1 px-2.5" data-drawer-tab="tools">🔧 真实工具调用 (${tools.length})</button>
                <button class="btn ${ui.drawerTab === "life" ? "btn-teal" : ""} py-1 px-2.5" data-drawer-tab="life">📋 人生轨迹</button>
                <button class="btn btn-rose-soft py-1 px-2" data-copy-cmd="立即打断并终止子会话 ${esc(displayName(ag))} (${esc(ag.conversation_id || ag.agent_id)})">⛔ 复制打断指令</button>
              </div>
            </div>
            <div class="flex-1 overflow-y-auto p-3.5 space-y-3 text-xs">${tabBody}</div>
          </div>
        </div>`;
    }

    function renderModal() {
      if (ui.modal !== "timeline") return "";
      const cps = asArr(STATE.checkpoints).filter(c => c && typeof c === "object");
      return `
        <div class="modal-mask" data-close-modal="1">
          <div class="modal-card p-4 space-y-3 text-xs" onclick="event.stopPropagation()">
            <div class="flex justify-between items-center border-b border-teal-500/20 pb-2">
              <div><h3 class="text-sm font-semibold xq-teal">⏳ 真实磁盘时间节点快照（共 ${cps.length} 个）</h3><p class="xq-muted">点击任意节点复制回溯命令发往左侧主聊天框，即可还原磁盘状态并终止该节点之后派生的全部后台子会话。</p></div>
              <button class="btn py-1 px-2" data-close-modal="1">✕</button>
            </div>
            <div class="space-y-2">${[...cps].reverse().map(c => `<div class="xq-sub p-2.5 flex flex-wrap justify-between items-center gap-2"><div><span class="mono font-semibold xq-cyan">${esc(c.checkpoint_id)}</span> <span class="font-medium">${esc(c.label)}</span><div class="mono xq-muted">${esc(c.timestamp)} · ${c.summary_counts?.agents ?? 0}会话 · ${c.summary_counts?.papers ?? 0}论文 · ${c.summary_counts?.archived ?? 0}沉淀${c.summary_counts?.killed_ideas ? ` · ${c.summary_counts.killed_ideas}斩杀` : ""}</div></div><button class="btn btn-amber-soft py-1 px-2" data-copy-cmd="回溯到时间节点 ${esc(c.checkpoint_id)}">⏪ 复制回溯命令</button></div>`).join("") || `<div class="xq-muted text-center p-4">暂无快照。</div>`}</div>
          </div>
        </div>`;
    }

    function renderToast() {
      const el = document.getElementById("toast-slot");
      if (el) el.innerHTML = ui.toast ? `<div class="toast-bar px-3.5 py-2.5 text-xs font-medium">${esc(ui.toast)}</div>` : "";
    }

    function renderFull() {
      const tabs = [
        ["stage", "🕸 真实多会话生态", `${getActiveStageAgents().length}会话`],
        ["papers", "📚 论文实证库", `${asArr(STATE.papers).length}篇`],
        ["audits", "🛡 严审台账", asArr(STATE.external_consults).length ? `${asArr(STATE.audits).length}·外${asArr(STATE.external_consults).length}` : `${asArr(STATE.audits).length}`],
        ["handoffs", "🔄 70%交接监管", `${asArr(STATE.handoffs).length}`],
        ["vault", "🏛 沉淀库", asArr(STATE.killed_ideas).length ? `${asArr(STATE.archived_agents).length}位·${asArr(STATE.killed_ideas).length}斩` : `${asArr(STATE.archived_agents).length}`],
        ["logs", "📜 清晰日志", `${asArr(STATE.logs).length}`]
      ];
      const body = ui.tab === "stage" ? renderStageTab() : ui.tab === "papers" ? renderPapersTab() : ui.tab === "audits" ? renderAuditsTab() : ui.tab === "handoffs" ? renderHandoffsTab() : ui.tab === "vault" ? renderVaultTab() : renderLogsTab();
      document.getElementById("app").innerHTML = `
        <header class="sticky top-0 z-30 xq-header">
          <div class="px-3.5 py-2 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-bold" style="background:linear-gradient(90deg,#2dd4bf,#22d3ee);-webkit-background-clip:text;-webkit-text-fill-color:transparent;">心泉科研生态系统</span>
              <span class="pill pill-emerald">⚡ Antigravity 原生真会话</span>
              <span class="pill pill-cyan">🛡 守护壳↔${STATE.chief_generation ? `独立主管Gen-${STATE.chief_generation}（70%可换代）` : "主管待命（70%可换代）"}</span>
              <span class="pill pill-teal">${esc(STATE.project_name || "心泉科研空间")}</span>
              ${STATE.global_frozen ? `<span class="pill pill-rose font-semibold">⛔ 已急停冻结</span>` : ""}
            </div>
            <div class="flex flex-wrap items-center gap-1.5 text-xs">
              <span class="pill pill-xhigh mono">${esc(STATE.default_model || "Gemini 4 Neon")}</span>
              <span class="mono xq-muted">同步：${esc(STATE.updated_at || "")}</span>
              <button class="btn btn-rose-soft py-1 px-2" data-copy-cmd="全局急停：立即终止全部后台 Subagent 会话">⛔ 复制急停令</button>
            </div>
          </div>
          <nav class="px-3.5 flex items-center gap-1 overflow-x-auto border-t border-teal-500/15">
            ${tabs.map(([id, lbl, cnt]) => `<button class="nav-tab ${ui.tab === id ? "active" : ""}" data-switch-tab="${id}"><span>${lbl}</span><span class="pill ${id === "papers" && asArr(STATE.papers).length ? "pill-emerald" : "pill-slate"}">${esc(cnt)}</span></button>`).join("")}
          </nav>
        </header>
        <main class="flex-1 p-3 max-w-[1160px] w-full mx-auto">${body}</main>
        ${renderAgentDrawer()}
        ${renderModal()}
        <div id="toast-slot"></div>
      `;
      renderToast();
      bindEvents();
    }

    function bindEvents() {
      const root = document.getElementById("app");
      root.querySelectorAll("[data-switch-tab]").forEach(el => el.addEventListener("click", () => { ui.tab = el.dataset.switchTab; ui.selectedAgentId = null; renderFull(); }));
      root.querySelectorAll("[data-close-drawer]").forEach(el => el.addEventListener("click", () => { ui.selectedAgentId = null; renderFull(); }));
      root.querySelectorAll("[data-drawer-tab]").forEach(el => el.addEventListener("click", () => { ui.drawerTab = el.dataset.drawerTab; renderFull(); }));
      root.querySelectorAll("[data-close-modal]").forEach(el => el.addEventListener("click", () => { ui.modal = null; renderFull(); }));
      root.querySelectorAll("[data-copy-cmd]").forEach(el => el.addEventListener("click", () => copyText(el.dataset.copyCmd, `已复制指令，直接粘贴到左侧主聊天框即可：${el.dataset.copyCmd}`)));
      root.querySelectorAll("[data-act]").forEach(el => el.addEventListener("click", () => {
        const a = el.dataset.act;
        if (a === "open-timeline") { ui.modal = "timeline"; renderFull(); }
        else if (a === "toggle-killed-exps") { ui.showKilledExps = !ui.showKilledExps; renderFull(); }
        else if (a === "zoom-in") { ui.netZoom = Math.min(1.4, Number((ui.netZoom + 0.12).toFixed(2))); renderFull(); }
        else if (a === "zoom-out") { ui.netZoom = Math.max(0.55, Number((ui.netZoom - 0.12).toFixed(2))); renderFull(); }
        else if (a === "zoom-reset") { ui.netZoom = 0.94; ui.nodeOffsets = {}; renderFull(); }
      }));

      const svg = document.getElementById("ecosystem-svg");
      if (svg) {
        svg.querySelectorAll("[data-net-node]").forEach(nodeEl => {
          const nid = nodeEl.dataset.netNode, kind = nodeEl.dataset.nodeKind;
          nodeEl.addEventListener("mouseenter", () => {
            const rel = new Set([nid]);
            svg.querySelectorAll(".net-edge").forEach(ed => { const hit = ed.dataset.edgeFrom === nid || ed.dataset.edgeTo === nid; ed.classList.toggle("lit", hit); ed.classList.toggle("dimmed", !hit); if (hit) { rel.add(ed.dataset.edgeFrom); rel.add(ed.dataset.edgeTo); } });
            svg.querySelectorAll(".net-node").forEach(nd => nd.classList.toggle("dimmed", !rel.has(nd.dataset.netNode)));
          });
          nodeEl.addEventListener("mouseleave", () => {
            svg.querySelectorAll(".net-edge").forEach(ed => ed.classList.remove("lit", "dimmed"));
            svg.querySelectorAll(".net-node").forEach(nd => nd.classList.remove("dimmed"));
          });
          nodeEl.addEventListener("click", () => {
            if (kind === "agent" || kind === "external_expert") { ui.selectedAgentId = nid; ui.drawerTab = "io"; renderFull(); }
            else if (kind === "papers") { ui.tab = "papers"; renderFull(); }
            else if (kind === "vault") { ui.tab = "vault"; renderFull(); }
            else if (kind === "standby_gov") {
              if (nid === "NODE_HANDOFF_STANDBY") { ui.tab = "handoffs"; renderFull(); showToast("工作交接审核员当前待命：任意节点达 70% 换代或同岗开 Gen-2 时硬锁唤醒执行 10 闸 6 红线严审"); }
              else { ui.tab = "vault"; renderFull(); showToast("学术档案与沉淀编纂员当前待命：波次完工退役封存、换代归档或 Idea 斩杀尸检时实时唤醒编纂"); }
            }
            else if (kind === "killed_exp_group") { ui.showKilledExps = true; renderFull(); showToast("已展开灰阶历史探索分支，点击任意已斩杀分支可直达沉淀库尸检档案"); }
            else if (kind === "killed_exp") { ui.tab = "vault"; renderFull(); showToast("已跳转沉淀库查看该斩杀分支的完整《斩杀尸检报告》"); }
          });
        });
      }

      const lq = root.querySelector("#log-q-in");
      if (lq) {
        const applyLogSearch = (el) => { ui.logSearch = el.value; const pos = el.selectionStart; renderFull(); const re = document.getElementById("log-q-in"); if (re) { re.focus(); if (typeof re.setSelectionRange === "function" && pos != null) re.setSelectionRange(pos, pos); } };
        lq.addEventListener("input", (e) => { if (!e.isComposing) applyLogSearch(e.target); });
        lq.addEventListener("compositionend", (e) => applyLogSearch(e.target));
      }
      const lc = root.querySelector("#log-cat-sel");
      if (lc) lc.addEventListener("change", (e) => { ui.logCat = e.target.value; renderFull(); });
    }

    renderFull();
  })();
