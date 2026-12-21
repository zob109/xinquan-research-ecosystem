    function renderExternalExpertDrawer() {
      const allItems = asArr(STATE.external_consults).filter(x => x && typeof x === "object");
      const slotCounts = { 1: 0, 2: 0, 3: 0 };
      allItems.forEach((c) => { slotCounts[getExtSlot(c)] += 1; });
      const activeSlot = [1, 2, 3].includes(ui.selectedExternalSlot) ? ui.selectedExternalSlot : 0;
      const items = activeSlot ? allItems.filter((c) => getExtSlot(c) === activeSlot) : allItems;
      const slotArg = activeSlot ? `, expert_slot=${activeSlot}` : "";
      const extGate = getExternalGateMeta();
      const extCls = (v) => ["ADVISORY_PASS", "APPROVE", "ARBITRATION_APPROVED"].includes(v) ? "pill-emerald" : ["ADVISORY_CONCERNS", "REVISE", "STALE"].includes(v) ? "pill-amber" : ["ADVISORY_BLOCKER", "REJECT_FATAL", "ARBITRATION_NEEDED", "ERROR"].includes(v) ? "pill-rose" : v === "DISCUSSION_NOTE" ? "pill-cyan" : "pill-blue";
      const STAGE_GATE_KINDS = {
        SURVEY: [["SURVEY_REVIEW", "正式审综述与基线"]],
        IDEA_DESIGN: [["IDEA_REVIEW", "正式审Idea与防撞车"]],
        EXP_PLAN: [["PLAN_REVIEW", "正式审实验方案"], ["CONFIG_REVIEW", "正式审配置"]],
        CODE_IMPL: [["CODE_REVIEW", "正式审参考代码"]],
        PERF_OPT: [["PERF_OPT_REVIEW", "正式审极致提速/算子"]],
        EXP_EXECUTION: [["RUN_AUDIT_REVIEW", "正式审运行监控"], ["CONFIG_REVIEW", "复核锁定配置"]],
        VERIFY_CONCLUDE: [["FINAL_REVIEW", "正式审终稿与数据"]],
      };
      const STAGE_CHAT_KINDS = {
        SURVEY: [["SURVEY_SEARCH_PLAN", "联网扩检索词/论文"]],
        IDEA_DESIGN: [["IDEA_DISCUSSION", "自由讨论Idea"]],
        PERF_OPT: [["PERF_STRATEGY", "联网会诊融合算子方案"]],
      };
      const gateKinds = hasOwn(STAGE_GATE_KINDS, extGate.stage) ? STAGE_GATE_KINDS[extGate.stage] : [
        ["SURVEY_REVIEW", "审综述"],
        ["IDEA_REVIEW", "审Idea"],
        ["PLAN_REVIEW", "审方案"],
        ["CODE_REVIEW", "审代码"],
        ["PERF_OPT_REVIEW", "审提速"],
        ["CONFIG_REVIEW", "审配置"],
      ];
      const stageChat = hasOwn(STAGE_CHAT_KINDS, extGate.stage) ? STAGE_CHAT_KINDS[extGate.stage] : [];
      const chatKinds = [
        ...stageChat,
        ...(stageChat.some(([k]) => k === "IDEA_DISCUSSION") ? [] : [["IDEA_DISCUSSION", "自由讨论 Idea"]]),
        ["CUSTOM", "自定义问答"],
      ];
      const perExpKeys = Object.keys(extGate.perExperiment || {}).filter(k => extGate.perExperiment[k] && typeof extGate.perExperiment[k] === "object");
      const statusTextMap = {
        APPROVED: "3/3 必审槽位全部认可（APPROVE，且指纹均未变动），可与内部审查官一同放行",
        OPTIONAL: "阶段 0（IDLE）为按需讨论阶段，不阻塞立项",
        RUNNING: "正在执行并行分片正式审稿（GATE_REVIEW），完成后自动更新全票进度",
        STALE: `指纹已过期！过审后检测到 ${extGate.staleFiles.length} 份文件被修改/删除，须重审受影响槽位`,
        CONFLICT: "外援结论与内部审查官存在分歧，须人工核验争议证据后方可放行！",
        ARBITRATION: "已触发致命冲突或连续 ≥10 轮返修打回熔断，等待最高权限用户拍板仲裁！",
        BLOCKED: "致命打回（REJECT_FATAL），建议整改重构或触发 kill_experiment / rewind_stage",
        NEEDS_REVISION: `存在 ${extGate.openBlockerCount || "若干"} 项必改阻塞项（REVISE），修复后按槽续聊重审`,
        ERROR: "最近一次审核工具异常（ERROR），请重新发起对应槽位的正式送审",
        PENDING: "本阶段必过 3/3 全票外援关口（请按模块分片并发派发 slot 1/2/3 并全部获 APPROVE）",
      };
      const slotDetail = activeSlot && extGate.perSlot ? (extGate.perSlot[String(activeSlot)] || null) : null;
      const slotVis = activeSlot && slotDetail ? mapExtSlotVisual(slotDetail, activeSlot) : null;
      const arbSlotArg = activeSlot ? `, expert_slot=${activeSlot}` : "";
      const safeArbExpId = asStr(extGate.arbExpId).replace(/[\\'"]/g, "");
      const arbExpArg = safeArbExpId ? `, experiment_id='${esc(safeArbExpId)}'` : "";
      const drawerBadgeCls = slotVis ? slotVis.pillCls : extGate.pillCls;
      const drawerBadgeTxt = slotVis ? slotVis.badgeText : extGate.badgeText;
      const drawerNeedArb = slotDetail ? Boolean(slotDetail.arbitration_needed) : Boolean(extGate.arbitrationNeeded);
      const slotBoundFiles = slotDetail ? asArr(slotDetail.bound_files).filter(Boolean) : [];
      const slotOpenBlockers = slotDetail ? asArr(slotDetail.open_blockers).filter(b => b && typeof b === "object") : [];
      return `
        <div class="drawer-mask" data-close-drawer="1">
          <div class="drawer-sheet" onclick="event.stopPropagation()">
            <div class="p-3.5 border-b border-blue-500/30 space-y-2.5 text-xs">
              <div class="flex items-start justify-between gap-2">
                <div class="flex items-center gap-3 min-w-0">
                  ${renderRoleSVG("external_expert", 46, "blue")}
                  <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-1.5">
                      <span class="text-sm font-semibold xq-blue">外援专家 · Codex${activeSlot ? ` #${activeSlot}` : "（3 槽位并发池）"}</span>
                      <span class="pill pill-blue mono">max</span>
                      <span class="pill pill-blue mono">gpt-6.3-astra</span>
                      <span class="pill pill-slate">只读·联网检索</span>
                      <span class="pill ${drawerBadgeCls} mono">${esc(drawerBadgeTxt)}</span>
                    </div>
                    <div class="xq-muted">v13.1 蓝色常驻联网审稿池（3 槽分片并行 + 3/3 全票硬锁）：免 70% 换代 · PERF_OPT 算子锁 · SHA-256 防偷改 · 10 轮仲裁熔断（当前显示 ${items.length}/${allItems.length} 次）</div>
                    <div class="flex flex-wrap gap-1 pt-1">
                      <button class="btn py-0 px-2 ${activeSlot === 0 ? "btn-blue-soft" : ""}" data-ext-slot="0">全部槽位 (${allItems.length})</button>
                      ${[1, 2, 3].map(s => {
                        const so = extGate.perSlot ? extGate.perSlot[String(s)] : null;
                        const sv = mapExtSlotVisual(so, s);
                        return `<button class="btn py-0 px-2 ${activeSlot === s ? "btn-blue-soft" : ""}" data-ext-slot="${s}">#${s} ${esc(sv.compactMark)} (${slotCounts[s]})</button>`;
                      }).join("")}
                    </div>
                  </div>
                </div>
                <button class="btn py-1 px-2.5" data-close-drawer="1">✕</button>
              </div>
              <div class="xq-sub p-2.5 space-y-1.5 border ${drawerNeedArb ? "border-rose-500/50" : "border-blue-500/25"}">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <span><strong class="xq-blue">外援全票门控：</strong><span class="font-semibold">${esc(extGate.unanimousText)}</span></span>
                  <span class="pill pill-blue mono">免换代·常驻</span>
                </div>
                <div class="xq-muted"><strong>${esc(extGate.stage)}/#${extGate.iteration}${extGate.reviewRound ? `·R${extGate.reviewRound}` : ""}：</strong>${esc(statusTextMap[extGate.status] || statusTextMap.PENDING)}</div>
                ${slotDetail ? `<div class="p-2 rounded bg-[#050c14] border border-blue-500/25 space-y-1">
                  <div class="flex flex-wrap items-center gap-1.5"><span class="font-semibold xq-blue">槽 #${activeSlot} 独立分片状态</span><span class="pill ${slotVis.pillCls} mono">${esc(slotVis.badgeText)}</span>${slotDetail.review_round ? `<span class="pill pill-slate mono">R${safeNum(slotDetail.review_round, 1)}</span>` : ""}${slotDetail.shard_scope ? `<span class="pill pill-cyan">范围：${esc(slotDetail.shard_scope)}</span>` : `<span class="xq-muted">分片范围未标注</span>`}</div>
                  <div class="xq-muted mono">阻塞项 ${slotOpenBlockers.length} 项 · 绑定指纹 ${slotBoundFiles.length} 文件${slotDetail.stale_files?.length ? ` · 过期 ${slotDetail.stale_files.length} 文件` : ""}</div>
                  ${slotBoundFiles.length ? `<div class="mono xq-muted break-all">哈希文件：${esc(slotBoundFiles.slice(0, 8).join("、"))}${slotBoundFiles.length > 8 ? ` …等 ${slotBoundFiles.length} 份` : ""}</div>` : ""}
                  ${slotOpenBlockers.length ? `<div class="xq-rose">待闭环阻塞：${slotOpenBlockers.map(b => `[${esc(b.id)}] ${esc(clipVisual(b.description || "", 48))}`).join("；")}</div>` : ""}
                  ${slotDetail.live_log_path ? `<div class="mono xq-muted break-all">流式日志：${esc(slotDetail.live_log_path)}</div>` : ""}
                  ${slotDetail.report_md_path ? `<div class="mono xq-muted break-all">落盘报告：${esc(slotDetail.report_md_path)}</div>` : ""}
                </div>` : ""}
                ${extGate.staleFiles.length ? `<div class="xq-amber mono">变动文件：${extGate.staleFiles.map(f => `${f.experiment_id ? `[${esc(f.experiment_id)}]` : ""}${f.expert_slot ? `[#${f.expert_slot}]` : ""}${esc(f.path)}(${esc(f.reason)})`).join("、")}</div>` : ""}
                ${perExpKeys.length ? `<div class="flex flex-wrap gap-1">${perExpKeys.map(k => { const ev = extGate.perExperiment[k]; const pss = ev.per_slot_status || {}; const vTxt = pss.required_count ? ` ${safeNum(pss.approved_count, 0)}/${safeNum(pss.required_count, 3)}` : ""; return `<span class="pill ${ev.status === "APPROVED" ? "pill-emerald" : ev.status === "RUNNING" ? "pill-cyan" : ["NEEDS_REVISION", "STALE"].includes(ev.status) ? "pill-amber" : ["BLOCKED", "ARBITRATION", "CONFLICT", "ERROR"].includes(ev.status) ? "pill-rose" : "pill-blue"} mono">${esc(k)}:${esc(ev.status)}${esc(vTxt)}</span>`; }).join("")}</div>` : ""}
                ${extGate.conflictDetected && !extGate.arbitrationNeeded ? `<div class="xq-amber">⚠ 提示：当前外援结论与内部审查官存在分歧（内部=${esc(extGate.internalAuditStatus || "冲突")}），请重点核验争议证据。</div>` : ""}
                ${drawerNeedArb ? `<div class="flex flex-wrap gap-1.5 pt-1"><span class="xq-rose font-semibold">⚖ 仲裁拍板：</span><button class="btn btn-emerald-soft py-0.5 px-2" data-copy-cmd="执行外援仲裁 resolve_external_arbitration(decision='ACCEPT_APPROVE'${arbExpArg}${arbSlotArg}, reason='用户复核证据后拍板放行')">✓ 仲裁放行</button><button class="btn btn-amber-soft py-0.5 px-2" data-copy-cmd="执行外援仲裁 resolve_external_arbitration(decision='FORCE_REVISE'${arbExpArg}${arbSlotArg}, reason='按指定要求继续整改重审')">↻ 继续整改</button><button class="btn btn-rose-soft py-0.5 px-2" data-copy-cmd="执行外援仲裁 resolve_external_arbitration(decision='RECOMMEND_REWIND'${arbExpArg}${arbSlotArg}, reason='方向存致命缺陷，触发回退/斩杀')">↩ 建议回退/斩杀</button></div>` : ""}
              </div>
              <div class="space-y-1.5">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="xq-blue font-semibold">🛡 正式送审（挂闸门·绑指纹）：</span>
                  ${gateKinds.map(([k, lbl]) => `<button class="btn btn-blue-soft py-0.5 px-2" data-copy-cmd="${activeSlot ? `请调用外援专家 Codex (${esc(asStr(STATE.external_expert_model) || "gpt-6.3-astra")} / ${esc(asStr(STATE.external_expert_effort) || "high")}, enable_web_search=True, mode=GATE_REVIEW, kind=${k}${slotArg}) 自动打包证据并绑定 SHA-256 指纹正式审核，返回结构化 JSON 裁定并刷新大屏` : `请调用 consult_external_expert_parallel() 将本阶段 ${k} 按模块/维度拆分为 3 个分片并发绑定 expert_slot=1/2/3 送审（${esc(asStr(STATE.external_expert_model) || "gpt-6.3-astra")} / ${esc(asStr(STATE.external_expert_effort) || "high")}, enable_web_search=True, mode=GATE_REVIEW），须 3/3 全票 APPROVE 并刷新大屏`}">📋 ${lbl}</button>`).join("")}
                </div>
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="xq-cyan font-semibold">💬 自由讨论（永不碰闸门）：</span>
                  ${chatKinds.map(([k, lbl]) => `<button class="btn py-0.5 px-2" data-copy-cmd="请调用外援专家 Codex (${esc(asStr(STATE.external_expert_model) || "gpt-6.3-astra")} / ${esc(asStr(STATE.external_expert_effort) || "high")}, enable_web_search=True, mode=DISCUSSION, kind=${k}${slotArg}) 进行实时联网协作讨论（不触碰阶段闸门）">💬 ${lbl}</button>`).join("")}
                </div>
              </div>
            </div>
            <div class="flex-1 overflow-y-auto p-3.5 space-y-3 text-xs">
              ${items.length ? items.map((c, idx) => {
                const bis = asArr(c.blocking_issues).filter(b => b && typeof b === "object");
                const mns = asArr(c.minor_notes).filter(m => m && typeof m === "object");
                const fcnt = (c.file_hashes && typeof c.file_hashes === "object") ? Object.keys(c.file_hashes).length : 0;
      return `
                <div class="io-card p-3 space-y-2 border border-blue-500/25">
                  <div class="flex flex-wrap justify-between gap-2 border-b border-blue-500/20 pb-1.5">
                    <div class="flex flex-wrap items-center gap-1.5"><span class="mono font-bold xq-blue">#${items.length - idx}</span><span class="pill ${extCls(c.verdict)} mono">${esc(c.verdict)}</span><span class="pill ${c.mode === "DISCUSSION" ? "pill-cyan" : "pill-blue"} mono">${esc(c.mode || "GATE_REVIEW")}</span><span class="pill pill-slate mono">槽#${getExtSlot(c)}</span>${c.shard_scope ? `<span class="pill pill-cyan">${esc(clipVisual(c.shard_scope, 20))}</span>` : ""}<span class="pill pill-slate mono">${esc(c.kind)}${c.review_round ? `·R${safeNum(c.review_round, 1)}` : ""}</span>${c.experiment_id ? `<span class="pill pill-teal mono">${esc(c.experiment_id)}</span>` : ""}${c.stage ? `<span class="pill pill-slate mono">${esc(c.stage)}/#${safeNum(c.iteration, 1)}</span>` : ""}<span class="font-semibold">${esc(c.title)}</span></div>
                    <span class="mono xq-muted">${esc(c.created_at || "")} · ${safeNum(c.duration_sec, 0)}s</span>
                  </div>
                  ${c.downgraded_reason ? `<div class="p-2 rounded bg-amber-950/40 border border-amber-500/35 xq-amber">⚠ 安全降级：${esc(c.downgraded_reason)}</div>` : ""}
                  ${asArr(c.dropped_files).filter(Boolean).length ? `<div class="p-2 rounded bg-amber-950/40 border border-amber-500/35 xq-amber mono">⚠ 较上轮移除文件：${esc(asArr(c.dropped_files).filter(Boolean).join("、"))}</div>` : ""}
                  ${bis.length ? `<div class="space-y-1"><div class="font-semibold xq-rose">⛔ 阻塞项追踪（${bis.length} 项）</div>${bis.map(b => { const isFix = asStr(b.status).toUpperCase() === "FIXED"; return `<div class="p-2 rounded ${isFix ? "bg-[#062019] border border-emerald-500/35" : "bg-[#1a0910] border border-rose-500/35"}"><div class="flex flex-wrap gap-1.5 items-center"><span class="pill ${isFix ? "pill-emerald" : "pill-rose"} mono">${esc(b.id)} · ${esc(b.status || "OPEN")}</span>${b.location ? `<span class="mono xq-muted">${esc(b.location)}</span>` : ""}</div><div class="mt-0.5">${esc(b.description || "")}</div>${b.fix_criteria ? `<div class="xq-muted mt-0.5">验收：${esc(b.fix_criteria)}</div>` : ""}</div>`; }).join("")}</div>` : ""}
                  ${mns.length ? `<div class="xq-sub p-2 space-y-0.5"><div class="font-semibold xq-blue">💡 非阻塞建议（${mns.length} 条，不影响放行）</div>${mns.map(m => `<div><span class="mono xq-cyan">[${esc(m.id)}]</span> ${m.location ? `<span class="mono xq-muted">${esc(m.location)}</span> ` : ""}${esc(m.note || "")}</div>`).join("")}</div>` : ""}
                  <div class="io-in-box p-2.5 space-y-1">
                    <div class="font-semibold xq-cyan">📥 提问（发起方：${esc(c.requested_by || "唯一科研主管")}${fcnt ? ` · 指纹绑定 ${fcnt} 文件` : ""}）</div>
                    <pre class="io-pre">${esc(c.prompt || "")}</pre>
                  </div>
                  <div class="${["ADVISORY_BLOCKER", "REJECT_FATAL", "ERROR"].includes(c.verdict) ? "io-out-box-rose" : "io-out-box-blue"} p-2.5 space-y-1">
                    <div class="font-semibold xq-blue">📤 Codex (${esc(c.model || "gpt-6.3-astra")} / ${esc(c.effort || "max")}) 只读裁定与回复</div>
                    <pre class="io-pre">${esc(c.response_body || c.error || c.summary || "")}</pre>
                    <div class="flex flex-wrap gap-1 pt-1">
                      ${c.session_id ? `<button class="btn btn-blue-soft py-0 px-1.5" data-copy-cmd="继续追问外援专家 Codex #${getExtSlot(c)} (resume=${esc(c.session_id)}): ">🔄 复制续聊指令</button>` : ""}
                      ${c.report_md_path ? `<span class="pill pill-blue mono">${esc(c.report_md_path)}</span>` : ""}
                      ${c.live_log_path ? `<span class="pill pill-slate mono">日志:${esc(c.live_log_path)}</span>` : ""}
                    </div>
                  </div>
                </div>`;
              }).join("") : `<div class="xq-sub p-4 xq-muted text-center">暂无审核记录。上方已将「🛡 正式送审（挂闸门·绑指纹）」与「💬 自由讨论（永不碰闸门）」彻底解耦，点击即可复制指令。</div>`}
            </div>
          </div>
        </div>`;
    }

    function renderAgentDrawer() {
      if (!ui.selectedAgentId) return "";
      if (ui.selectedAgentId === "NODE_EXTERNAL_CODEX" || /^NODE_EXTERNAL_CODEX_[1-3]$/.test(ui.selectedAgentId)) return renderExternalExpertDrawer();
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
                  const rawLim = safeNum(ag.context_limit_tokens, 512000);
                  const limTok = rawLim > 0 ? rawLim : 512000;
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
      if (!el) return;
      if (!ui.toast) { el.innerHTML = ""; return; }
      const box = ui.copyFallback != null
        ? `<div class="mt-2 space-y-1.5"><textarea id="toast-copy-box" readonly rows="3" class="xq-input mono">${esc(ui.copyFallback)}</textarea><div class="flex justify-end"><button class="btn py-0.5 px-2" data-close-toast="1">关闭</button></div></div>`
        : "";
      el.innerHTML = `<div class="toast-bar px-3.5 py-2.5 text-xs font-medium">${esc(ui.toast)}${box}</div>`;
      const closeBtn = el.querySelector("[data-close-toast]");
      if (closeBtn) closeBtn.addEventListener("click", () => { ui.toast = null; ui.copyFallback = null; renderToast(); });
      const ta = el.querySelector("#toast-copy-box");
      if (ta) {
        ta.addEventListener("click", () => { ta.focus(); ta.select(); });
        try { ta.focus(); ta.select(); } catch (_) {}
      }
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
      root.querySelectorAll("[data-ext-slot]").forEach(el => el.addEventListener("click", () => { ui.selectedExternalSlot = Number(el.dataset.extSlot) || 0; renderFull(); }));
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
        else if (a === "paper-toggle-all-groups") {
          const gbtns = [...root.querySelectorAll("[data-toggle-paper-group]")];
          const allFolded = gbtns.length > 0 && gbtns.every(b => Boolean(ui.collapsedPaperGroups[b.dataset.togglePaperGroup]));
          gbtns.forEach(b => { if (allFolded) delete ui.collapsedPaperGroups[b.dataset.togglePaperGroup]; else ui.collapsedPaperGroups[b.dataset.togglePaperGroup] = true; });
          renderFull();
        }
        else if (a === "paper-toggle-all-cards") {
          const pbtns = [...root.querySelectorAll("[data-toggle-paper]")];
          const allOpen = pbtns.length > 0 && pbtns.every(b => Boolean(ui.expandedPaperIds[b.dataset.togglePaper]));
          pbtns.forEach(b => { if (allOpen) delete ui.expandedPaperIds[b.dataset.togglePaper]; else ui.expandedPaperIds[b.dataset.togglePaper] = true; });
          renderFull();
        }
        else if (a === "paper-reset-filters") {
          ui.paperSearch = "";
          ui.paperStatusFilter = "ALL";
          ui.paperRoleFilter = "ALL";
          ui.paperYearFilter = "ALL";
          renderFull();
        }
      }));
      root.querySelectorAll("[data-toggle-paper-group]").forEach(el => el.addEventListener("click", () => {
        const k = el.dataset.togglePaperGroup;
        if (ui.collapsedPaperGroups[k]) delete ui.collapsedPaperGroups[k]; else ui.collapsedPaperGroups[k] = true;
        renderFull();
      }));
      root.querySelectorAll("[data-toggle-paper]").forEach(el => el.addEventListener("click", () => {
        const k = el.dataset.togglePaper;
        if (ui.expandedPaperIds[k]) delete ui.expandedPaperIds[k]; else ui.expandedPaperIds[k] = true;
        renderFull();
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
            if (kind === "external_expert") {
              const m = String(nid).match(/^NODE_EXTERNAL_CODEX_([1-3])$/);
              ui.selectedExternalSlot = m ? Number(m[1]) : 0;
              ui.selectedAgentId = nid;
              ui.drawerTab = "io";
              renderFull();
            }
            else if (kind === "agent") { ui.selectedAgentId = nid; ui.drawerTab = "io"; renderFull(); }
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

      const pq = root.querySelector("#paper-q-in");
      if (pq) {
        const applyPaperSearch = (el) => { ui.paperSearch = el.value; const pos = el.selectionStart; renderFull(); const re = document.getElementById("paper-q-in"); if (re) { re.focus(); if (typeof re.setSelectionRange === "function" && pos != null) re.setSelectionRange(pos, pos); } };
        pq.addEventListener("input", (e) => { if (!e.isComposing) applyPaperSearch(e.target); });
        pq.addEventListener("compositionend", (e) => applyPaperSearch(e.target));
      }
      const pBindSel = (sel, key) => { const el = root.querySelector(sel); if (el) el.addEventListener("change", (e) => { ui[key] = e.target.value; renderFull(); }); };
      pBindSel("#paper-group-sel", "paperGroupBy");
      pBindSel("#paper-status-sel", "paperStatusFilter");
      pBindSel("#paper-role-sel", "paperRoleFilter");
      pBindSel("#paper-year-sel", "paperYearFilter");
      pBindSel("#paper-sort-sel", "paperSort");
    }

    renderFull();

    // 零闪烁原位实时上下文热更新（仅修改进度环/百分比/Token文本节点，绝不重载整页）
    (function startLiveContextPoller() {
      const url = (STATE && STATE.live_ctx_endpoint) ? String(STATE.live_ctx_endpoint) : "http://127.0.0.1:18765/live_ctx.json";
      let busy = false;
      async function tick() {
        if (busy || document.hidden) return;
        busy = true;
        try {
          const resp = await fetch(url, { cache: "no-store" });
          if (!resp.ok) return;
          const data = await resp.json();
          const map = data && typeof data.agents === "object" ? data.agents : null;
          if (!map) return;
          const svg = document.getElementById("ecosystem-svg");
          asArr(STATE.agents).forEach(ag => {
            if (!ag || typeof ag !== "object") return;
            const aid = asStr(ag.agent_id);
            const live = map[aid];
            if (!live) return;
            const pct = Math.max(0, Math.min(100, safeNum(live.context_pct, ag.context_pct)));
            const used = safeNum(live.context_used_tokens, ag.context_used_tokens);
            const lim = safeLim(live.context_limit_tokens || ag.context_limit_tokens);
            const prevStatus = asStr(ag.status);
            const isStalled = Boolean(live.stalled);
            const idleSec = live.idle_sec == null ? null : Math.max(0, Math.floor(safeNum(live.idle_sec, 0)));
            const idleMins = idleSec == null ? 0 : Math.max(1, Math.floor(idleSec / 60));
            const prevStalled = Boolean(ag._live_stalled);
            const prevIdleMin = safeNum(ag._live_idle_min, -1);
            const stallChanged = (isStalled !== prevStalled) || (isStalled && idleMins !== prevIdleMin);
            const ctxChanged = (used !== safeNum(ag.context_used_tokens, 0)) || (Math.abs(pct - safeNum(ag.context_pct, 0)) >= 0.05) || (Boolean(live.status) && asStr(live.status) !== prevStatus);
            ag.context_pct = pct;
            ag.context_used_tokens = used;
            ag.context_limit_tokens = lim;
            ag.idle_sec = idleSec;
            ag._live_stalled = isStalled;
            ag._live_idle_min = isStalled ? idleMins : -1;
            if (live.status) ag.status = live.status;
            if ((!ctxChanged && !stallChanged) || !svg) return;
            const escId = (typeof CSS !== "undefined" && CSS.escape) ? CSS.escape(aid) : aid.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
            if (stallChanged) {
              const subEl = svg.querySelector(`[data-ctx-sub="${escId}"]`);
              if (subEl) {
                if (isStalled) {
                  subEl.textContent = `⚠ 停滞 ${idleMins}m`;
                  subEl.setAttribute("fill", "#fbbf24");
                } else {
                  subEl.textContent = subEl.getAttribute("data-ctx-sub-default") || "";
                  subEl.setAttribute("fill", subEl.getAttribute("data-ctx-sub-color") || "#67e8f9");
                }
              }
            }
            if (!ctxChanged) return;
            const isDanger = pct >= 70 || ["HANDOFF_REQUIRED", "HANDOFF_PREPARING", "HANDOFF_AUDITING", "HANDOFF_REVISION"].includes(asStr(ag.status));
            const isWarn = !isDanger && pct >= 60;
            const isChief = ag.role_id === "chief_director";
            const isRun = asStr(ag.live_state) === "running";
            const col = isDanger ? "#fb7185" : isWarn ? "#fbbf24" : (isChief || isRun) ? "#22d3ee" : "#2dd4bf";
            const ring = svg.querySelector(`[data-ctx-ring="${escId}"]`);
            if (ring) {
              const circ = parseFloat(ring.getAttribute("data-ctx-circ") || "0");
              if (circ > 0) ring.setAttribute("stroke-dashoffset", (circ * (1 - pct / 100)).toFixed(1));
              ring.setAttribute("stroke", col);
            }
            const badge = svg.querySelector(`[data-ctx-badge="${escId}"]`);
            if (badge) badge.setAttribute("stroke", col);
            const pctEl = svg.querySelector(`[data-ctx-pct="${escId}"]`);
            if (pctEl) { pctEl.textContent = `${Math.round(pct)}%`; pctEl.setAttribute("fill", col); }
            const tokEl = svg.querySelector(`[data-ctx-tok="${escId}"]`);
            if (tokEl) { tokEl.textContent = `${fmtTok(used)} / ${fmtTok(lim)} tok`; tokEl.setAttribute("fill", col); }
          });
        } catch (_) {
          // 监听服务未启动或预览窗禁用回环 fetch 时静默退化，绝不报错
        } finally {
          busy = false;
        }
      }
      setTimeout(tick, 600);
      setInterval(tick, 2500);
    })();
  })();
