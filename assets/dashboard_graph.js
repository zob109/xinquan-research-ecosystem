  (() => {
    "use strict";

    // 由 Antigravity 主会话真实写入的生态状态（零假模拟、零外部 API Key！）
    const STATE = __REAL_STATE_JSON__ || {};
    const asArr = (v) => (Array.isArray(v) ? v : []);
    const asStr = (v, d = "") => (v == null ? d : String(v));
    const safeNum = (v, d = 0) => { const n = Number(v); return Number.isFinite(n) ? n : d; };
    const safeLim = (v, d = 512000) => { const n = safeNum(v, d); return n > 0 ? n : d; };
    const tailId = (v, n = 6) => asStr(v).slice(-n);
    const hasOwn = (obj, k) => Object.prototype.hasOwnProperty.call(obj, k);
    const fmtTok = (v) => {
      const n = Math.max(0, safeNum(v, 0));
      if (n >= 1000000) return `${(n / 1000000).toFixed(n % 1000000 === 0 ? 0 : 1)}M`;
      if (n >= 1000) return `${(n / 1000).toFixed(n >= 100000 || n % 1000 === 0 ? 0 : 1)}K`;
      return String(Math.round(n));
    };

    const STAGE_ORDER = ["SURVEY", "IDEA_DESIGN", "EXP_PLAN", "CODE_IMPL", "PERF_OPT", "EXP_EXECUTION", "VERIFY_CONCLUDE"];
    const STAGE_META = {
      IDLE:            { idx: 0, short: "静候立项", title: "阶段 0 · 静候立项" },
      SURVEY:          { idx: 1, short: "① 调研与综述", title: "阶段 1 · 文献与基线调研" },
      IDEA_DESIGN:     { idx: 2, short: "② Idea假设", title: "阶段 2 · Idea 与理论假设" },
      EXP_PLAN:        { idx: 3, short: "③ 方案预审", title: "阶段 3 · 实验方案与公平性预审" },
      CODE_IMPL:       { idx: 4, short: "④ 代码严审", title: "阶段 4 · Golden Reference 实现与严审" },
      PERF_OPT:        { idx: 5, short: "⑤ 极致提速", title: "阶段 5 · 训练速度极致压缩与算子优化" },
      EXP_EXECUTION:   { idx: 6, short: "⑥ 正式实验", title: "阶段 6 · 锁定加速代码正式实验与监控" },
      VERIFY_CONCLUDE: { idx: 7, short: "⑦ 验真沉淀", title: "阶段 7 · 消融验真与 70% 沉淀" }
    };

    const ui = {
      tab: "stage",
      selectedAgentId: null,
      selectedExternalSlot: 0,
      drawerTab: "io",
      selectedHandoffId: (asArr(STATE.handoffs)[0]?.handoff_id) || null,
      selectedVaultId: (asArr(STATE.archived_agents)[0]?.agent_id) || null,
      modal: null,
      netZoom: 0.94,
      netOnlyAlerts: false,
      showKilledExps: false,
      logSearch: "",
      logCat: "ALL",
      expandedLogSeq: null,
      paperSearch: "",
      paperGroupBy: "topic",
      paperStatusFilter: "ALL",
      paperRoleFilter: "ALL",
      paperYearFilter: "ALL",
      paperSort: "newest",
      collapsedPaperGroups: {},
      expandedPaperIds: {},
      nodeOffsets: {},
      toast: null,
      copyFallback: null
    };

    const STAGE_ALLOWED_UI = {
      IDLE: new Set(["chief_director", "handoff_auditor", "archivist_scribe"]),
      SURVEY: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "literature_scout", "survey_synthesizer", "baseline_inspector"]),
      IDEA_DESIGN: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "theory_architect", "idea_redteam_reviewer"]),
      EXP_PLAN: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "experiment_designer", "plan_fairness_auditor"]),
      CODE_IMPL: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "research_engineer", "code_auditor"]),
      PERF_OPT: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "perf_kernel_engineer", "perf_equiv_auditor"]),
      EXP_EXECUTION: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "exp_runner", "experiment_auditor"]),
      VERIFY_CONCLUDE: new Set(["chief_director", "handoff_auditor", "archivist_scribe", "result_verifier", "paper_writer"])
    };
    const getActiveStageAgents = () => {
      const currStage = STATE.research_stage || "IDLE";
      const allowedRoles = hasOwn(STAGE_ALLOWED_UI, currStage) ? STAGE_ALLOWED_UI[currStage] : STAGE_ALLOWED_UI.IDLE;
      return asArr(STATE.agents).filter(a =>
        a && typeof a === "object"
        && allowedRoles.has(a.role_id)
        && a.status !== "ARCHIVED"
        && a.status !== "FROZEN_KILLED"
        && a.live_state !== "killed"
        && a.live_state !== "archived"
      );
    };

    const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
    const clipVisual = (s, maxCols) => {
      let cols = 0, out = "";
      for (const ch of String(s ?? "")) {
        const w = ch.charCodeAt(0) > 127 ? 2 : 1;
        if (cols + w > maxCols) return out + "…";
        cols += w;
        out += ch;
      }
      return out;
    };
    const displayName = (ag) => {
      if (!ag || typeof ag !== "object") return "未命名 Gen-1";
      const base = asStr(ag.role_name || ag.role_id || "未命名");
      const tag = ag.experiment_id ? ` [${asStr(ag.experiment_id)}]` : ag.scope_tag ? ` [${asStr(ag.scope_tag)}]` : "";
      return `${base}${tag} Gen-${safeNum(ag.generation, 1)}`;
    };
    const showToast = (msg, sticky = false) => {
      ui.toast = msg;
      if (!sticky) ui.copyFallback = null;
      renderToast();
      if (!sticky) setTimeout(() => { if (ui.toast === msg && !ui.copyFallback) { ui.toast = null; renderToast(); } }, 3200);
    };
    function legacyExecCopy(txt) {
      if (typeof document === "undefined" || !document.createElement || !document.execCommand) return false;
      const ta = document.createElement("textarea");
      ta.value = txt;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0;";
      document.body.appendChild(ta);
      let ok = false;
      try {
        ta.focus();
        ta.select();
        if (typeof ta.setSelectionRange === "function") ta.setSelectionRange(0, txt.length);
        ok = Boolean(document.execCommand("copy"));
      } catch (_) {
        ok = false;
      } finally {
        document.body.removeChild(ta);
      }
      return ok;
    }
    function copyText(txt, tip) {
      const text = asStr(txt);
      const okMsg = tip || `已复制：${text}`;
      const succeed = () => showToast(okMsg, false);
      const failManual = () => {
        ui.copyFallback = text;
        showToast("当前预览窗禁用了自动剪贴板，请直接按 Ctrl+C / ⌘C 复制下方指令后再粘贴到左侧：", true);
      };
      if (legacyExecCopy(text)) {
        succeed();
        return;
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(succeed).catch(failManual);
      } else {
        failManual();
      }
    }

    // 纯代码 SVG 简笔画角色库（零光栅图片）
    function getRoleSVGPaths(roleId, stroke = "#2dd4bf", sub = "#67e8f9") {
      const map = {
        user_supreme: `<path d="M21 15 L25 9 L32 13 L39 9 L43 15 Z" stroke="${sub}" fill="rgba(34,211,238,0.2)"/><circle cx="32" cy="25" r="8.5" stroke="${stroke}"/><circle cx="29" cy="24.5" r="1.1" fill="${stroke}"/><circle cx="35" cy="24.5" r="1.1" fill="${stroke}"/><path d="M29 28 Q32 30.5 35 28" stroke="${stroke}"/><path d="M17 53 C18 41, 24 37, 32 37 C40 37, 46 41, 47 53" stroke="${stroke}"/>`,
        router_guardian: `<path d="M32 11 L49 18 V32 C49 43, 41.5 50, 32 54 C22.5 50, 15 43, 15 32 V18 Z" stroke="${sub}" fill="rgba(34,211,238,0.12)"/><circle cx="32" cy="29" r="5" stroke="${stroke}"/><path d="M23 41 H41" stroke="${stroke}"/><circle cx="23" cy="41" r="2" fill="${sub}"/><circle cx="41" cy="41" r="2" fill="${sub}"/>`,
        chief_director: `<ellipse cx="32" cy="13.5" rx="14" ry="3.4" stroke="${sub}" stroke-dasharray="3 2"/><circle cx="32" cy="24" r="8.5" stroke="${stroke}"/><circle cx="29" cy="24" r="1.1" fill="${stroke}"/><circle cx="35" cy="24" r="1.1" fill="${stroke}"/><path d="M29.5 28 Q32 30 34.5 28" stroke="${stroke}"/><path d="M17 53 C18 40, 24 36, 32 36 C40 36, 46 40, 47 53" stroke="${stroke}"/><path d="M47 44 L55 31" stroke="${sub}"/><circle cx="56" cy="29.5" r="2.1" fill="${sub}"/>`,
        literature_scout: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><circle cx="23.5" cy="22.5" r="1" fill="${stroke}"/><circle cx="28.5" cy="22.5" r="1" fill="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><path d="M37 22 L53 16 L55 21 L39 27 Z" stroke="${sub}" fill="rgba(34,211,238,0.16)"/><rect x="43" y="34" width="12" height="15" rx="2" stroke="${sub}" fill="rgba(45,212,191,0.12)"/>`,
        baseline_inspector: `<circle cx="28" cy="23" r="8" stroke="${stroke}"/><rect x="21.5" y="20.5" width="5.5" height="3.8" rx="1" stroke="${sub}"/><rect x="29" y="20.5" width="5.5" height="3.8" rx="1" stroke="${sub}"/><path d="M15 53 C16 41, 21 36, 28 36 C35 36, 40 41, 41 53" stroke="${stroke}"/><circle cx="46" cy="39" r="6.5" stroke="${sub}"/><line x1="50.8" y1="44" x2="56" y2="49.5" stroke="${sub}" stroke-width="2.6"/>`,
        survey_synthesizer: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><circle cx="23.5" cy="22.5" r="1" fill="${stroke}"/><circle cx="28.5" cy="22.5" r="1" fill="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><path d="M40 31 Q46 28 52 31 V49 Q46 46 40 49 Z" stroke="${sub}" fill="rgba(45,212,191,0.12)"/><line x1="46" y1="29.5" x2="46" y2="47.5" stroke="${sub}"/>`,
        theory_architect: `<circle cx="28" cy="24" r="8" stroke="${stroke}"/><circle cx="25.5" cy="23.5" r="1" fill="${stroke}"/><circle cx="30.5" cy="23.5" r="1" fill="${stroke}"/><path d="M15 53 C16 41, 21 36, 28 36 C35 36, 40 41, 41 53" stroke="${stroke}"/><circle cx="48" cy="20" r="6" stroke="${sub}" fill="rgba(34,211,238,0.14)"/><path d="M46 26 L50 26" stroke="${sub}"/>`,
        idea_redteam_reviewer: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><circle cx="23.5" cy="22.5" r="1" fill="${stroke}"/><circle cx="28.5" cy="22.5" r="1" fill="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><circle cx="48" cy="39" r="8" stroke="${sub}" fill="rgba(251,113,133,0.12)"/><circle cx="48" cy="39" r="3.5" stroke="${sub}"/><line x1="48" y1="29" x2="48" y2="33" stroke="${sub}"/><line x1="48" y1="45" x2="48" y2="49" stroke="${sub}"/><line x1="38" y1="39" x2="42" y2="39" stroke="${sub}"/><line x1="54" y1="39" x2="58" y2="39" stroke="${sub}"/>`,
        experiment_designer: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><circle cx="23.5" cy="22.5" r="1" fill="${stroke}"/><circle cx="28.5" cy="22.5" r="1" fill="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><rect x="40" y="31" width="16" height="18" rx="2" stroke="${sub}" fill="rgba(34,211,238,0.12)"/><line x1="40" y1="37" x2="56" y2="37" stroke="${sub}"/><line x1="48" y1="31" x2="48" y2="49" stroke="${sub}"/>`,
        plan_fairness_auditor: `<circle cx="27" cy="23" r="8" stroke="${stroke}"/><path d="M14 53 C15 41, 20 36, 27 36 C34 36, 39 41, 40 53" stroke="${stroke}"/><line x1="39" y1="32" x2="57" y2="32" stroke="${sub}"/><line x1="48" y1="27" x2="48" y2="48" stroke="${sub}"/><path d="M41 32 L38 39 H44 Z" stroke="${sub}"/><path d="M55 32 L52 39 H58 Z" stroke="${sub}"/><line x1="43" y1="48" x2="53" y2="48" stroke="${stroke}"/>`,
        code_auditor: `<circle cx="27" cy="23" r="8" stroke="${stroke}"/><path d="M14 53 C15 41, 20 36, 27 36 C34 36, 39 41, 40 53" stroke="${stroke}"/><path d="M45 31 L56 34.5 V43.5 C56 48.5, 51.5 52, 45 54 C38.5 52, 34 48.5, 34 43.5 V34.5 Z" stroke="${sub}" fill="rgba(34,211,238,0.12)"/><path d="M41 42 L44 45 L49.5 39" stroke="${stroke}"/>`,
        experiment_auditor: `<circle cx="32" cy="23" r="8" stroke="${stroke}"/><path d="M18 53 C19 41, 24 36, 32 36 C40 36, 45 41, 46 53" stroke="${stroke}"/><line x1="12" y1="35" x2="52" y2="35" stroke="${sub}"/><path d="M14 35 L10 43 H18 Z" stroke="${sub}"/><path d="M50 35 L46 43 H54 Z" stroke="${sub}"/>`,
        research_engineer: `<circle cx="27" cy="24" r="8" stroke="${stroke}"/><path d="M14 53 C15 41, 20 36, 27 36 C34 36, 39 41, 40 53" stroke="${stroke}"/><rect x="39" y="34" width="17" height="12" rx="2" stroke="${sub}"/><path d="M44 38 L42 40 L44 42 M51 38 L53 40 L51 42" stroke="${stroke}"/>`,
        perf_kernel_engineer: `<circle cx="26" cy="24" r="8" stroke="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><path d="M49 17 L41 33 H48 L45 48 L57 29 H49 Z" stroke="${sub}" fill="rgba(34,211,238,0.2)"/>`,
        perf_equiv_auditor: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><rect x="40" y="29" width="16" height="18" rx="3" stroke="${sub}" fill="rgba(52,211,153,0.12)"/><line x1="43" y1="35" x2="53" y2="35" stroke="${stroke}"/><line x1="43" y1="41" x2="53" y2="41" stroke="${stroke}"/>`,
        exp_runner: `<circle cx="26" cy="24" r="8" stroke="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><circle cx="47" cy="39" r="9" stroke="${sub}" fill="rgba(45,212,191,0.12)"/><path d="M44.5 34.5 L52 39 L44.5 43.5 Z" stroke="${stroke}" fill="rgba(45,212,191,0.35)"/>`,
        result_verifier: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><path d="M14 53 C15 41, 20 36, 26 36 C32 36, 37 41, 38 53" stroke="${stroke}"/><rect x="42" y="39" width="4" height="13" stroke="${sub}"/><rect x="48" y="32" width="4" height="20" stroke="${sub}"/><rect x="54" y="25" width="4" height="27" stroke="${stroke}"/>`,
        paper_writer: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><circle cx="23.5" cy="22.5" r="1" fill="${stroke}"/><circle cx="28.5" cy="22.5" r="1" fill="${stroke}"/><path d="M13 53 C14 41, 19 36, 26 36 C33 36, 38 41, 39 53" stroke="${stroke}"/><rect x="41" y="29" width="14" height="20" rx="2" stroke="${sub}" fill="rgba(45,212,191,0.1)"/><path d="M44 35 H52 M44 40 H52 M44 45 H49" stroke="${stroke}"/><path d="M50 48 L57 41" stroke="${sub}" stroke-width="2.4"/>`,
        handoff_auditor: `<circle cx="27" cy="23" r="8" stroke="${stroke}"/><path d="M14 53 C15 41, 20 36, 27 36 C34 36, 39 41, 40 53" stroke="${stroke}"/><rect x="41" y="28" width="15" height="21" rx="2" stroke="${sub}"/><path d="M45 36 L47 38 L52 33" stroke="${stroke}"/><line x1="45" y1="43" x2="52" y2="43" stroke="${sub}"/>`,
        archivist_scribe: `<circle cx="26" cy="23" r="8" stroke="${stroke}"/><path d="M14 53 C15 41, 19 36, 26 36 C33 36, 37 41, 38 53" stroke="${stroke}"/><rect x="41" y="26" width="14" height="25" rx="2" stroke="${sub}"/><line x1="45" y1="33" x2="51" y2="33" stroke="${stroke}"/><line x1="45" y1="39" x2="51" y2="39" stroke="${stroke}"/>`,
        paper_vault: `<rect x="14" y="16" width="22" height="30" rx="2.5" stroke="${stroke}" fill="rgba(45,212,191,0.1)"/><rect x="28" y="20" width="22" height="30" rx="2.5" stroke="${sub}" fill="#050c13"/><line x1="33" y1="29" x2="45" y2="29" stroke="${stroke}"/><line x1="33" y1="35" x2="45" y2="35" stroke="${stroke}"/><path d="M33 42 L36.5 45 L44 39" stroke="${sub}"/>`,
        vault_node: `<rect x="14" y="17" width="36" height="32" rx="4" stroke="${stroke}" fill="rgba(45,212,191,0.08)"/><circle cx="32" cy="33" r="6" stroke="${sub}"/><line x1="32" y1="27" x2="32" y2="39" stroke="${sub}"/>`,
        external_expert: `<circle cx="28" cy="23" r="8" stroke="${stroke}"/><rect x="21.5" y="20.5" width="5.5" height="3.8" rx="1" stroke="${sub}"/><rect x="29" y="20.5" width="5.5" height="3.8" rx="1" stroke="${sub}"/><path d="M15 53 C16 41, 21 36, 28 36 C35 36, 40 41, 41 53" stroke="${stroke}"/><path d="M47 17 L50 23 L56 26 L50 29 L47 35 L44 29 L38 26 L44 23 Z" stroke="${sub}" fill="rgba(59,130,246,0.24)"/><circle cx="48" cy="43" r="5" stroke="${sub}"/><path d="M45 43 H51 M48 40 V46" stroke="${stroke}"/>`,
        killed_branch: `<path d="M22 49 V26 C22 18, 42 18, 42 26 V49 Z" stroke="${stroke}" fill="rgba(148,163,184,0.08)"/><line x1="16" y1="49" x2="48" y2="49" stroke="${stroke}"/><path d="M27 31 L37 41 M37 31 L27 41" stroke="${sub}" stroke-width="2.2"/>`
      };
      return hasOwn(map, roleId) ? map[roleId] : map.literature_scout;
    }

    // 历史未标注 expert_slot 的记录默认严格归属 1 号槽位，绝不假均摊到 2/3 号槽位（拒绝 bool/字符串）
    function getExtSlot(c) {
      const s = c && c.expert_slot;
      return (typeof s === "number" && Number.isInteger(s) && s >= 1 && s <= 3) ? s : 1;
    }

    function mapExtSlotVisual(sObj, slot) {
      const st = asStr(sObj?.status || "PENDING").toUpperCase();
      const obCnt = safeNum(sObj?.open_blocker_count ?? asArr(sObj?.open_blockers).length, 0);
      const scope = asStr(sObj?.shard_scope || "").trim();
      const shortScope = scope ? clipVisual(scope, 16) : "";
      const running = Boolean(sObj?.running || st === "RUNNING");
      const subBase = scope ? shortScope : `分片槽#${slot}`;
      if (st === "RUNNING") return { badgeText: "⏳审稿中", compactMark: "⏳审中", badgeStroke: "#22d3ee", badgeColor: "#67e8f9", pillCls: "pill-cyan", subLine: `${subBase} · 审稿中`, edgeLabel: `槽#${slot}审稿中`, edgeKind: "external", running: true };
      if (st === "APPROVED") return { badgeText: "✓认可", compactMark: "✓", badgeStroke: "#34d399", badgeColor: "#6ee7b7", pillCls: "pill-emerald", subLine: scope ? shortScope : `分片槽#${slot} · 已认可`, edgeLabel: "已认可放行", edgeKind: "external", running };
      if (st === "STALE") return { badgeText: "↻过期", compactMark: "↻过期", badgeStroke: "#fbbf24", badgeColor: "#fde68a", pillCls: "pill-amber", subLine: scope ? `${shortScope}·过期` : `分片槽#${slot} · 已过期`, edgeLabel: "已改须重审", edgeKind: "external_pending", running };
      if (st === "CONFLICT") return { badgeText: "⚠冲突", compactMark: "⚠冲突", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: scope ? `${shortScope}·冲突` : `分片槽#${slot} · 双审冲突`, edgeLabel: "双审分歧", edgeKind: "external_blocked", running };
      if (st === "ARBITRATION") return { badgeText: "⚖仲裁", compactMark: "⚖仲裁", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: scope ? `${shortScope}·仲裁` : `分片槽#${slot} · 待仲裁`, edgeLabel: "待用户仲裁", edgeKind: "external_blocked", running };
      if (st === "BLOCKED") return { badgeText: "✗打回", compactMark: "✗打回", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: scope ? `${shortScope}·打回` : `分片槽#${slot} · 打回改`, edgeLabel: "打回整改", edgeKind: "external_blocked", running };
      if (st === "NEEDS_REVISION") {
        const bTxt = obCnt ? `⚠整改(${obCnt}项)` : "⚠整改";
        return { badgeText: bTxt, compactMark: obCnt ? `⚠改${obCnt}` : "⚠整改", badgeStroke: "#fbbf24", badgeColor: "#fde68a", pillCls: "pill-amber", subLine: scope ? shortScope : `分片槽#${slot} · 须整改`, edgeLabel: "须修改重审", edgeKind: "external_pending", running };
      }
      if (st === "ERROR") return { badgeText: "✗异常", compactMark: "✗异常", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: scope ? `${shortScope}·异常` : `分片槽#${slot} · 审异常`, edgeLabel: "重审异常", edgeKind: "external_blocked", running };
      if (st === "OPTIONAL") return { badgeText: "按需", compactMark: "按需", badgeStroke: "#60a5fa", badgeColor: "#93c5fd", pillCls: "pill-blue", subLine: scope ? shortScope : `分片槽#${slot} · 按需审`, edgeLabel: "按需呼请", edgeKind: "external_pending", running };
      return { badgeText: "待审", compactMark: "待审", badgeStroke: "#60a5fa", badgeColor: "#93c5fd", pillCls: "pill-blue", subLine: scope ? shortScope : `分片槽#${slot} · 待审`, edgeLabel: "必过分片关", edgeKind: "external_pending", running };
    }

    function getExternalGateMeta() {
      const currStage = asStr(STATE.research_stage || "IDLE").trim();
      const currIter = safeNum(STATE.research_iteration, 1);
      const all = asArr(STATE.external_consults).filter(x => x && typeof x === "object");
      const runningMap = (STATE.external_expert_running && typeof STATE.external_expert_running === "object") ? STATE.external_expert_running : {};
      const snap = (STATE.external_gate_snapshot && typeof STATE.external_gate_snapshot === "object"
        && asStr(STATE.external_gate_snapshot.stage).trim() === currStage
        && safeNum(STATE.external_gate_snapshot.iteration, 1) === currIter)
        ? STATE.external_gate_snapshot
        : null;
      const optionalStages = new Set(["IDLE"]);
      const mapCanonical = (v) => {
        const up = asStr(v).trim().toUpperCase();
        if (up === "ADVISORY_PASS" || up === "APPROVE" || up === "PASS") return "APPROVE";
        if (up === "ADVISORY_CONCERNS" || up === "REVISE" || up === "CONCERNS") return "REVISE";
        if (up === "ADVISORY_BLOCKER" || up === "REJECT_FATAL" || up === "BLOCKER") return "REJECT_FATAL";
        if (up === "ARBITRATION_APPROVED") return "ARBITRATION_APPROVED";
        if (up === "DISCUSSION_NOTE") return "DISCUSSION_NOTE";
        return up || "ERROR";
      };
      const isGateRec = (c) => {
        const m = asStr(c.mode).trim().toUpperCase();
        if (m) return m === "GATE_REVIEW";
        const cv = mapCanonical(c.verdict);
        return ["SURVEY_REVIEW", "IDEA_REVIEW", "PLAN_REVIEW", "CODE_REVIEW", "PERF_OPT_REVIEW", "CONFIG_REVIEW", "RUN_AUDIT_REVIEW", "FINAL_REVIEW"].includes(asStr(c.kind).trim().toUpperCase())
          || ["APPROVE", "REVISE", "REJECT_FATAL", "ARBITRATION_APPROVED"].includes(cv);
      };

      const evalSlotFallback = (eid, slot) => {
        const rawRun = runningMap[String(slot)];
        const runInfo = (rawRun && typeof rawRun === "object"
          && asStr(rawRun.stage).trim() === currStage
          && safeNum(rawRun.iteration, 1) === currIter
          && asStr(rawRun.experiment_id).trim() === eid) ? rawRun : null;
        const isRunAny = Boolean(runInfo);
        const runMode = runInfo ? asStr(runInfo.mode || "GATE_REVIEW").toUpperCase() : "";
        const isRunGate = isRunAny && runMode === "GATE_REVIEW";
        const sRecs = all.filter(c => asStr(c.stage).trim() === currStage && safeNum(c.iteration, 1) === currIter && asStr(c.experiment_id).trim() === eid && getExtSlot(c) === slot);
        const gRecs = sRecs.filter(isGateRec);
        const lt = gRecs.length ? gRecs[0] : null;
        if (!lt) {
          return {
            slot, node_id: `NODE_EXTERNAL_CODEX_${slot}`, shard_scope: asStr(runInfo?.shard_scope || ""),
            status: isRunGate ? "RUNNING" : (optionalStages.has(currStage) ? "OPTIONAL" : "PENDING"),
            approved: isRunGate ? false : optionalStages.has(currStage),
            running: isRunAny, running_mode: runMode, latest_consult_id: "", latest_verdict: "", latest_kind: "",
            open_blockers: [], open_blocker_count: 0, stale_files: [], bound_files: [], bound_file_count: 0,
            review_round: 0, arbitration_needed: false, conflict_detected: false, live_log_path: "", report_md_path: "",
          };
        }
        const cv = mapCanonical(lt.verdict);
        const lst = asStr(lt.status).trim().toUpperCase();
        const obs = asArr(lt.blocking_issues).filter(b => b && typeof b === "object" && asStr(b.status || "OPEN").toUpperCase() !== "FIXED");
        const rr = safeNum(lt.review_round, gRecs.length);
        const arb = Boolean(lt.arbitration_needed);
        const conf = Boolean(lt.conflict_detected);
        const bFiles = (lt.file_hashes && typeof lt.file_hashes === "object") ? Object.keys(lt.file_hashes) : [];
        let st = "ERROR", ok = false;
        if (isRunGate) { st = "RUNNING"; ok = false; }
        else if (["APPROVE", "ARBITRATION_APPROVED"].includes(cv) && lst === "COMPLETED") {
          if (conf) { st = "CONFLICT"; ok = false; } else { st = "APPROVED"; ok = true; }
        } else if (arb) { st = "ARBITRATION"; ok = false; }
        else if (cv === "REJECT_FATAL") { st = "BLOCKED"; ok = false; }
        else if (cv === "REVISE") { st = "NEEDS_REVISION"; ok = false; }
        return {
          slot, node_id: `NODE_EXTERNAL_CODEX_${slot}`, shard_scope: asStr(lt.shard_scope || runInfo?.shard_scope || ""),
          status: st, approved: ok, running: isRunAny, running_mode: runMode,
          latest_consult_id: asStr(lt.consult_id || ""), latest_verdict: cv, latest_kind: asStr(lt.kind || ""),
          open_blockers: obs, open_blocker_count: obs.length, stale_files: [],
          bound_files: bFiles, bound_file_count: bFiles.length, review_round: rr,
          arbitration_needed: arb, conflict_detected: conf,
          live_log_path: asStr(lt.live_log_path || ""), report_md_path: asStr(lt.report_md_path || ""),
        };
      };

      let status = "";
      let approved = false;
      let latest = null;
      let stageCount = 0;
      let openBlockers = [];
      let staleFiles = [];
      let arbitrationNeeded = false;
      let conflictDetected = false;
      let perExp = {};
      let perSlot = {};
      let perSlotStatus = null;
      let reviewRound = 0;
      let arbExpId = "";
      let worstExpId = "";

      if (snap) {
        status = asStr(snap.status || (optionalStages.has(currStage) ? "OPTIONAL" : "PENDING")).toUpperCase();
        approved = Boolean(snap.approved);
        stageCount = safeNum(snap.stage_consult_count, 0);
        openBlockers = asArr(snap.open_blockers).filter(x => x && typeof x === "object");
        staleFiles = asArr(snap.stale_files).filter(x => x && typeof x === "object");
        arbitrationNeeded = Boolean(snap.arbitration_needed);
        conflictDetected = Boolean(snap.conflict_detected);
        perExp = (snap.per_experiment && typeof snap.per_experiment === "object") ? snap.per_experiment : {};
        perSlot = (snap.per_slot && typeof snap.per_slot === "object") ? snap.per_slot : {};
        perSlotStatus = (snap.per_slot_status && typeof snap.per_slot_status === "object") ? snap.per_slot_status : null;
        reviewRound = safeNum(snap.review_round, 0);
        worstExpId = asStr(snap.worst_experiment_id || snap.experiment_id || "");
        if (snap.latest_consult_id) latest = all.find(c => c.consult_id === snap.latest_consult_id) || null;
        arbExpId = Object.keys(perExp).find(k => perExp[k] && typeof perExp[k] === "object" && perExp[k].arbitration_needed) || worstExpId;
        if (!perSlot["1"]) {
          [1, 2, 3].forEach(s => { perSlot[String(s)] = evalSlotFallback(worstExpId, s); });
        }
      } else {
        const evalOne = (eid) => {
          const ps = {};
          [1, 2, 3].forEach(s => { ps[String(s)] = evalSlotFallback(eid, s); });
          const req = [1, 2, 3];
          const appSlots = req.filter(s => ps[String(s)].approved && !ps[String(s)].conflict_detected);
          const pss = {
            required_slots: req,
            approved_slots: appSlots,
            pending_slots: req.filter(s => ["PENDING", "OPTIONAL"].includes(ps[String(s)].status)),
            running_slots: req.filter(s => ps[String(s)].status === "RUNNING"),
            revise_slots: req.filter(s => ps[String(s)].status === "NEEDS_REVISION"),
            stale_slots: req.filter(s => ps[String(s)].status === "STALE"),
            fatal_slots: req.filter(s => ["BLOCKED", "ARBITRATION", "CONFLICT"].includes(ps[String(s)].status)),
            error_slots: req.filter(s => ps[String(s)].status === "ERROR"),
            approved_count: appSlots.length,
            required_count: 3,
            unanimous: appSlots.length === 3,
          };
          const prio = ["ARBITRATION", "BLOCKED", "CONFLICT", "STALE", "RUNNING", "NEEDS_REVISION", "ERROR", "PENDING", "APPROVED"];
          const st = optionalStages.has(currStage)
            ? (pss.running_slots.length ? "RUNNING" : (pss.fatal_slots.length ? ps[String(pss.fatal_slots[0])].status : "OPTIONAL"))
            : (prio.find(x => req.some(s => ps[String(s)].status === x)) || "APPROVED");
          const lead = req.map(s => ps[String(s)]).find(o => o.status === st) || ps["1"];
          const ok = optionalStages.has(currStage) ? (pss.running_slots.length === 0 && pss.fatal_slots.length === 0) : (appSlots.length === 3 && !req.some(s => ps[String(s)].conflict_detected));
          const lt = lead.latest_consult_id ? (all.find(c => c.consult_id === lead.latest_consult_id) || null) : null;
          return {
            status: st, approved: ok, latest: lt,
            openBlockers: req.flatMap(s => ps[String(s)].open_blockers.map(b => ({ ...b, expert_slot: s }))),
            reviewRound: lead.review_round,
            arbitrationNeeded: req.some(s => ps[String(s)].arbitration_needed),
            conflictDetected: req.some(s => ps[String(s)].conflict_detected),
            perSlot: ps, perSlotStatus: pss,
          };
        };
        const stageRecs = all.filter(c => asStr(c.stage).trim() === currStage && safeNum(c.iteration, 1) === currIter);
        stageCount = stageRecs.length;
        const KILLED_SET = new Set(["KILLED_BY_REWIND", "KILLED_BRANCH", "TERMINATED", "ARCHIVED"]);
        const activeExps = ["CODE_IMPL", "PERF_OPT", "EXP_EXECUTION"].includes(currStage)
          ? asArr(STATE.experiments).filter(e => e && typeof e === "object" && safeNum(e.iteration, 1) === currIter && !KILLED_SET.has(e.status) && asStr(e.exp_id).trim())
          : [];
        if (activeExps.length) {
          const prio = ["ARBITRATION", "BLOCKED", "CONFLICT", "STALE", "RUNNING", "NEEDS_REVISION", "ERROR", "PENDING", "APPROVED"];
          activeExps.forEach(e => {
            const eid = asStr(e.exp_id).trim();
            const r = evalOne(eid);
            perExp[eid] = { status: r.status, approved: r.approved, open_blocker_count: r.openBlockers.length, arbitration_needed: r.arbitrationNeeded, conflict_detected: r.conflictDetected, per_slot: r.perSlot, per_slot_status: r.perSlotStatus };
          });
          const worst = prio.find(st => activeExps.some(e => perExp[asStr(e.exp_id).trim()].status === st)) || "APPROVED";
          const wEid = asStr(activeExps.find(e => perExp[asStr(e.exp_id).trim()].status === worst).exp_id).trim();
          const wr = evalOne(wEid);
          status = worst; approved = activeExps.every(e => perExp[asStr(e.exp_id).trim()].approved);
          latest = wr.latest; openBlockers = wr.openBlockers; reviewRound = wr.reviewRound;
          arbitrationNeeded = activeExps.some(e => perExp[asStr(e.exp_id).trim()].arbitration_needed);
          conflictDetected = activeExps.some(e => perExp[asStr(e.exp_id).trim()].conflict_detected);
          perSlot = wr.perSlot; perSlotStatus = wr.perSlotStatus; worstExpId = wEid;
          arbExpId = Object.keys(perExp).find(k => perExp[k].arbitration_needed) || wEid;
        } else {
          const r = evalOne("");
          status = r.status; approved = r.approved; latest = r.latest;
          openBlockers = r.openBlockers; reviewRound = r.reviewRound;
          arbitrationNeeded = r.arbitrationNeeded; conflictDetected = r.conflictDetected;
          perSlot = r.perSlot; perSlotStatus = r.perSlotStatus;
        }
      }

      if (!perSlotStatus) {
        const req = [1, 2, 3];
        const appSlots = req.filter(s => Boolean(perSlot[String(s)]?.approved));
        perSlotStatus = {
          required_slots: req, approved_slots: appSlots,
          pending_slots: req.filter(s => ["PENDING", "OPTIONAL"].includes(asStr(perSlot[String(s)]?.status))),
          running_slots: req.filter(s => asStr(perSlot[String(s)]?.status) === "RUNNING"),
          revise_slots: req.filter(s => asStr(perSlot[String(s)]?.status) === "NEEDS_REVISION"),
          stale_slots: req.filter(s => asStr(perSlot[String(s)]?.status) === "STALE"),
          fatal_slots: req.filter(s => ["BLOCKED", "ARBITRATION", "CONFLICT"].includes(asStr(perSlot[String(s)]?.status))),
          error_slots: req.filter(s => asStr(perSlot[String(s)]?.status) === "ERROR"),
          approved_count: appSlots.length, required_count: 3, unanimous: appSlots.length === 3,
        };
      }

      const slotBadges = [1, 2, 3].map(s => {
        const vis = mapExtSlotVisual(perSlot[String(s)], s);
        return `#${s}${vis.compactMark}`;
      }).join(" ");
      const unanimousText = optionalStages.has(currStage)
        ? `按需（${slotBadges}）`
        : `${safeNum(perSlotStatus.approved_count, 0)}/${safeNum(perSlotStatus.required_count, 3)} 认可（${slotBadges}）`;

      const common = {
        status, approved, latest, totalCount: all.length, stageCount, stage: currStage, iteration: currIter,
        openBlockers, openBlockerCount: openBlockers.length, staleFiles, arbitrationNeeded, arbExpId, worstExpId,
        conflictDetected, perExperiment: perExp, perSlot, perSlotStatus, unanimousText, reviewRound,
        mandatory: !optionalStages.has(currStage), internalAuditStatus: snap ? asStr(snap.internal_audit_status || "") : "",
      };
      if (status === "RUNNING") return { ...common, badgeText: "⏳审稿中", badgeStroke: "#22d3ee", badgeColor: "#67e8f9", pillCls: "pill-cyan", subLine: "常驻免换代 · 审稿中", edgeLabel: "审稿中", edgeKind: "external" };
      if (status === "APPROVED") return { ...common, badgeText: `✓${safeNum(perSlotStatus.approved_count, 3)}/${safeNum(perSlotStatus.required_count, 3)}全票`, badgeStroke: "#34d399", badgeColor: "#6ee7b7", pillCls: "pill-emerald", subLine: "常驻免换代 · 已认可", edgeLabel: "全票放行", edgeKind: "external" };
      if (status === "STALE") return { ...common, badgeText: "↻过期", badgeStroke: "#fbbf24", badgeColor: "#fde68a", pillCls: "pill-amber", subLine: "常驻免换代 · 已过期", edgeLabel: "已改须重审", edgeKind: "external_pending" };
      if (status === "CONFLICT") return { ...common, badgeText: "⚠冲突", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: "常驻免换代 · 双审冲突", edgeLabel: "双审冲突", edgeKind: "external_blocked" };
      if (status === "ARBITRATION") return { ...common, badgeText: "⚖仲裁", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: "常驻免换代 · 待仲裁", edgeLabel: "待用户仲裁", edgeKind: "external_blocked" };
      if (status === "BLOCKED") return { ...common, badgeText: "✗打回", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: "常驻免换代 · 打回改", edgeLabel: "打回整改", edgeKind: "external_blocked" };
      if (status === "NEEDS_REVISION") {
        const bTxt = openBlockers.length ? `⚠改${openBlockers.length}项` : "⚠整改";
        return { ...common, badgeText: bTxt, badgeStroke: "#fbbf24", badgeColor: "#fde68a", pillCls: "pill-amber", subLine: "常驻免换代 · 须整改", edgeLabel: "须修改重审", edgeKind: "external_pending" };
      }
      if (status === "ERROR") return { ...common, badgeText: "✗异常", badgeStroke: "#fb7185", badgeColor: "#fda4af", pillCls: "pill-rose", subLine: "常驻免换代 · 审异常", edgeLabel: "重审异常", edgeKind: "external_blocked" };
      if (status === "OPTIONAL") return { ...common, badgeText: "按需", badgeStroke: "#60a5fa", badgeColor: "#93c5fd", pillCls: "pill-blue", subLine: "常驻免换代 · 按需审", edgeLabel: "按需呼请", edgeKind: "external_pending" };
      return { ...common, badgeText: `${safeNum(perSlotStatus.approved_count, 0)}/${safeNum(perSlotStatus.required_count, 3)}待审`, badgeStroke: "#60a5fa", badgeColor: "#93c5fd", pillCls: "pill-blue", subLine: "常驻免换代 · 待全票", edgeLabel: "必过分片关", edgeKind: "external_pending" };
    }

    function renderRoleSVG(roleId, size = 38, tone = "teal") {
      const stroke = tone === "rose" ? "#fb7185" : tone === "amber" ? "#fbbf24" : tone === "blue" ? "#3b82f6" : tone === "cyan" ? "#22d3ee" : "#2dd4bf";
      const sub = tone === "rose" ? "#fda4af" : tone === "amber" ? "#fde68a" : tone === "blue" ? "#93c5fd" : "#67e8f9";
      return `<div class="avatar-ring" style="width:${size}px;height:${size}px;border-color:${stroke};"><svg viewBox="0 0 64 64" width="${size}" height="${size}" fill="none" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">${getRoleSVGPaths(roleId, stroke, sub)}</svg></div>`;
    }

    // 自上而下真实生态网络布局（极简守护层 → 独立可真70%换代科研主管 Gen-N → 同级防误杀子会话群）
    function computeGraph() {
      const nodes = [], edges = [], clusters = [], byId = {};
      const addNode = (n) => {
        const off = hasOwn(ui.nodeOffsets, n.id) ? ui.nodeOffsets[n.id] : { dx: 0, dy: 0 };
        n.x = n.baseX + off.dx; n.y = n.baseY + off.dy;
        nodes.push(n); byId[n.id] = n; return n;
      };
      const addEdge = (from, to, kind, label = "", animated = false, extra = null) => {
        if (!byId[from] || !byId[to] || from === to) return;
        edges.push({ id: `${from}__${to}__${kind}__${edges.length}`, from, to, kind, label, animated, ...(extra || {}) });
      };

      const rawAgents = asArr(STATE.agents).filter(a => a && typeof a === "object");
      const agents = getActiveStageAgents();
      const hiddenLegacyCnt = rawAgents.length - agents.length;
      const allExps = asArr(STATE.experiments).filter(e => e && typeof e === "object");
      const KILLED_EXP_SET = new Set(["KILLED_BY_REWIND", "KILLED_BRANCH", "TERMINATED", "ARCHIVED"]);
      const exps = allExps.filter(e => !KILLED_EXP_SET.has(e.status));
      const killedExps = allExps.filter(e => KILLED_EXP_SET.has(e.status));
      const activeExpIds = new Set(exps.map(e => asStr(e.exp_id).trim()).filter(Boolean));
      const scouts = agents.filter(a => a.role_id === "literature_scout");
      const hoAuds = agents.filter(a => a.role_id === "handoff_auditor");
      const archs = agents.filter(a => a.role_id === "archivist_scribe");
      const govRowW = (hoAuds.length + archs.length) * 198 + 360;
      const stageSpecialistOrder = [
        "survey_synthesizer", "baseline_inspector",
        "theory_architect", "idea_redteam_reviewer",
        "experiment_designer", "plan_fairness_auditor",
        "research_engineer", "code_auditor",
        "perf_kernel_engineer", "perf_equiv_auditor",
        "exp_runner", "experiment_auditor",
        "result_verifier", "paper_writer"
      ];
      const t2 = agents
        .filter(a => stageSpecialistOrder.includes(a.role_id) && (!asStr(a.experiment_id).trim() || !activeExpIds.has(asStr(a.experiment_id).trim())))
        .sort((a, b) => stageSpecialistOrder.indexOf(a.role_id) - stageSpecialistOrder.indexOf(b.role_id));
      const maxAudRow = exps.reduce((mx, exp) => {
        const expId = asStr(exp.exp_id).trim();
        if (!expId) return mx;
        const mems = agents.filter(a => asStr(a.experiment_id).trim() === expId);
        const audCnt = mems.filter(a => ["code_auditor", "perf_equiv_auditor", "experiment_auditor"].includes(a.role_id)).length;
        const engCnt = mems.filter(a => ["research_engineer", "perf_kernel_engineer", "exp_runner"].includes(a.role_id)).length;
        const verCnt = mems.filter(a => a.role_id === "result_verifier").length;
        return Math.max(mx, audCnt, engCnt, verCnt, 2);
      }, 2);
      const colW = Math.max(412, maxAudRow * 192 + 44), killedColW = 260, scoutStep = 205, t2Step = 225;
      const canvasW = Math.max(
        1504,
        Math.max(1, exps.length) * colW + 240,
        (ui.showKilledExps ? Math.max(1, killedExps.length) * killedColW + 240 : 0),
        scouts.length * scoutStep + 240,
        (t2.length + 1) * t2Step + 220,
        govRowW
      );
      const cx = canvasW / 2;

      const isRunning = (ag) => Boolean(ag && typeof ag === "object" && asStr(ag.live_state) === "running");
      const parseAgentEffort = (ag, fallback = "high") => {
        const rawM = asStr(ag?.model).toLowerCase();
        if (/\b(xhigh|extra[\s_-]*high)\b/.test(rawM)) return "xhigh";
        if (/\b(medium|med)\b/.test(rawM)) return "med";
        if (/\blow\b/.test(rawM)) return "low";
        if (/\bhigh\b/.test(rawM)) return "high";
        if (/\bmax\b/.test(rawM)) return "max";
        const te = asStr(ag?.thinking_effort).toLowerCase().trim();
        if (te) return te === "medium" ? "med" : te;
        return fallback;
      };
      const formatAgentModel = (ag) => {
        const raw = asStr(ag?.model).trim();
        if (!raw) return "未标模型";
        const lo = raw.toLowerCase();
        if (lo.includes("helium")) return "Gemini Helium";
        if (lo.includes("neon")) return "Gemini 4 Neon";
        if (lo.includes("carbon")) return "Gemini Carbon";
        if (lo.includes("hydrogen")) return "Gemini Hydrogen";
        if (lo.includes("flash_lite") || lo.includes("flash-lite")) return "Flash Lite";
        if (lo.includes("flash")) return "Gemini Flash";
        if (lo.includes("pro")) return "Gemini Pro";
        return raw.replace(/\s*\((xhigh|high|medium|low|max)\)\s*/ig, "").replace(/-(xhigh|high|medium|low|max)$/ig, "").trim() || raw;
      };
      const anyRunning = agents.some(isRunning);
      addNode({ id: "NODE_USER", kind: "user", role_id: "user_supreme", title: "最高权限用户（你）", effort: "", subtag: "主聊天框发令", r: 22, baseX: cx, baseY: 42, ctx: 0 });
      addNode({ id: "NODE_GUARDIAN", kind: "guardian", role_id: "router_guardian", title: "极简守护与换代外壳", effort: "", subtag: "同级平铺·防误杀", r: 22, baseX: cx, baseY: 158, ctx: 0 });
      addEdge("NODE_USER", "NODE_GUARDIAN", "command", "主聊天框直达", anyRunning);

      const extGate = getExternalGateMeta();
      const extCnt = extGate.totalCount;

      const chief = agents.find(a => a.role_id === "chief_director");
      const chiefNodeId = chief ? asStr(chief.agent_id) : "NODE_CHIEF_IDLE";
      const chiefY = 308;
      if (chief) {
        addNode({ id: asStr(chief.agent_id), kind: "agent", agent: chief, role_id: "chief_director", title: displayName(chief), effort: parseAgentEffort(chief, "xhigh"), subtag: formatAgentModel(chief), r: 30, baseX: cx, baseY: chiefY, ctx: safeNum(chief.context_pct, 0), ctx_used: safeNum(chief.context_used_tokens, 0), ctx_limit: safeLim(chief.context_limit_tokens), live_state: asStr(chief.live_state, "idle") });
        addEdge("NODE_GUARDIAN", asStr(chief.agent_id), "command", "70%可真换代", isRunning(chief));
      } else {
        addNode({ id: "NODE_CHIEF_IDLE", kind: "standby", role_id: "chief_director", title: STATE.global_frozen ? "科研主管（已冻结）" : "独立科研主管（待命）", effort: "xhigh", subtag: STATE.global_frozen ? "等待解冻重启" : "Gemini 4 Neon", r: 29, baseX: cx, baseY: chiefY, ctx: 0 });
        addEdge("NODE_GUARDIAN", "NODE_CHIEF_IDLE", "command", STATE.global_frozen ? "全局冻结" : "等待立项", false);
      }

      const allExtConsults = asArr(STATE.external_consults).filter(x => x && typeof x === "object");
      const extRunMap = (STATE.external_expert_running && typeof STATE.external_expert_running === "object") ? STATE.external_expert_running : {};
      const extBusY = 250;
      const extJunctionX = cx + 136;
      [1, 2, 3].forEach((slot) => {
        const slotRecs = allExtConsults.filter((c) => getExtSlot(c) === slot);
        const slotObj = (extGate.perSlot && typeof extGate.perSlot[String(slot)] === "object") ? extGate.perSlot[String(slot)] : null;
        const vis = mapExtSlotVisual(slotObj, slot);
        const isSlotRunning = Boolean(slotObj && (slotObj.status === "RUNNING" || slotObj.running));
        const isDiscRunning = isSlotRunning && asStr(slotObj?.running_mode || "").toUpperCase() === "DISCUSSION";
        const runInfo = (extRunMap[String(slot)] && typeof extRunMap[String(slot)] === "object") ? extRunMap[String(slot)] : null;
        const latestRec = slotRecs.length ? slotRecs[0] : null;
        const slotModel = asStr(isSlotRunning ? (runInfo?.model || STATE.external_expert_model || latestRec?.model) : (STATE.external_expert_model || runInfo?.model || latestRec?.model)) || "gpt-6.3-astra";
        const rawSlotEffort = asStr(isSlotRunning ? (runInfo?.effort || STATE.external_expert_effort || latestRec?.effort) : (STATE.external_expert_effort || runInfo?.effort || latestRec?.effort)).toLowerCase() || "high";
        const slotEffort = rawSlotEffort === "medium" ? "med" : rawSlotEffort;
        const slotMeta = {
          ...extGate,
          status: asStr(slotObj?.status || "PENDING").toUpperCase(),
          approved: Boolean(slotObj?.approved),
          badgeText: vis.badgeText,
          badgeStroke: vis.badgeStroke,
          badgeColor: vis.badgeColor,
          pillCls: vis.pillCls,
          subLine: vis.subLine,
          edgeLabel: isDiscRunning ? `槽#${slot}讨论中` : vis.edgeLabel,
          edgeKind: vis.edgeKind,
          running: isSlotRunning,
          shardScope: asStr(slotObj?.shard_scope || ""),
        };
        const nid = `NODE_EXTERNAL_CODEX_${slot}`;
        const nx = cx + 252 + (slot - 1) * 192;
        addNode({
          id: nid,
          kind: "external_expert",
          role_id: "external_expert",
          external_slot: slot,
          title: slotRecs.length ? `外援·Codex #${slot}(${slotRecs.length}次)` : `外援·Codex #${slot}`,
          effort: slotEffort,
          subtag: isSlotRunning ? (isDiscRunning ? `● 讨论·${slotModel}` : `● ${slotModel}`) : slotModel,
          extGate: slotMeta,
          r: 25,
          baseX: nx,
          baseY: chiefY,
          ctx: 0,
          dimmedTone: false
        });
        const chiefNode = byId[chiefNodeId];
        if (slot === 1) {
          addEdge(chiefNodeId, nid, vis.edgeKind, slotMeta.edgeLabel, isSlotRunning, {
            customPath: `M ${chiefNode.x + chiefNode.r + 5} ${chiefY} L ${nx - 34} ${chiefY}`,
            labelX: cx + 84,
            labelY: chiefY,
          });
        } else {
          addEdge(chiefNodeId, nid, vis.edgeKind, "", isSlotRunning, {
            customPath: `M ${extJunctionX} ${chiefY} L ${extJunctionX} ${extBusY} L ${nx} ${extBusY} L ${nx} ${chiefY - 36}`,
          });
        }
      });

      const roleCmdLabel = {
        survey_synthesizer: "阶段1·综述",
        baseline_inspector: "阶段1·原文纠察",
        theory_architect: "阶段2·Idea架构",
        idea_redteam_reviewer: "阶段2·理论红队",
        experiment_designer: "阶段3·方案设计",
        plan_fairness_auditor: "阶段3·公平预审",
        research_engineer: "阶段4·未挂组实现",
        code_auditor: "阶段4·未挂组代码审",
        perf_kernel_engineer: "阶段5·未挂组提速",
        perf_equiv_auditor: "阶段5·未挂组等价审",
        exp_runner: "阶段6·未挂组执行",
        experiment_auditor: "阶段6·未挂组公平审",
        result_verifier: "阶段7·统计验真",
        paper_writer: "阶段7·论文编纂"
      };
      const t2Span = t2.length <= 2 ? Math.min(235, canvasW * 0.23) : t2Step;
      const t2StartX = t2.length === 1 ? cx : (t2.length === 2 ? cx - t2Span : cx - ((t2.length - 1) * t2Span) / 2);
      t2.forEach((ag, i) => {
        const bx = t2.length === 1 ? cx : (t2.length === 2 ? (i === 0 ? cx - t2Span : cx + t2Span) : t2StartX + i * t2Span);
        const agId = asStr(ag.agent_id);
        addNode({ id: agId, kind: "agent", agent: ag, role_id: ag.role_id, title: displayName(ag), effort: parseAgentEffort(ag, "high"), subtag: formatAgentModel(ag), r: 24, baseX: bx, baseY: 450, ctx: safeNum(ag.context_pct, 0), ctx_used: safeNum(ag.context_used_tokens, 0), ctx_limit: safeLim(ag.context_limit_tokens), live_state: asStr(ag.live_state, "idle") });
        addEdge(chiefNodeId, agId, "command", hasOwn(roleCmdLabel, ag.role_id) ? roleCmdLabel[ag.role_id] : "专职调度", isRunning(ag));
      });
      const pairLinks = [
        ["survey_synthesizer", "baseline_inspector", "综述↔纠察"],
        ["theory_architect", "idea_redteam_reviewer", "理论↔红队"],
        ["experiment_designer", "plan_fairness_auditor", "方案↔预审"],
        ["research_engineer", "code_auditor", "实现↔代码审"],
        ["perf_kernel_engineer", "perf_equiv_auditor", "提速↔等价审"],
        ["exp_runner", "experiment_auditor", "执行↔公平审"],
        ["result_verifier", "paper_writer", "验真↔成文"]
      ];
      pairLinks.forEach(([rA, rB, lbl]) => {
        const aNode = t2.find(a => a.role_id === rA);
        const bNode = t2.find(a => a.role_id === rB);
        if (aNode && bNode) addEdge(aNode.agent_id, bNode.agent_id, "peer", lbl, false);
      });
      // Backward compatibility for legacy v10/v11 states mixing theory_architect + baseline_inspector
      const synAg = t2.find(a => a.role_id === "survey_synthesizer");
      const thAg = t2.find(a => a.role_id === "theory_architect");
      const bsAg = t2.find(a => a.role_id === "baseline_inspector");
      if (!synAg && thAg && bsAg) addEdge(thAg.agent_id, bsAg.agent_id, "peer", "综述↔纠察", false);

      const paperCnt = asArr(STATE.papers).length;
      if (bsAg || scouts.length || paperCnt) {
        const rightMostT2X = t2.length ? Math.max(...t2.map(a => byId[asStr(a.agent_id)]?.baseX ?? cx)) : cx + 180;
        const anchorX = Math.min(canvasW - 102, rightMostT2X + 210);
        addNode({ id: "NODE_PAPER_VAULT", kind: "papers", role_id: "paper_vault", title: `论文实证库(${paperCnt}篇)`, effort: "", subtag: "磁盘 SHA-256", r: 22, baseX: anchorX, baseY: 450, ctx: 0 });
        if (bsAg) addEdge("NODE_PAPER_VAULT", asStr(bsAg.agent_id), "paper", `实拉${paperCnt}篇`, isRunning(bsAg));
        else if (!t2.length && !scouts.length) addEdge(chiefNodeId, "NODE_PAPER_VAULT", "paper", `已沉淀${paperCnt}篇`, false);
      }

      if (scouts.length) {
        const startX = cx - ((scouts.length - 1) * scoutStep) / 2;
        scouts.forEach((sc, i) => {
          const scId = asStr(sc.agent_id);
          addNode({
            id: scId, kind: "agent", agent: sc, role_id: "literature_scout",
            title: displayName(sc), effort: parseAgentEffort(sc, "high"),
            subtag: formatAgentModel(sc),
            r: 22, baseX: startX + i * scoutStep, baseY: 594, ctx: safeNum(sc.context_pct, 0), ctx_used: safeNum(sc.context_used_tokens, 0), ctx_limit: safeLim(sc.context_limit_tokens), live_state: asStr(sc.live_state, "idle")
          });
          addEdge(chiefNodeId, scId, "command", asStr(sc.scope_tag || "专项深挖"), isRunning(sc));
          if (byId["NODE_PAPER_VAULT"]) addEdge("NODE_PAPER_VAULT", scId, "paper", "", false);
          if (synAg) addEdge(scId, asStr(synAg.agent_id), "peer", "", false);
          else if (thAg) addEdge(scId, asStr(thAg.agent_id), "peer", "", false);
        });
      }

      const expBaseY = scouts.length ? 752 : 600;
      let maxExpBottomY = scouts.length ? 688 : ((t2.length || paperCnt) ? 544 : 396);
      if (exps.length) {
        const startX = cx - (exps.length * colW) / 2 + colW / 2;
        exps.forEach((exp, ei) => {
          const ex = startX + ei * colW;
          const expId = asStr(exp.exp_id).trim();
          const mems = expId ? agents.filter(a => asStr(a.experiment_id).trim() === expId) : [];
          const engs = mems.filter(a => ["research_engineer", "perf_kernel_engineer", "exp_runner"].includes(a.role_id));
          const cAuds = mems.filter(a => a.role_id === "code_auditor" || a.role_id === "perf_equiv_auditor");
          const eAuds = mems.filter(a => a.role_id === "experiment_auditor");
          const vers = mems.filter(a => a.role_id === "result_verifier");
          const cH = vers.length ? 416 : 284;
          clusters.push({ exp_id: expId, name: asStr(exp.name || expId), status: asStr(exp.status), killed: false, x: ex - colW * 0.46, y: expBaseY - 40, w: colW * 0.92, h: cH });
          maxExpBottomY = Math.max(maxExpBottomY, expBaseY - 40 + cH);
          const spreadX = (center, idx, total, step = 192) => total <= 1 ? center : center + (idx - (total - 1) / 2) * step;
          engs.forEach((ag, idx) => {
            const agId = asStr(ag.agent_id);
            addNode({ id: agId, kind: "agent", agent: ag, role_id: ag.role_id, title: displayName(ag), effort: parseAgentEffort(ag, "high"), subtag: formatAgentModel(ag), r: 22, baseX: spreadX(ex, idx, engs.length), baseY: expBaseY + 14, ctx: safeNum(ag.context_pct, 0), ctx_used: safeNum(ag.context_used_tokens, 0), ctx_limit: safeLim(ag.context_limit_tokens), live_state: asStr(ag.live_state, "idle") });
            addEdge(chiefNodeId, agId, "command", expId, isRunning(ag));
          });
          const audY = engs.length ? expBaseY + 148 : expBaseY + 44;
          const audRow = [
            ...cAuds.map(ag => ({ ag, edgeLabel: ag.role_id === "perf_equiv_auditor" ? "等价/Roofline审" : "代码送审" })),
            ...eAuds.map(ag => ({ ag, edgeLabel: "公平送审" })),
          ];
          audRow.forEach(({ ag, edgeLabel }, idx) => {
            const agId = asStr(ag.agent_id);
            const ax = audRow.length === 1 ? ((ag.role_id === "code_auditor" || ag.role_id === "perf_equiv_auditor") ? ex - 96 : ex + 96) : spreadX(ex, idx, audRow.length, 192);
            addNode({ id: agId, kind: "agent", agent: ag, role_id: ag.role_id, title: displayName(ag), effort: parseAgentEffort(ag, "high"), subtag: formatAgentModel(ag), r: 22, baseX: ax, baseY: audY, ctx: safeNum(ag.context_pct, 0), ctx_used: safeNum(ag.context_used_tokens, 0), ctx_limit: safeLim(ag.context_limit_tokens), live_state: asStr(ag.live_state, "idle") });
            engs.forEach(en => addEdge(asStr(en.agent_id), agId, "audit", edgeLabel, isRunning(ag)));
          });
          vers.forEach((ag, idx) => {
            const agId = asStr(ag.agent_id);
            addNode({ id: agId, kind: "agent", agent: ag, role_id: ag.role_id, title: displayName(ag), effort: parseAgentEffort(ag, "high"), subtag: formatAgentModel(ag), r: 22, baseX: spreadX(ex, idx, vers.length), baseY: audY + 132, ctx: safeNum(ag.context_pct, 0), ctx_used: safeNum(ag.context_used_tokens, 0), ctx_limit: safeLim(ag.context_limit_tokens), live_state: asStr(ag.live_state, "idle") });
            addEdge(agId, chiefNodeId, "feedback", "验真回传", isRunning(ag));
          });
        });
      }

      // 展开态：将已探索/斩杀的历史实验分支以低饱和度灰阶虚线框呈现（体现真实探索轨迹，不喧宾夺主）
      if (killedExps.length && ui.showKilledExps) {
        const kBaseY = maxExpBottomY + 78;
        const kStartX = cx - (killedExps.length * killedColW) / 2 + killedColW / 2;
        const seenKilledIds = new Set();
        killedExps.forEach((kexp, ki) => {
          const kx = kStartX + ki * killedColW;
          const kH = 128;
          const kExpId = asStr(kexp.exp_id || `KILLED-${ki + 1}`);
          const baseKId = `NODE_KILLED_EXP_${kExpId}`;
          const knodeId = seenKilledIds.has(baseKId) ? `${baseKId}_${ki}` : baseKId;
          seenKilledIds.add(knodeId);
          clusters.push({
            exp_id: kExpId,
            name: asStr(kexp.name || kExpId),
            status: asStr(kexp.status),
            kill_reason: asStr(kexp.kill_reason),
            killed: true,
            x: kx - killedColW * 0.45,
            y: kBaseY - 34,
            w: killedColW * 0.9,
            h: kH
          });
          addNode({
            id: knodeId,
            kind: "killed_exp",
            role_id: "killed_branch",
            title: `${kExpId} · 已斩杀`,
            effort: "",
            subtag: asStr(kexp.idea_id || kexp.name || "点击看尸检").slice(0, 12),
            r: 20,
            baseX: kx,
            baseY: kBaseY + 18,
            ctx: 0,
            dimmedTone: true
          });
          addEdge(chiefNodeId, knodeId, "killed", "曾探索·已证伪", false);
        });
        maxExpBottomY = kBaseY - 34 + 128;
      }

      const bottomY = maxExpBottomY + 114;
      const hoAud = hoAuds[0];
      const arch = archs[0];
      const hoStep = 192;
      const hoHalfSpan = ((Math.max(1, hoAuds.length) - 1) * hoStep) / 2;
      const archHalfSpan = ((Math.max(1, archs.length) - 1) * hoStep) / 2;
      const govGap = (hoAuds.length > 1 || archs.length > 1) ? 168 : 190;
      const hoX = (hoAuds.length > 1 || archs.length > 1)
        ? Math.max(120 + hoHalfSpan, cx - govGap / 2 - 88 - hoHalfSpan)
        : Math.max(250, cx - 190);
      const archX = (hoAuds.length > 1 || archs.length > 1)
        ? Math.min(canvasW - 120 - archHalfSpan, cx + govGap / 2 + 88 + archHalfSpan)
        : Math.min(canvasW - 150, cx + 190);
      const killedCnt = asArr(STATE.killed_ideas).length;
      const archCnt = asArr(STATE.archived_agents).length + hiddenLegacyCnt;
      const showGovRow = Boolean(chief || hoAuds.length || archs.length || archCnt || killedCnt || killedExps.length);
      let hoLinkNodeId = "";
      let archLinkNodeId = "";
      if (hoAuds.length) {
        if (hoAuds.length > 1) {
          clusters.push({ exp_id: `交接审核并行池`, name: `${hoAuds.length}席`, status: "POOL", killed: false, x: hoX - hoHalfSpan - 102, y: bottomY - 46, w: hoHalfSpan * 2 + 204, h: 152 });
        }
        hoAuds.forEach((h, i) => {
          const hid = asStr(h.agent_id);
          if (i === hoAuds.length - 1) hoLinkNodeId = hid;
          const bx = hoAuds.length === 1 ? hoX : hoX + (i - (hoAuds.length - 1) / 2) * hoStep;
          addNode({ id: hid, kind: "agent", agent: h, role_id: "handoff_auditor", title: displayName(h), effort: parseAgentEffort(h, "high"), subtag: formatAgentModel(h), r: 24, baseX: bx, baseY: bottomY, ctx: safeNum(h.context_pct, 0), ctx_used: safeNum(h.context_used_tokens, 0), ctx_limit: safeLim(h.context_limit_tokens), live_state: asStr(h.live_state, "idle") });
        });
      } else if (showGovRow) {
        hoLinkNodeId = "NODE_HANDOFF_STANDBY";
        addNode({ id: hoLinkNodeId, kind: "standby_gov", role_id: "handoff_auditor", title: "工作交接审核员", effort: "high", subtag: "常备3席·70%10闸", r: 23, baseX: hoX, baseY: bottomY, ctx: 0, dimmedTone: true });
      }
      if (archs.length) {
        if (archs.length > 1) {
          clusters.push({ exp_id: `沉淀编纂并行池`, name: `${archs.length}席`, status: "POOL", killed: false, x: archX - archHalfSpan - 102, y: bottomY - 46, w: archHalfSpan * 2 + 204, h: 152 });
        }
        archs.forEach((ar, i) => {
          const aid = asStr(ar.agent_id);
          if (i === 0) archLinkNodeId = aid;
          const bx = archs.length === 1 ? archX : archX + (i - (archs.length - 1) / 2) * hoStep;
          addNode({ id: aid, kind: "agent", agent: ar, role_id: "archivist_scribe", title: displayName(ar), effort: parseAgentEffort(ar, "high"), subtag: formatAgentModel(ar), r: 23, baseX: bx, baseY: bottomY, ctx: safeNum(ar.context_pct, 0), ctx_used: safeNum(ar.context_used_tokens, 0), ctx_limit: safeLim(ar.context_limit_tokens), live_state: asStr(ar.live_state, "idle") });
        });
      } else if (showGovRow) {
        archLinkNodeId = "NODE_ARCHIVIST_STANDBY";
        addNode({ id: archLinkNodeId, kind: "standby_gov", role_id: "archivist_scribe", title: "学术档案与沉淀编纂员", effort: "high", subtag: "常备3席·封存尸检", r: 22, baseX: archX, baseY: bottomY, ctx: 0, dimmedTone: true });
      }
      if (hoLinkNodeId && archLinkNodeId) {
        const hn = byId[hoLinkNodeId], an = byId[archLinkNodeId];
        addEdge(hoLinkNodeId, archLinkNodeId, (hoAud && arch) ? "archive" : "killed", "10闸过审→沉淀", false, {
          customPath: `M ${hn.x + hn.r + 5} ${bottomY} L ${an.x - an.r - 9} ${bottomY}`,
          labelX: (hn.x + an.x) / 2,
          labelY: bottomY,
        });
      }
      const hasVault = showGovRow;
      const vaultY = bottomY + 174;
      const vaultBusY = bottomY + 124;
      if (hasVault) {
        const vSub = killedCnt ? `归档+斩杀${killedCnt}案` : (killedExps.length ? `归档+${killedExps.length}已探索分支` : (hiddenLegacyCnt ? `含${hiddenLegacyCnt}旧阶段历史` : "人生轨迹+总结"));
        addNode({ id: "NODE_VAULT", kind: "vault", role_id: "vault_node", title: `沉淀库(${archCnt}位)`, effort: "", subtag: vSub, r: 22, baseX: archX, baseY: vaultY, ctx: 0 });
        if (archs.length > 1) {
          archs.forEach((ar, i) => {
            const arn = byId[asStr(ar.agent_id)];
            const isTrunk = i === Math.floor(archs.length / 2);
            const p = isTrunk
              ? (arn.x === archX
                ? `M ${arn.x} ${bottomY + 106} L ${archX} ${vaultY - 30}`
                : `M ${arn.x} ${bottomY + 106} L ${arn.x} ${vaultBusY} L ${archX} ${vaultBusY} L ${archX} ${vaultY - 30}`)
              : `M ${arn.x} ${bottomY + 106} L ${arn.x} ${vaultBusY} L ${archX} ${vaultBusY}`;
            addEdge(asStr(ar.agent_id), "NODE_VAULT", "archive", isTrunk ? "封存归档" : "", false, {
              customPath: p,
              labelX: archX,
              labelY: vaultBusY,
              noMarker: !isTrunk,
            });
          });
        } else if (archs.length === 1) {
          addEdge(asStr(archs[0].agent_id), "NODE_VAULT", "archive", "封存归档", false);
        } else if (archLinkNodeId) addEdge(archLinkNodeId, "NODE_VAULT", "killed", "封存归档", false);
        else if (hoLinkNodeId) addEdge(hoLinkNodeId, "NODE_VAULT", hoAud ? "archive" : "killed", "封存归档", false);
        if (killedExps.length && !ui.showKilledExps) {
          const kIdsPreview = killedExps.slice(0, 2).map(e => asStr(e.exp_id)).filter(Boolean).join("·") || "历史";
          addNode({
            id: "NODE_KILLED_EXPLORED",
            kind: "killed_exp_group",
            role_id: "killed_branch",
            title: `已探索斩杀(${killedExps.length})`,
            effort: "",
            subtag: `${kIdsPreview} · 展开`,
            r: 20,
            baseX: hoX,
            baseY: vaultY,
            ctx: 0,
            dimmedTone: true
          });
          addEdge("NODE_KILLED_EXPLORED", "NODE_VAULT", "killed", "灰阶探索轨迹", false);
        } else if (killedExps.length && ui.showKilledExps) {
          nodes.filter(n => n.kind === "killed_exp").forEach(kn => addEdge(kn.id, "NODE_VAULT", "killed", "尸检沉淀", false));
        }
      }

      return { nodes, edges, clusters, byId, width: canvasW, height: hasVault ? vaultY + 94 : bottomY + 114 };
    }

    function buildNetworkSVG() {
      const g = computeGraph();
      const styles = {
        command: { stroke: "#14b8a6", opacity: 0.72, width: 1.8, dash: "", marker: "arrow-teal" },
        audit:   { stroke: "#22d3ee", opacity: 0.76, width: 1.7, dash: "", marker: "arrow-cyan" },
        paper:   { stroke: "#34d399", opacity: 0.85, width: 1.8, dash: "", marker: "arrow-emerald" },
        external:{ stroke: "#3b82f6", opacity: 0.92, width: 2.0, dash: "", marker: "arrow-blue" },
        external_pending:{ stroke: "#60a5fa", opacity: 0.84, width: 1.8, dash: "5 3", marker: "arrow-blue" },
        external_blocked:{ stroke: "#3b82f6", opacity: 0.92, width: 2.0, dash: "4 3", marker: "arrow-blue" },
        peer:    { stroke: "#38bdf8", opacity: 0.44, width: 1.4, dash: "4 4", marker: "" },
        archive: { stroke: "#34d399", opacity: 0.56, width: 1.5, dash: "4 3", marker: "arrow-emerald" },
        feedback:{ stroke: "#34d399", opacity: 0.5,  width: 1.4, dash: "5 4", marker: "arrow-emerald" },
        killed:  { stroke: "#64748b", opacity: 0.48, width: 1.3, dash: "3 4", marker: "" }
      };
      const edgeTextW = (s) => Math.ceil([...String(s || "")].reduce((acc, ch) => acc + (ch.charCodeAt(0) > 127 ? 12.4 : 7.2), 0) + 18);
      const visEdges = ui.netOnlyAlerts ? g.edges.filter(e => ["command", "audit", "external", "external_pending", "external_blocked"].includes(e.kind)) : g.edges;
      const edgeMarkup = visEdges.map(e => {
        const a = g.byId[e.from], b = g.byId[e.to], st = hasOwn(styles, e.kind) ? styles[e.kind] : styles.command;
        if (!a || !b) return "";
        const dx = b.x - a.x, dy = b.y - a.y, dist = Math.hypot(dx, dy) || 1;
        const sx = a.x + (dx / dist) * (a.r + 5), sy = a.y + (dy / dist) * (a.r + 5);
        const ex = b.x - (dx / dist) * (b.r + 9), ey = b.y - (dy / dist) * (b.r + 9);
        const midY = (sy + ey) / 2;
        const d = e.customPath || (Math.abs(dy) < 28 ? `M ${sx} ${sy} Q ${(sx + ex) / 2} ${(sy + ey) / 2 - 24}, ${ex} ${ey}` : `M ${sx} ${sy} C ${sx} ${midY}, ${ex} ${midY}, ${ex} ${ey}`);
        const lx = e.labelX != null ? e.labelX : (sx + ex) / 2;
        const ly = e.labelY != null ? e.labelY : (Math.abs(dy) < 28 ? (sy + ey) / 2 - 14 : midY);
        const lw = e.label ? edgeTextW(e.label) : 0;
        const markerAttr = (!e.noMarker && st.marker) ? `marker-end="url(#${st.marker})"` : "";
        return `<g class="net-edge ${e.animated && !STATE.global_frozen ? "edge-flow" : ""}" data-edge-from="${esc(e.from)}" data-edge-to="${esc(e.to)}"><path d="${d}" fill="none" stroke="${st.stroke}" stroke-width="${st.width}" opacity="${st.opacity}" ${st.dash && !e.animated ? `stroke-dasharray="${st.dash}"` : ""} ${markerAttr}/>${e.label ? `<rect x="${lx - lw / 2}" y="${ly - 9}" width="${lw}" height="18" rx="9" fill="#050b10" stroke="${st.stroke}" stroke-opacity="0.45" stroke-width="1"/><text x="${lx}" y="${ly + 4}" text-anchor="middle" fill="${st.stroke}" font-size="12" font-weight="500">${esc(e.label)}</text>` : ""}</g>`;
      }).join("");

      const nodeMarkup = g.nodes.map(n => {
        const agSt = asStr(n.agent?.status);
        const isHandoffLock = ["HANDOFF_REQUIRED", "HANDOFF_PREPARING", "HANDOFF_AUDITING", "HANDOFF_REVISION"].includes(agSt);
        const isDimmedKilled = Boolean(n.dimmedTone);
        const isDanger = !isDimmedKilled && ((n.ctx || 0) >= 70 || isHandoffLock || n.live_state === "killed" || n.live_state === "errored");
        const isWarn = !isDimmedKilled && !isDanger && ((n.ctx || 0) >= 60 || n.live_state === "stopped" || agSt === "PAUSED_BY_USER");
        const isRun = n.kind === "agent" && n.live_state === "running";
        const isChief = n.role_id === "chief_director";
        const isExt = n.kind === "external_expert";
        const extMeta = isExt ? (n.extGate || getExternalGateMeta()) : null;
        const ringCol = isDimmedKilled ? "#64748b" : isExt ? "#3b82f6" : isDanger ? "#fb7185" : isWarn ? "#fbbf24" : (isChief || isRun) ? "#22d3ee" : n.kind === "papers" ? "#34d399" : n.kind === "user" ? "#67e8f9" : "#2dd4bf";
        const subCol = isDimmedKilled ? "#94a3b8" : isExt ? "#93c5fd" : isDanger ? "#fda4af" : isWarn ? "#fde68a" : "#67e8f9";
        const ctxPct = Math.max(0, Math.min(100, safeNum(n.ctx, 0)));
        const circ = 2 * Math.PI * (n.r + 4), dashOff = circ * (1 - ctxPct / 100);
        const a70 = (-90 + 252) * Math.PI / 180;
        const m1x = Math.cos(a70) * (n.r + 1), m1y = Math.sin(a70) * (n.r + 1), m2x = Math.cos(a70) * (n.r + 8), m2y = Math.sin(a70) * (n.r + 8);
        const sc = (n.r * 1.48) / 64;
        const effBg = isExt ? "rgba(59,130,246,0.24)" : n.effort === "xhigh" ? "rgba(34,211,238,0.28)" : "rgba(45,212,191,0.12)";
        const effCol = isExt ? "#93c5fd" : n.effort === "xhigh" ? "#67e8f9" : "#5eead4";
        const baseSub = n.subtag || "";
        const nodeSub = n.kind === "agent"
          ? (isRun ? `● ${baseSub}` : (n.live_state === "stopped" ? `⏸ ${baseSub}` : (agSt === "PAUSED_BY_USER" ? `⏸ ${baseSub}` : (isHandoffLock ? `⚠ ${baseSub}` : baseSub))))
          : baseSub;
        const isAgentCtx = n.kind === "agent";
        const tokLabel = isAgentCtx ? `${fmtTok(n.ctx_used)} / ${fmtTok(n.ctx_limit || 512000)} tok` : (isExt ? extMeta.subLine : "");
        const cardH = (isAgentCtx || isExt) ? 59 : (n.effort ? 44 : 38);
        const cardStroke = isDimmedKilled ? "rgba(148,163,184,0.3)" : isExt ? "rgba(59,130,246,0.62)" : (isChief || isRun) ? "rgba(34,211,238,0.55)" : "rgba(45,212,191,0.24)";
        const extBadgeW = isExt ? Math.max(56, Math.ceil([...extMeta.badgeText].reduce((acc, ch) => acc + (ch.charCodeAt(0) > 127 ? 11.4 : 6.6), 0) + 16)) : 56;
        const badgeHtml = isAgentCtx
          ? `<rect data-ctx-badge="${esc(n.id)}" x="${n.r - 12}" y="${-n.r - 8}" width="40" height="17" rx="8.5" fill="#040a0f" stroke="${ringCol}" stroke-width="1.2"/><text data-ctx-pct="${esc(n.id)}" x="${n.r + 8}" y="${-n.r + 4}" text-anchor="middle" fill="${ringCol}" font-size="12" font-family="ui-monospace,monospace" font-weight="700">${Math.round(ctxPct)}%</text>`
          : (isExt ? `<rect x="${n.r + 8 - extBadgeW / 2}" y="${-n.r - 8}" width="${extBadgeW}" height="17" rx="8.5" fill="#040a0f" stroke="${extMeta.badgeStroke}" stroke-width="1.2"/><text x="${n.r + 8}" y="${-n.r + 4}" text-anchor="middle" fill="${extMeta.badgeColor}" font-size="11" font-weight="700">${esc(extMeta.badgeText)}</text>` : "");
        const line3Color = isExt ? (extMeta.approved && extMeta.status === "APPROVED" ? "#6ee7b7" : ["BLOCKED", "ERROR", "ARBITRATION"].includes(extMeta.status) ? "#fda4af" : ["NEEDS_REVISION", "STALE"].includes(extMeta.status) ? "#fde68a" : "#60a5fa") : ringCol;
        return `
          <g class="net-node" data-net-node="${esc(n.id)}" data-node-kind="${esc(n.kind)}" transform="translate(${n.x}, ${n.y})" ${isDimmedKilled ? 'opacity="0.62"' : ""}>
            ${(isChief || isRun || isExt) ? `<circle r="${n.r + 10}" fill="${ringCol}" opacity="${isRun ? "0.18" : isExt ? "0.14" : "0.1"}"/>` : ""}
            <circle r="${n.r + 4}" fill="none" stroke="${isExt ? "rgba(96,165,250,0.42)" : "rgba(127,160,173,0.2)"}" stroke-width="3.2" ${isDimmedKilled || (isExt && !extMeta.approved) ? 'stroke-dasharray="4 3"' : ""}/>
            ${isAgentCtx ? `<circle data-ctx-ring="${esc(n.id)}" data-ctx-circ="${circ.toFixed(3)}" style="transition:stroke-dashoffset 0.55s ease,stroke 0.35s ease" r="${n.r + 4}" fill="none" stroke="${ringCol}" stroke-width="3.4" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${dashOff.toFixed(1)}" stroke-linecap="round" transform="rotate(-90)"/><line x1="${m1x.toFixed(1)}" y1="${m1y.toFixed(1)}" x2="${m2x.toFixed(1)}" y2="${m2y.toFixed(1)}" stroke="#fb7185" stroke-width="2.2" stroke-linecap="round"/>` : ""}
            <circle r="${n.r}" fill="#050c13" stroke="${ringCol}" stroke-width="${isChief || isRun || isExt ? 2.2 : 1.5}" ${isDimmedKilled ? 'stroke-dasharray="3 3"' : ""}/>
            <g transform="translate(${(-32 * sc).toFixed(1)}, ${(-32 * sc).toFixed(1)}) scale(${sc.toFixed(3)})" fill="none" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">${getRoleSVGPaths(n.role_id, ringCol, subCol)}</g>
            ${(isRun || (isExt && extMeta.running)) ? `<circle cx="${-n.r + 3}" cy="${-n.r + 3}" r="5" fill="#22d3ee"><animate attributeName="opacity" values="1;0.25;1" dur="1.1s" repeatCount="indefinite"/></circle>` : ""}
            ${badgeHtml}
            <rect x="-88" y="${n.r + 9}" width="176" height="${cardH}" rx="8" fill="rgba(6,12,18,0.95)" stroke="${cardStroke}" stroke-width="1"/>
            <text x="0" y="${n.r + 25}" text-anchor="middle" fill="${isDimmedKilled ? "#94a3b8" : isExt ? "#dbeafe" : "#e8f6f8"}" font-size="12" font-weight="600" ${n.kind === "killed_exp" ? 'text-decoration="line-through"' : ""}>${esc(clipVisual(n.title, 22))}</text>
            ${n.effort ? `<rect x="-83" y="${n.r + 31}" width="44" height="17" rx="8.5" fill="${effBg}" stroke="${ringCol}" stroke-opacity="0.4" stroke-width="1"/><text x="-61" y="${n.r + 43}" text-anchor="middle" fill="${effCol}" font-size="11.5" font-family="ui-monospace,monospace" font-weight="700">${esc(n.effort)}</text><text ${isAgentCtx ? `data-ctx-sub="${esc(n.id)}" data-ctx-sub-default="${esc(clipVisual(nodeSub, 17))}" data-ctx-sub-color="${esc(isRun ? "#67e8f9" : isExt ? "#93c5fd" : (baseSub.includes("Helium") ? "#5eead4" : "#8fb3c0"))}"` : ""} x="24" y="${n.r + 43}" text-anchor="middle" fill="${isRun ? "#67e8f9" : isExt ? "#93c5fd" : (baseSub.includes("Helium") ? "#5eead4" : "#8fb3c0")}" font-size="11.5" font-family="ui-monospace,monospace">${esc(clipVisual(nodeSub, 17))}</text>` : `<text x="0" y="${n.r + 41}" text-anchor="middle" fill="${isDimmedKilled ? "#64748b" : "#8fb3c0"}" font-size="12">${esc(clipVisual(nodeSub, 23))}</text>`}
            ${(isAgentCtx || isExt) ? `<text ${isAgentCtx ? `data-ctx-tok="${esc(n.id)}"` : ""} x="0" y="${n.r + 61}" text-anchor="middle" fill="${line3Color}" font-size="12" font-family="ui-monospace,monospace" font-weight="600">${esc(tokLabel)}</text>` : ""}
          </g>`;
      }).join("");

      const sw = Math.round(g.width * ui.netZoom), sh = Math.round(g.height * ui.netZoom);
      return `
        <svg id="ecosystem-svg" viewBox="0 0 ${g.width} ${g.height}" width="${sw}" height="${sh}" class="block mx-auto">
          <defs>
            <marker id="arrow-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#14b8a6"/></marker>
            <marker id="arrow-cyan" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#22d3ee"/></marker>
            <marker id="arrow-emerald" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#34d399"/></marker>
            <marker id="arrow-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#3b82f6"/></marker>
            <marker id="arrow-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#fbbf24"/></marker>
          </defs>
          ${g.clusters.map(c => {
            const cname = asStr(c.name || c.exp_id);
            const cexpId = asStr(c.exp_id);
            const rawLbl = c.killed ? `🪦 ${cexpId} · ${cname.slice(0, 10)}` : `${cexpId} · ${cname.slice(0, 14)}`;
            const maxBadgeW = Math.max(40, c.w - 20);
            const maxCols = Math.max(6, Math.floor((maxBadgeW - 22) / 7.2));
            const lbl = clipVisual(rawLbl, maxCols);
            const badgeW = Math.max(40, Math.min(maxBadgeW, edgeTextW(lbl)));
            return `<g opacity="${c.killed ? "0.58" : "1"}"><rect x="${c.x}" y="${c.y}" width="${c.w}" height="${c.h}" rx="18" fill="${c.killed ? "rgba(100,116,139,0.06)" : "rgba(13,148,136,0.06)"}" stroke="${c.killed ? "rgba(148,163,184,0.36)" : "rgba(34,211,238,0.4)"}" stroke-width="1.3" stroke-dasharray="6 4"/><rect x="${c.x + 12}" y="${c.y - 12}" width="${badgeW}" height="22" rx="11" fill="#050e15" stroke="${c.killed ? "rgba(148,163,184,0.45)" : "rgba(34,211,238,0.5)"}" stroke-width="1"/><text x="${c.x + 21}" y="${c.y + 3}" fill="${c.killed ? "#94a3b8" : "#22d3ee"}" font-size="12" font-weight="600" ${c.killed ? 'text-decoration="line-through"' : ""}>${esc(lbl)}</text></g>`;
          }).join("")}
          ${edgeMarkup}
          ${nodeMarkup}
        </svg>`;
    }

