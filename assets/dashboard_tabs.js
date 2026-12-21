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
              <span class="pill ${extGate.pillCls} font-semibold">外援全票门控：${esc(extGate.unanimousText)}</span>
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

    const PAPER_ROLE_META = {
      CORE_BASELINE: { label: "核心基线", cls: "pill-cyan", order: 1 },
      METHOD_PILLAR: { label: "方法支柱", cls: "pill-teal", order: 2 },
      COMPETITOR_COLLISION: { label: "撞车/反例", cls: "pill-amber", order: 3 },
      REFERENCE_ONLY: { label: "背景参考", cls: "pill-slate", order: 4 },
      EXCLUDED_REJECTED: { label: "已拒稿/排除", cls: "pill-rose", order: 5 },
      UNASSIGNED: { label: "未标注", cls: "pill-slate", order: 6 }
    };

    function isRejectedPaper(p) {
      if (asStr(p.paper_role).trim().toUpperCase() === "EXCLUDED_REJECTED") return true;
      if (asStr(p.acceptance_status) === "ACCEPTED") return false;
      const blob = `${asStr(p.accepted_venue)} ${asStr(p.arxiv_comment)} ${asStr(p.acceptance_evidence)}`;
      return /(?:已拒稿|拒稿|desk[- ]?rejected|\brejected\b|\bwithdrawn\b|\bretracted\b)/i.test(blob);
    }

    function extractPaperYear(p) {
      for (const field of [p.accepted_venue, p.journal_ref, p.venue_year, p.submitted_date]) {
        const m = asStr(field).match(/\b((?:19|20)\d{2})\b/);
        if (m) return m[1];
      }
      const am = asStr(p.arxiv_id).match(/^(\d{2})(?:0[1-9]|1[0-2])\.\d{4,5}/);
      if (am) return Number(am[1]) >= 90 ? `19${am[1]}` : `20${am[1]}`;
      return "未知年份";
    }

    function extractPaperVenue(p) {
      if (asStr(p.acceptance_status) === "ACCEPTED") {
        const raw = asStr(p.accepted_venue || p.journal_ref || p.venue_year).trim();
        const vm = raw.match(/\b([A-Za-z][A-Za-z0-9&/+-]{1,18}(?:\s+(?:Findings|Workshop|Oral|Spotlight|Poster))?)\s*(?:['’]?(?:20\d{2}|\d{2}))?/);
        return vm ? vm[1].trim() : (raw.slice(0, 20) || "已同行评审");
      }
      if (isRejectedPaper(p)) return "已拒稿/撤稿";
      if (asStr(p.acceptance_status) === "UNDER_REVIEW") return "投稿在审";
      if (asStr(p.acceptance_status) === "PREPRINT_UNREVIEWED") return "arXiv 预印本";
      return "未核实";
    }

    function renderAcceptanceBadge(p) {
      const st = String(p.acceptance_status || "STATUS_UNVERIFIED");
      if (st === "ACCEPTED") {
        return `<span class="pill pill-emerald font-semibold">✓ 已接收 · ${esc(p.accepted_venue || "已同行评审")}</span>`;
      }
      if (isRejectedPaper(p)) {
        return `<span class="pill pill-rose font-semibold">⛔ 已拒稿/排除</span>`;
      }
      if (st === "UNDER_REVIEW") {
        return `<span class="pill pill-amber font-semibold">⏳ 投稿在审</span>`;
      }
      if (st === "PREPRINT_UNREVIEWED") {
        return `<span class="pill pill-amber font-semibold">⚠️ 仅预印本</span>`;
      }
      return `<span class="pill pill-rose font-semibold">❓ 未核实</span>`;
    }

    function renderPapersTab() {
      const papers = asArr(STATE.papers).filter(p => p && typeof p === "object");
      const taxList = asArr(STATE.paper_taxonomy).filter(t => t && typeof t === "object" && asStr(t.id).trim());
      const taxMap = {};
      const taxOrder = {};
      taxList.forEach((t, i) => {
        const tid = asStr(t.id).trim();
        taxMap[tid] = { label: asStr(t.label || tid).trim(), desc: asStr(t.desc || "").trim() };
        taxOrder[tid] = i;
      });
      const agentScopeMap = {};
      [...asArr(STATE.agents), ...asArr(STATE.archived_agents)].forEach(a => {
        if (!a || typeof a !== "object") return;
        const sc = asStr(a.scope_tag).trim();
        if (sc) {
          if (asStr(a.agent_id).trim()) agentScopeMap[asStr(a.agent_id).trim()] = sc;
          if (asStr(a.role_id).trim()) agentScopeMap[asStr(a.role_id).trim()] = agentScopeMap[asStr(a.role_id).trim()] || sc;
        }
      });

      const enrich = (p, idx) => {
        const paperKey = asStr(p.paper_id || p.arxiv_id || `idx_${idx}`).trim();
        const st = asStr(p.acceptance_status || "STATUS_UNVERIFIED");
        const rejected = isRejectedPaper(p);
        const effStatus = (st === "ACCEPTED") ? "ACCEPTED" : (rejected ? "REJECTED" : (st === "UNDER_REVIEW" ? "UNDER_REVIEW" : (st === "PREPRINT_UNREVIEWED" ? "PREPRINT_UNREVIEWED" : "STATUS_UNVERIFIED")));
        const explicitTopic = asStr(p.topic).trim();
        const fetchedBy = asStr(p.fetched_by).trim();
        const topicId = explicitTopic || fetchedBy || "__UNCLASSIFIED__";
        const topicLabel = explicitTopic
          ? (hasOwn(taxMap, explicitTopic) ? taxMap[explicitTopic].label : explicitTopic)
          : (fetchedBy ? (hasOwn(agentScopeMap, fetchedBy) ? agentScopeMap[fetchedBy] : fetchedBy) : "未分类");
        const topicDesc = explicitTopic && hasOwn(taxMap, explicitTopic) ? taxMap[explicitTopic].desc : "";
        const topicAuto = !explicitTopic;
        const rawRole = asStr(p.paper_role).trim().toUpperCase();
        const roleKey = hasOwn(PAPER_ROLE_META, rawRole) ? rawRole : (rejected ? "EXCLUDED_REJECTED" : "UNASSIGNED");
        const roleAuto = !hasOwn(PAPER_ROLE_META, rawRole) && rejected;
        const year = extractPaperYear(p);
        const venue = extractPaperVenue(p);
        const sourceKey = asStr(p.origin_stage).trim() || fetchedBy || "未知来源";
        const tags = asArr(p.tags).map(x => asStr(x).trim()).filter(Boolean);
        return { p, paperKey, effStatus, rejected, topicId, topicLabel, topicDesc, topicAuto, roleKey, roleAuto, year, venue, sourceKey, fetchedBy, tags };
      };

      const enriched = papers.map(enrich);
      const accCnt = enriched.filter(x => x.effStatus === "ACCEPTED").length;
      const revCnt = enriched.filter(x => x.effStatus === "UNDER_REVIEW").length;
      const rejCnt = enriched.filter(x => x.effStatus === "REJECTED").length;
      const preCnt = enriched.length - accCnt - revCnt - rejCnt;

      const statusOptions = [
        ["ALL", `状态：全部 (${enriched.length})`],
        ...(accCnt ? [["ACCEPTED", `✓ 已接收 (${accCnt})`]] : []),
        ...(revCnt ? [["UNDER_REVIEW", `⏳ 在审 (${revCnt})`]] : []),
        ...(preCnt ? [["PREPRINT_UNREVIEWED", `⚠️ 仅预印本 (${preCnt})`]] : []),
        ...(rejCnt ? [["REJECTED", `⛔ 已拒稿/排除 (${rejCnt})`]] : []),
      ];
      const roleCounts = {};
      enriched.forEach(x => { roleCounts[x.roleKey] = (roleCounts[x.roleKey] || 0) + 1; });
      const roleOptions = [
        ["ALL", "用途：全部"],
        ...Object.keys(roleCounts).sort((a, b) => PAPER_ROLE_META[a].order - PAPER_ROLE_META[b].order).map(rk => [rk, `${PAPER_ROLE_META[rk].label} (${roleCounts[rk]})`]),
      ];
      const yearCounts = {};
      enriched.forEach(x => { yearCounts[x.year] = (yearCounts[x.year] || 0) + 1; });
      const yearOptions = [
        ["ALL", "年份：全部"],
        ...Object.keys(yearCounts).sort((a, b) => b.localeCompare(a)).map(y => [y, `${y} (${yearCounts[y]})`]),
      ];

      const safeStatusFilter = statusOptions.some(([v]) => v === ui.paperStatusFilter) ? ui.paperStatusFilter : "ALL";
      const safeRoleFilter = roleOptions.some(([v]) => v === ui.paperRoleFilter) ? ui.paperRoleFilter : "ALL";
      const safeYearFilter = yearOptions.some(([v]) => v === ui.paperYearFilter) ? ui.paperYearFilter : "ALL";
      const q = asStr(ui.paperSearch).trim().toLowerCase();

      const filtered = enriched.filter(x => {
        if (safeStatusFilter === "PREPRINT_UNREVIEWED") {
          if (x.effStatus !== "PREPRINT_UNREVIEWED" && x.effStatus !== "STATUS_UNVERIFIED") return false;
        } else if (safeStatusFilter !== "ALL" && x.effStatus !== safeStatusFilter) {
          return false;
        }
        if (safeRoleFilter !== "ALL" && x.roleKey !== safeRoleFilter) return false;
        if (safeYearFilter !== "ALL" && x.year !== safeYearFilter) return false;
        if (q) {
          const authStr = Array.isArray(x.p.authors) ? x.p.authors.join(" ") : asStr(x.p.authors);
          const hay = `${asStr(x.p.paper_id)} ${asStr(x.p.arxiv_id)} ${asStr(x.p.title)} ${authStr} ${x.topicLabel} ${x.tags.join(" ")} ${asStr(x.p.accepted_venue)} ${asStr(x.p.journal_ref)} ${x.fetchedBy} ${x.venue} ${x.year} ${asArr(x.p.extracted_metrics).join(" ")} ${asStr(x.p.abstract_excerpt)}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const statusRank = { ACCEPTED: 0, UNDER_REVIEW: 1, PREPRINT_UNREVIEWED: 2, STATUS_UNVERIFIED: 3, REJECTED: 4 };
      filtered.sort((a, b) => {
        if (ui.paperSort === "accepted_first") {
          const d = (statusRank[a.effStatus] ?? 9) - (statusRank[b.effStatus] ?? 9);
          if (d !== 0) return d;
        }
        if (ui.paperSort === "id") {
          return asStr(a.p.arxiv_id || a.p.paper_id).localeCompare(asStr(b.p.arxiv_id || b.p.paper_id));
        }
        return asStr(b.p.arxiv_id || b.p.paper_id).localeCompare(asStr(a.p.arxiv_id || a.p.paper_id));
      });

      const groupBy = ui.paperGroupBy || "topic";
      const groupsMap = new Map();
      const groupOrderKey = (x) => {
        if (groupBy === "flat") return ["__ALL__", "全部论文", "", false];
        if (groupBy === "role") return [`role:${x.roleKey}`, PAPER_ROLE_META[x.roleKey].label, "", false];
        if (groupBy === "status") {
          const smap = { ACCEPTED: "✓ 已接收（同行评审）", UNDER_REVIEW: "⏳ 投稿在审", PREPRINT_UNREVIEWED: "⚠️ 仅预印本（未接收）", STATUS_UNVERIFIED: "❓ 接收状态未核实", REJECTED: "⛔ 已拒稿 / 排除" };
          return [`st:${x.effStatus}`, smap[x.effStatus] || x.effStatus, "", false];
        }
        if (groupBy === "venue_year") return [`vy:${x.year}·${x.venue}`, `${x.year} · ${x.venue}`, "", false];
        if (groupBy === "source") return [`src:${x.sourceKey}`, x.sourceKey, "", false];
        return [`topic:${x.topicId}`, x.topicLabel, x.topicDesc, x.topicAuto];
      };
      filtered.forEach(x => {
        const [gk, glbl, gdesc, gauto] = groupOrderKey(x);
        if (!groupsMap.has(gk)) groupsMap.set(gk, { key: gk, label: glbl, desc: gdesc, auto: gauto, items: [] });
        groupsMap.get(gk).items.push(x);
      });
      const groups = [...groupsMap.values()].sort((a, b) => {
        if (groupBy === "topic") {
          const aid = a.key.slice(6), bid = b.key.slice(6);
          const oa = hasOwn(taxOrder, aid) ? taxOrder[aid] : (aid === "__UNCLASSIFIED__" ? 99999 : 1000);
          const ob = hasOwn(taxOrder, bid) ? taxOrder[bid] : (bid === "__UNCLASSIFIED__" ? 99999 : 1000);
          if (oa !== ob) return oa - ob;
          if (a.auto !== b.auto) return a.auto ? 1 : -1;
          return b.items.length - a.items.length || a.label.localeCompare(b.label);
        }
        if (groupBy === "role") return PAPER_ROLE_META[a.key.slice(5)].order - PAPER_ROLE_META[b.key.slice(5)].order;
        if (groupBy === "status") return (statusRank[a.key.slice(3)] ?? 9) - (statusRank[b.key.slice(3)] ?? 9);
        if (groupBy === "venue_year") return b.label.localeCompare(a.label);
        return b.items.length - a.items.length || a.label.localeCompare(b.label);
      });

      const allGroupsCollapsed = groups.length > 0 && groups.every(g => Boolean(ui.collapsedPaperGroups[g.key]));
      const allCardsExpanded = filtered.length > 0 && filtered.every(x => Boolean(ui.expandedPaperIds[x.paperKey]));
      const hasActiveFilters = Boolean(q || safeStatusFilter !== "ALL" || safeRoleFilter !== "ALL" || safeYearFilter !== "ALL");

      const renderCompactPaper = (x) => {
        const { p, paperKey, topicLabel, topicAuto, roleKey, roleAuto, venue, year, fetchedBy, tags } = x;
        const isOpen = Boolean(ui.expandedPaperIds[paperKey]);
        const authStr = Array.isArray(p.authors) ? p.authors.slice(0, 6).map(v => asStr(v)).join(", ") : asStr(p.authors);
        const metrics = asArr(p.extracted_metrics);
        const hparams = asArr(p.key_hyperparams);
        const rm = PAPER_ROLE_META[roleKey];
        const showRolePill = roleKey !== "UNASSIGNED" && !(roleKey === "EXCLUDED_REJECTED" && x.effStatus === "REJECTED");
        return `
          <div class="border-t border-teal-500/12 first:border-t-0">
            <div class="px-3 py-2 flex flex-wrap items-center justify-between gap-2 hover:bg-[#0c1b27] cursor-pointer" data-toggle-paper="${esc(paperKey)}">
              <div class="flex flex-wrap items-center gap-1.5 min-w-0 flex-1">
                <span class="xq-teal mono w-3">${isOpen ? "▾" : "▸"}</span>
                ${renderAcceptanceBadge(p)}
                ${showRolePill ? `<span class="pill ${rm.cls}">${esc(rm.label)}${roleAuto ? "·自动" : ""}</span>` : ""}
                <span class="pill pill-teal mono">arXiv:${esc(p.arxiv_id)}</span>
                <span class="font-semibold text-[#e8f6f8] break-words">${esc(p.title)}</span>
              </div>
              <div class="flex flex-wrap items-center gap-1.5 shrink-0">
                <span class="pill pill-slate mono">${esc(year)} · ${esc(venue)}</span>
                ${groupBy !== "topic" ? `<span class="pill pill-slate">${esc(topicLabel)}${topicAuto ? "·源" : ""}</span>` : ""}
                ${/^https?:\/\//i.test(asStr(p.pdf_url)) ? `<a href="${esc(p.pdf_url)}" target="_blank" rel="noopener noreferrer" class="btn py-0 px-1.5" onclick="event.stopPropagation()">PDF ↗</a>` : ""}
              </div>
            </div>
            ${isOpen ? `
            <div class="px-3.5 pb-3 pt-1 space-y-2 bg-[#061018]">
              <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div class="xq-muted">
                  <span class="mono font-semibold xq-cyan">${esc(p.paper_id)}</span> · ${esc(authStr)} · 拉取：<span class="xq-teal">${esc(fetchedBy || "未知")}</span>${p.origin_stage ? ` · 阶段：${esc(p.origin_stage)}` : ""} · ${esc(p.fetched_at || "")}
                </div>
                <div class="flex gap-1.5">
                  ${/^https?:\/\//i.test(asStr(p.source_url)) ? `<a href="${esc(p.source_url)}" target="_blank" rel="noopener noreferrer" class="btn py-0.5 px-2">arXiv 摘要 ↗</a>` : ""}
                  ${/^https?:\/\//i.test(asStr(p.pdf_url)) ? `<a href="${esc(p.pdf_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-teal py-0.5 px-2">PDF 原文 ↗</a>` : ""}
                </div>
              </div>
              ${tags.length || p.classification_note ? `<div class="flex flex-wrap items-center gap-1.5">${tags.map(t => `<span class="pill pill-cyan">#${esc(t)}</span>`).join("")}${p.classification_note ? `<span class="xq-muted">分类说明：${esc(p.classification_note)}</span>` : ""}</div>` : ""}
              <div class="xq-sub px-2.5 py-1.5 flex flex-wrap justify-between gap-2">
                <span><strong class="${p.acceptance_status === "ACCEPTED" ? "xq-emerald" : "xq-amber"}">接收状态核验依据：</strong>${esc(p.acceptance_evidence || "未核实，请基线纠察员补查 arXiv comment / journal_ref")}</span>
                ${p.journal_ref ? `<span class="mono xq-emerald">journal_ref: ${esc(p.journal_ref)}</span>` : (p.arxiv_comment ? `<span class="mono xq-muted">comment: ${esc(asStr(p.arxiv_comment).slice(0, 120))}</span>` : "")}
              </div>
              <div class="xq-sub p-2 mono flex flex-wrap justify-between gap-2">
                <span>磁盘路径：<strong class="xq-teal">${esc(p.local_path)}</strong> (${(safeNum(p.size_bytes, 0) / 1024).toFixed(1)} KB)</span>
                <span class="xq-muted">SHA-256: <span class="xq-cyan">${esc(asStr(p.sha256).slice(0, 28))}…</span></span>
              </div>
              ${p.abstract_excerpt ? `<div class="xq-sub p-2.5"><span class="xq-teal font-semibold">原文摘要：</span>${esc(p.abstract_excerpt)}</div>` : ""}
              <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
                <div class="xq-sub p-2.5"><div class="font-semibold xq-emerald mb-1">核验核心指标与实测效果</div><ul class="list-disc pl-4 space-y-0.5">${metrics.map(v => `<li>${esc(v)}</li>`).join("") || "<li>详见落盘原文</li>"}</ul></div>
                <div class="xq-sub p-2.5"><div class="font-semibold xq-cyan mb-1">关键方法与超参口径</div><ul class="list-disc pl-4 space-y-0.5">${hparams.map(v => `<li>${esc(v)}</li>`).join("") || "<li>详见落盘原文</li>"}</ul></div>
              </div>
            </div>` : ""}
          </div>`;
      };

      const bodyMarkup = groups.length ? groups.map(g => {
        const gAcc = g.items.filter(x => x.effStatus === "ACCEPTED").length;
        const gRev = g.items.filter(x => x.effStatus === "UNDER_REVIEW").length;
        const gRej = g.items.filter(x => x.effStatus === "REJECTED").length;
        const gPre = g.items.length - gAcc - gRev - gRej;
        const isFolded = Boolean(ui.collapsedPaperGroups[g.key]);
        return `
          <div class="xq-panel overflow-hidden">
            <button type="button" class="w-full px-3.5 py-2.5 bg-[#060f17] flex flex-wrap items-center justify-between gap-2 text-left hover:bg-[#0a1824]" data-toggle-paper-group="${esc(g.key)}">
              <div class="flex flex-wrap items-center gap-2 min-w-0">
                <span class="xq-teal mono">${isFolded ? "▸" : "▾"}</span>
                <span class="text-sm font-semibold xq-teal">${esc(g.label)}</span>
                <span class="pill pill-slate mono">${g.items.length} 篇</span>
                ${g.auto ? `<span class="pill pill-cyan">来源自动分组</span>` : ""}
                ${g.desc ? `<span class="xq-muted truncate max-w-[320px]">${esc(g.desc)}</span>` : ""}
              </div>
              <div class="flex flex-wrap items-center gap-1.5 shrink-0">
                ${gAcc ? `<span class="pill pill-emerald">✓ ${gAcc}</span>` : ""}
                ${gRev ? `<span class="pill pill-amber">⏳ ${gRev}</span>` : ""}
                ${gPre ? `<span class="pill pill-amber">⚠️ ${gPre}</span>` : ""}
                ${gRej ? `<span class="pill pill-rose">⛔ ${gRej}</span>` : ""}
              </div>
            </button>
            ${isFolded ? "" : `<div>${g.items.map(renderCompactPaper).join("")}</div>`}
          </div>`;
      }).join("") : `<div class="xq-panel p-6 text-center xq-muted">${papers.length ? "没有符合当前筛选条件的论文，点击「重置筛选」查看全部。" : "暂无落盘论文。请在左侧主聊天框命令主管启动阶段 1 调研。"}</div>`;

      return `
        <div class="space-y-3 text-xs">
          <div class="xq-panel p-3.5 flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-3">
              ${renderRoleSVG("paper_vault", 42, "teal")}
              <div>
                <div class="text-sm font-semibold xq-teal">真实磁盘论文实证库（已实盘拉取校验 ${papers.length} 篇${filtered.length !== papers.length ? ` · 当前显示 ${filtered.length} 篇` : ""}）</div>
                <div class="xq-muted">分组头 100% 由当前项目动态生成（优先读 <code class="mono">paper_taxonomy / topic</code>，老数据自动按 <code class="mono">fetched_by</code> 来源归组，零写死领域）；点击单篇展开完整摘要、指标与 SHA-256。</div>
              </div>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="pill pill-emerald font-semibold">✓ 已接收 ${accCnt}</span>
              ${revCnt ? `<span class="pill pill-amber font-semibold">⏳ 在审 ${revCnt}</span>` : ""}
              ${preCnt ? `<span class="pill pill-amber font-semibold">⚠️ 仅预印本 ${preCnt}</span>` : ""}
              ${rejCnt ? `<span class="pill pill-rose font-semibold">⛔ 已拒稿 ${rejCnt}</span>` : ""}
            </div>
          </div>
          ${papers.length ? `
          <div class="xq-panel p-2.5 flex flex-wrap items-center gap-2">
            <input id="paper-q-in" class="xq-input flex-1 min-w-[180px]" value="${esc(ui.paperSearch)}" placeholder="检索标题 / arXiv ID / 作者 / 标签 / 会议 / 指标..." />
            <select id="paper-group-sel" class="xq-input w-40">
              ${[
                ["topic", "分组：课题赛道"],
                ["role", "分组：用途分层"],
                ["status", "分组：接收状态"],
                ["venue_year", "分组：会议与年份"],
                ["source", "分组：来源批次"],
                ["flat", "分组：平铺全部"]
              ].map(([v, l]) => `<option value="${v}" ${groupBy === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
            <select id="paper-status-sel" class="xq-input w-36">${statusOptions.map(([v, l]) => `<option value="${esc(v)}" ${safeStatusFilter === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
            <select id="paper-role-sel" class="xq-input w-36">${roleOptions.map(([v, l]) => `<option value="${esc(v)}" ${safeRoleFilter === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
            <select id="paper-year-sel" class="xq-input w-28">${yearOptions.map(([v, l]) => `<option value="${esc(v)}" ${safeYearFilter === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
            <select id="paper-sort-sel" class="xq-input w-32">
              ${[
                ["newest", "排序：最新 arXiv"],
                ["accepted_first", "排序：已接收优先"],
                ["id", "排序：编号升序"]
              ].map(([v, l]) => `<option value="${v}" ${ui.paperSort === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
            <button class="btn py-1 px-2" data-act="paper-toggle-all-groups">${allGroupsCollapsed ? "展开分组" : "收起分组"}</button>
            <button class="btn py-1 px-2" data-act="paper-toggle-all-cards">${allCardsExpanded ? "收起卡片" : "展开卡片"}</button>
            ${hasActiveFilters ? `<button class="btn btn-amber-soft py-1 px-2" data-act="paper-reset-filters">重置筛选</button>` : ""}
          </div>` : ""}
          ${bodyMarkup}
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
              <span class="text-sm font-semibold xq-blue">🧠 外援专家闸门台账（本地 Codex · ${esc(asStr(STATE.external_expert_model) || "gpt-6.3-astra")} / ${esc(asStr(STATE.external_expert_effort) || "high")}）</span>
              <span class="pill pill-blue">蓝色常驻 · 免生命周期换代</span>
              <span class="pill ${extGate.pillCls} mono">${esc(extGate.stage)}/#${extGate.iteration}：${esc(extGate.unanimousText)}${extGate.mandatory ? "（全票必过）" : "（按需）"}</span>
              ${extGate.openBlockerCount ? `<span class="pill pill-rose mono">必改 ${extGate.openBlockerCount} 项</span>` : ""}
              ${extGate.staleFiles.length ? `<span class="pill pill-amber mono">指纹过期 ${extGate.staleFiles.length} 文件</span>` : ""}
              <span class="pill pill-blue mono">${extConsults.length} 次</span>
            </div>
            <button class="btn btn-blue-soft py-0.5 px-2" data-copy-cmd="请调用外援专家 Codex (${esc(asStr(STATE.external_expert_model) || "gpt-6.3-astra")} / ${esc(asStr(STATE.external_expert_effort) || "high")}, mode=GATE_REVIEW) 只读正式送审当前阶段产出并输出结构化 JSON 裁定，写入大屏">📋 正式送审指令</button>
          </div>
          ${perExpKeys.length ? `<div class="flex flex-wrap items-center gap-1.5"><span class="xq-muted">分实验组独立闸门（阶段 4/5/6）：</span>${perExpKeys.map(k => { const ev = extGate.perExperiment[k]; const pss = ev.per_slot_status || {}; const vTxt = pss.required_count ? ` ${safeNum(pss.approved_count, 0)}/${safeNum(pss.required_count, 3)}` : ""; const cls = ev.status === "APPROVED" ? "pill-emerald" : ev.status === "RUNNING" ? "pill-cyan" : ["NEEDS_REVISION", "STALE"].includes(ev.status) ? "pill-amber" : ["BLOCKED", "ARBITRATION", "CONFLICT", "ERROR"].includes(ev.status) ? "pill-rose" : "pill-blue"; return `<span class="pill ${cls} mono">${esc(k)}: ${esc(ev.status)}${esc(vTxt)}${ev.open_blocker_count ? `(${ev.open_blocker_count})` : ""}</span>`; }).join("")}</div>` : ""}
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
                  <span class="pill pill-slate mono">槽#${getExtSlot(c)}</span>
                  ${c.shard_scope ? `<span class="pill pill-cyan">${esc(clipVisual(c.shard_scope, 20))}</span>` : ""}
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
              ${c.live_log_path ? `<div class="mono xq-muted">流式日志：${esc(c.live_log_path)}</div>` : ""}
            </div>`;
          }).join("") : `<div class="xq-muted text-center p-2">尚无外援审核记录。阶段 1–7 推进前均须通过 consult_external_expert_parallel() 完成 3 槽分片审查并获 3/3 全票 APPROVE（阶段 0 按需）；点击主图主管右侧蓝色节点可切换「正式送审」或「协作讨论」。</div>`}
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

