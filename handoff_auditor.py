"""
心泉科研生态系统 — 工作交接审核员核心规则引擎 (`XQ-Handoff-Strict-v1`)。

极严 10 闸 100 分制 + 6 项红线一票否决（Zero-Mercy Handoff Rubric）：
  G1 (15分, 红线): 事实 / 存疑 / 假设 三分法零混同
  G2 (15分, 红线): 精确证据溯源（零孤立数字、禁用模糊词）
  G3 (12分, 红线): 已知坑与失败/作废记录完整披露
  G4 (12分, 红线): 精确断点与可冷启动首条原子动作
  G5 (10分, 红线): 不变量与项目红线核对表完整
  G6 (10分, 红线): 信息无损率（对照旧代原始未闭环 BLOCKER / 任务零遗漏）
  G7 ( 8分, 重要): 跨智能体接口与待办承诺对齐
  G8 ( 6分, 重要): 量化指标显式标注样本量/seed/口径
  G9 ( 6分, 重要): 人生轨迹 Chronological Trace 完整性
  G10( 6分, 重要): 人生总结 Life Summary 反思与忠告深度

放行条件（缺一不可）：
  1. auditor_id != outgoing_agent_id（严禁自审！）
  2. G1..G6 全部 PASS（零红线失守）
  3. 总分 >= 90 / 100
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from models import (
    AgentInstance,
    HandoffAuditResult,
    HandoffGateScore,
    HandoffPackage,
    Verdict,
)

# 严禁在交接文档中出现的模糊/粉饰/含糊表达及禁用旧术语
VAGUE_TERMS_BLACKLIST: tuple[str, ...] = (
    "效果不错",
    "大致对齐",
    "基本没问题",
    "应该可以",
    "似乎有效",
    "看起来还行",
    "差不多",
    "略好一点",
    "可能有效",
    "后续再看",
    "自行摸索",
    "待定再说",
    "表现良好",
    "大概率没问题",
    "looks good",
    "probably fine",
    "roughly similar",
    "\u7a20\u5bc6",  # 禁用非 MoE 旧称谓，统一用“常规全参模型”或“非 MoE 主干”
)

# 精确溯源模式（支持中英文/Windows反斜杠路径、文件后缀、行号、checkpoint/log/audit/kill/rewind/exp/idea/sha256/arXiv，加严格边界防 EVAL1/WHO-1/OVERKILL-1 误放行）
PROVENANCE_PATTERN = re.compile(
    r"(?:[^\s\"'<>|*?.]\.(?:py|sh|md|json|jsonl|pt|gz|safetensors|log|db|pdf|txt|csv)(?![A-Za-z0-9_])"
    r"|(?<![A-Za-z0-9_])(?:#L\d+|L\d+|line\s*\d+|opt\d+|seed=\d+|avg@\d+)(?![A-Za-z0-9_])"
    r"|(?<![A-Za-z0-9_-])(?:AUD-[A-Z0-9-]+|LOG-\d+|HO-[A-Z0-9-]+|TASK-[A-Z0-9-]+|PAPER-[A-Z0-9-]+"
    r"|CP-\d+|KILL-[A-Z0-9-]+|REWIND-[A-Z0-9-]+|EXP-[A-Z0-9-]+|IDEA-\d+"
    r"|POSTMORTEM_[A-Za-z0-9_-]+|sha256[:=][0-9a-f]{8,}|arXiv:\d{4}\.\d{4,5}(?:v\d+)?)(?![A-Za-z0-9_-]))",
    re.IGNORECASE,
)

# 量化口径模式（样本量/seed/显存/步数/百分比/token/吞吐，严加词边界防 "case"/"research"/"time"/"stdlib"/"0x100" 与裸 "%" 误匹配放行！）
PROTOCOL_QUANT_PATTERN = re.compile(
    r"(?:\b(?:seed=\d+|avg@\d+|n=\d+|N=\d+|64K|16K|GiB|eps=|lr=|FKL|RKL|TIM|std|SE|tokens?|tok/s|bpw)\b"
    r"|(?<!\d)\d+\s*(?:题|步|轮|篇)"
    r"|(?<!\d)\d+(?:\.\d+)?\s*%"
    r"|(?<![0-9A-Za-z_])(?:[1-9]\d*(?:\.\d+)?|0\.\d+)(?:×|x(?![A-Za-z0-9_])))",
    re.IGNORECASE,
)

_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad]")


def _as_seq(val) -> list:
    return list(val) if isinstance(val, (list, tuple)) else []


def _contains_exact_id(token: str, blob: str) -> bool:
    """精确标识边界匹配：杜绝 'AUD-1' 被 'AUD-10'、'TASK-1' 被 'TASK-12' 子串碰撞误放行。"""
    tok = str(token or "").strip()
    if not tok:
        return True
    pat = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(tok) + r"(?![A-Za-z0-9_-])")
    return bool(pat.search(blob))


def _flatten_strings(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_flatten_strings(v))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out.extend(_flatten_strings(v))
    return out


def _detect_vague_terms(pkg: HandoffPackage) -> list[str]:
    ls = pkg.life_summary
    traj_parts: list[str] = []
    for ev in _as_seq(pkg.life_trajectory_snapshot):
        if isinstance(ev, dict):
            traj_parts.extend(_flatten_strings(ev))
        elif ev is not None:
            for attr in ("phase", "summary", "detail"):
                traj_parts.append(str(getattr(ev, attr, "") or ""))
    blob_parts = (
        _flatten_strings(_as_seq(pkg.verified_facts))
        + _flatten_strings(_as_seq(pkg.disputed_or_unverified))
        + _flatten_strings(_as_seq(pkg.open_hypotheses))
        + _flatten_strings(_as_seq(pkg.known_pitfalls_and_failures))
        + _flatten_strings(pkg.exact_resume_breakpoint if isinstance(pkg.exact_resume_breakpoint, dict) else {})
        + _flatten_strings(_as_seq(pkg.redline_checklist))
        + _flatten_strings(_as_seq(pkg.inter_agent_commitments))
        + _flatten_strings(_as_seq(pkg.unresolved_blockers))
        + traj_parts
        + _flatten_strings(ls.get("core_contributions", []) if isinstance(ls, dict) else (getattr(ls, "core_contributions", []) if ls is not None else []))
        + _flatten_strings(ls.get("defects_intercepted", []) if isinstance(ls, dict) else (getattr(ls, "defects_intercepted", []) if ls is not None else []))
        + _flatten_strings(ls.get("mistakes_and_reflections", []) if isinstance(ls, dict) else (getattr(ls, "mistakes_and_reflections", []) if ls is not None else []))
        + _flatten_strings(ls.get("advice_to_successor", []) if isinstance(ls, dict) else (getattr(ls, "advice_to_successor", []) if ls is not None else []))
    )
    full_text = _INVISIBLE_CHARS_RE.sub("", unicodedata.normalize("NFKC", "\n".join(blob_parts)))
    full_norm = " ".join(full_text.lower().split())
    return [term for term in VAGUE_TERMS_BLACKLIST if " ".join(term.lower().split()) in full_norm]


def audit_handoff_package(
    pkg: HandoffPackage,
    outgoing: AgentInstance,
    auditor: AgentInstance,
    expected_unresolved_blockers: Iterable[str] = (),
    review_round: int = 1,
) -> HandoffAuditResult:
    """执行极严 10 闸交接审计，返回结构化评分与打回/放行结论。"""
    if isinstance(review_round, bool) or not isinstance(review_round, int) or review_round < 1:
        raise ValueError(f"INVALID_REVIEW_ROUND: review_round 必须为 >= 1 的整数（当前 {review_round!r}）！")
    if str(auditor.agent_id or "").strip() == str(outgoing.agent_id or "").strip():
        raise ValueError(
            f"ZERO_SELF_AUDIT_VIOLATION: Agent {outgoing.agent_id} cannot audit its own handoff!"
        )

    verified_facts = _as_seq(pkg.verified_facts)
    disputed_items = _as_seq(pkg.disputed_or_unverified)
    open_hyps = _as_seq(pkg.open_hypotheses)
    pitfalls = _as_seq(pkg.known_pitfalls_and_failures)
    redlines = _as_seq(pkg.redline_checklist)
    commitments = _as_seq(pkg.inter_agent_commitments)
    unres_blockers = _as_seq(pkg.unresolved_blockers)
    out_tasks = _as_seq(outgoing.tasks)

    gates: list[HandoffGateScore] = []
    fatal_failures: list[str] = []
    revisions: list[str] = []

    vague_terms = _detect_vague_terms(pkg)

    # G1 (15分, 红线): 事实 / 存疑 / 假设 三分法零混同
    g1_issues: list[str] = []
    if len(verified_facts) == 0:
        g1_issues.append("缺少【已实测验证事实】条目（不得为空）")
    if len(disputed_items) == 0:
        g1_issues.append("缺少【存疑/未验真风险项】独立分栏（科研交接严禁零风险粉饰）")
    if len(open_hyps) == 0:
        g1_issues.append("缺少【尚未验证假设与证伪计划】独立分栏")
    # 检查已验证事实/存疑/假设不得为空条目或混入未经证实措辞
    for idx, f in enumerate(verified_facts, 1):
        claim = str((f.get("claim") if isinstance(f, dict) else f) or "").strip()
        claim_norm = "".join(_INVISIBLE_CHARS_RE.sub("", unicodedata.normalize("NFKC", claim)).lower().split())
        if not claim:
            g1_issues.append(f"已验证事实#{idx}正文(claim)为空")
        elif any(w in claim_norm for w in ("猜测", "推测", "未验证", "单seed稳赢", "绝对超越")):
            g1_issues.append(f"已验证事实中混入推测/夸大措辞：{claim[:40]}")
    for idx, d in enumerate(disputed_items, 1):
        item_s = str((d.get("item") if isinstance(d, dict) else d) or "").strip()
        if not item_s:
            g1_issues.append(f"存疑/未验真风险项#{idx}内容(item)为空")
    for idx, h in enumerate(open_hyps, 1):
        hyp_s = str((h.get("hypothesis") if isinstance(h, dict) else h) or "").strip()
        if not hyp_s:
            g1_issues.append(f"尚未验证假设#{idx}内容(hypothesis)为空")
    g1_pass = len(g1_issues) == 0
    g1_score = 15 if g1_pass else max(0, 15 - 6 * len(g1_issues))
    gates.append(HandoffGateScore(
        gate_id="G1", gate_name="事实/存疑/假设三分法零混同", weight=15,
        is_fatal_redline=True, passed=g1_pass, score=g1_score,
        findings="三分法清晰，无事实与假设混同。" if g1_pass else "；".join(g1_issues),
    ))
    if not g1_pass:
        fatal_failures.append("G1: 事实/存疑/假设三分法不达标")
        revisions.extend([f"[G1红线] {x}" for x in g1_issues])

    # G2 (15分, 红线): 证据溯源精确性（零孤立数字、零模糊词）
    g2_issues: list[str] = []
    if vague_terms:
        g2_issues.append(f"命中禁用模糊/禁止词：{', '.join(vague_terms)}")
    missing_prov = 0
    for idx, f in enumerate(verified_facts, 1):
        ev = str((f.get("evidence") if isinstance(f, dict) else "") or "").strip()
        if not ev or not PROVENANCE_PATTERN.search(ev):
            missing_prov += 1
            g2_issues.append(f"事实#{idx}缺少精确溯源（需含文件/行号/日志/Checkpoint/ID）")
    for idx, d in enumerate(disputed_items, 1):
        ev = str((d.get("evidence") if isinstance(d, dict) else "") or "").strip()
        if not ev or not PROVENANCE_PATTERN.search(ev):
            missing_prov += 1
            g2_issues.append(f"存疑项#{idx}缺少精确证据溯源")
    g2_pass = len(g2_issues) == 0
    g2_score = 15 if g2_pass else max(0, 15 - 5 * len(g2_issues))
    gates.append(HandoffGateScore(
        gate_id="G2", gate_name="证据溯源精确性与零模糊词", weight=15,
        is_fatal_redline=True, passed=g2_pass, score=g2_score,
        findings="全部事实与存疑项均附带精确文件/行号/ID溯源，零禁用模糊词。" if g2_pass else "；".join(g2_issues),
    ))
    if not g2_pass:
        fatal_failures.append("G2: 存在无溯源声明或模糊措辞")
        revisions.extend([f"[G2红线] {x}" for x in g2_issues])

    # G3 (12分, 红线): 已知坑与失败/作废记录完整披露
    g3_issues: list[str] = []
    if len(pitfalls) == 0:
        g3_issues.append("未披露任何已知坑、作废记录或禁忌事项（至少需列出当前已知风险与禁止动作）")
    else:
        for idx, p in enumerate(pitfalls, 1):
            p_dict = p if isinstance(p, dict) else {}
            if not str(p_dict.get("pitfall") or "").strip() or not str(p_dict.get("prohibition") or "").strip():
                g3_issues.append(f"坑记录#{idx}缺少明确问题陈述或禁止措施(prohibition)")
            ev_p = str(p_dict.get("evidence") or "").strip()
            if not ev_p or not PROVENANCE_PATTERN.search(ev_p):
                g3_issues.append(f"坑记录#{idx}缺少精确证据溯源")
    g3_pass = len(g3_issues) == 0
    g3_score = 12 if g3_pass else max(0, 12 - 5 * len(g3_issues))
    gates.append(HandoffGateScore(
        gate_id="G3", gate_name="已知坑与失败记录完整披露", weight=12,
        is_fatal_redline=True, passed=g3_pass, score=g3_score,
        findings="已完整披露失败教训、禁忌动作与精确溯源。" if g3_pass else "；".join(g3_issues),
    ))
    if not g3_pass:
        fatal_failures.append("G3: 已知坑/失败披露不完整")
        revisions.extend([f"[G3红线] {x}" for x in g3_issues])

    # G4 (12分, 红线): 精确断点与可冷启动下一步
    bp = pkg.exact_resume_breakpoint if isinstance(pkg.exact_resume_breakpoint, dict) else {}
    g4_issues: list[str] = []
    for k, label in (
        ("current_state", "当前精确状态"),
        ("first_atomic_action", "继任者第1条原子可执行动作"),
        ("precheck_gate", "执行前硬性校验闸门"),
        ("blockers", "当前阻塞点说明"),
    ):
        val = str(bp.get(k) or "").strip()
        if len(val) < 10:
            g4_issues.append(f"断点字段【{label}({k})】过短或缺失（需 >=10 字且具体可执行）")
    g4_pass = len(g4_issues) == 0
    g4_score = 12 if g4_pass else max(0, 12 - 4 * len(g4_issues))
    gates.append(HandoffGateScore(
        gate_id="G4", gate_name="精确断点与冷启动可执行性", weight=12,
        is_fatal_redline=True, passed=g4_pass, score=g4_score,
        findings="断点精确、前置闸门清晰，继任者可直接冷启动。" if g4_pass else "；".join(g4_issues),
    ))
    if not g4_pass:
        fatal_failures.append("G4: 断点不可冷启动")
        revisions.extend([f"[G4红线] {x}" for x in g4_issues])

    # G5 (10分, 红线): 不变量与红线核对表
    g5_issues: list[str] = []
    if len(redlines) < 3:
        g5_issues.append("红线核对表少于 3 条，未覆盖核心科研与运维约束")
    for idx, r in enumerate(redlines, 1):
        r_dict = r if isinstance(r, dict) else {}
        if not str(r_dict.get("redline") or "").strip() or not str(r_dict.get("status") or "").strip():
            g5_issues.append(f"红线项#{idx}缺少条文或核验状态")
    g5_pass = len(g5_issues) == 0
    g5_score = 10 if g5_pass else max(0, 10 - 4 * len(g5_issues))
    gates.append(HandoffGateScore(
        gate_id="G5", gate_name="不变量与项目红线核对表", weight=10,
        is_fatal_redline=True, passed=g5_pass, score=g5_score,
        findings=f"已逐条核验 {len(redlines)} 项硬红线。" if g5_pass else "；".join(g5_issues),
    ))
    if not g5_pass:
        fatal_failures.append("G5: 红线核对表缺失")
        revisions.extend([f"[G5红线] {x}" for x in g5_issues])

    # G6 (10分, 红线): 信息无损率（对照原始未闭环 BLOCKER 与活跃任务）
    g6_issues: list[str] = []
    expected_set = {str(b).strip() for b in (expected_unresolved_blockers or ()) if b is not None and str(b).strip()}
    declared_blob = "\n".join(
        _flatten_strings(unres_blockers)
        + _flatten_strings(bp.get("blockers") or "")
        + _flatten_strings(pitfalls)
    )
    missing_blockers = [b for b in sorted(expected_set) if not _contains_exact_id(b, declared_blob)]
    if missing_blockers:
        g6_issues.append(f"遗漏未闭环高危项：{'; '.join(missing_blockers)}")
    active_task_ids = [
        str((t.get("task_id") if isinstance(t, dict) else getattr(t, "task_id", "")) or "").strip()
        for t in out_tasks
        if t is not None and str((t.get("status") if isinstance(t, dict) else getattr(t, "status", "")) or "") in ("IN_PROGRESS", "BLOCKED_AUDIT", "QUEUED")
    ]
    active_task_ids = [tid for tid in active_task_ids if tid]
    all_handoff_text = "\n".join(_flatten_strings({
        "bp": bp,
        "commit": commitments,
        "blockers": unres_blockers,
        "facts": verified_facts,
    }))
    missing_tasks = [tid for tid in active_task_ids if not _contains_exact_id(tid, all_handoff_text)]
    if missing_tasks:
        g6_issues.append(f"未交代进行中/受阻任务去向：{', '.join(missing_tasks)}")
    g6_pass = len(g6_issues) == 0
    g6_score = 10 if g6_pass else max(0, 10 - 5 * len(g6_issues))
    gates.append(HandoffGateScore(
        gate_id="G6", gate_name="信息无损率（对照原始任务与未闭环项）", weight=10,
        is_fatal_redline=True, passed=g6_pass, score=g6_score,
        findings="全部未闭环 BLOCKER 与在途任务 100% 映射无遗漏。" if g6_pass else "；".join(g6_issues),
    ))
    if not g6_pass:
        fatal_failures.append("G6: 存在未闭环项或任务漏交接")
        revisions.extend([f"[G6红线] {x}" for x in g6_issues])

    # G7 (8分, 重要): 跨智能体接口与待办承诺对齐
    g7_issues: list[str] = []
    if len(commitments) == 0:
        g7_issues.append("未写明与其他智能体的在途接口、等待审核单或交付承诺")
    else:
        for idx, c in enumerate(commitments, 1):
            c_dict = c if isinstance(c, dict) else {}
            if not str(c_dict.get("peer") or "").strip() or not str(c_dict.get("item") or "").strip() or not str(c_dict.get("status") or "").strip():
                g7_issues.append(f"跨角色接口#{idx}缺少对端/事项/状态")
    g7_pass = len(g7_issues) == 0
    g7_score = 8 if g7_pass else max(0, 8 - 4 * len(g7_issues))
    gates.append(HandoffGateScore(
        gate_id="G7", gate_name="跨智能体接口与待办承诺对齐", weight=8,
        is_fatal_redline=False, passed=g7_pass, score=g7_score,
        findings=f"已对齐 {len(commitments)} 项跨角色协作接口。" if g7_pass else "；".join(g7_issues),
    ))
    if not g7_pass:
        revisions.extend([f"[G7] {x}" for x in g7_issues])

    # G8 (6分, 重要): 量化指标显式标注样本量/seed/口径
    g8_issues: list[str] = []
    for idx, f in enumerate(verified_facts, 1):
        f_dict = f if isinstance(f, dict) else {}
        proto = str(f_dict.get("protocol") or "").strip()
        claim_s = str(f_dict.get("claim") or "")
        if not proto or not PROTOCOL_QUANT_PATTERN.search(proto + " " + claim_s):
            g8_issues.append(f"事实#{idx}未显式标注评测/复现口径（如 seed/样本量/显存/步数/参数）")
    g8_pass = len(g8_issues) == 0
    g8_score = 6 if g8_pass else max(0, 6 - 3 * len(g8_issues))
    gates.append(HandoffGateScore(
        gate_id="G8", gate_name="量化指标口径显式标注", weight=6,
        is_fatal_redline=False, passed=g8_pass, score=g8_score,
        findings="所有量化事实均已显式标注实验/统计口径。" if g8_pass else "；".join(g8_issues),
    ))
    if not g8_pass:
        revisions.extend([f"[G8] {x}" for x in g8_issues])

    # G9 (6分, 重要): 人生轨迹 Chronological Trace 完整性
    g9_issues: list[str] = []
    traj = _as_seq(pkg.life_trajectory_snapshot)
    if len(traj) < 3:
        g9_issues.append("人生轨迹事件少于 3 条，无法还原完整工作演化脉络")
    else:
        for ev in traj:
            if ev is None:
                g9_issues.append("人生轨迹中存在空条目(None)")
                break
            ts = ev.get("timestamp") if isinstance(ev, dict) else getattr(ev, "timestamp", "")
            sm = ev.get("summary") if isinstance(ev, dict) else getattr(ev, "summary", "")
            dt = ev.get("detail") if isinstance(ev, dict) else getattr(ev, "detail", "")
            if not str(ts or "").strip() or not str(sm or "").strip() or len(str(dt or "").strip()) < 8:
                g9_issues.append("人生轨迹中存在缺时间戳或描述含糊的条目")
                break
    g9_pass = len(g9_issues) == 0
    g9_score = 6 if g9_pass else max(0, 6 - 3 * len(g9_issues))
    gates.append(HandoffGateScore(
        gate_id="G9", gate_name="人生轨迹（Life Trajectory）完整性", weight=6,
        is_fatal_redline=False, passed=g9_pass, score=g9_score,
        findings=f"共沉淀 {len(traj)} 条时间戳完整的人生轨迹。" if g9_pass else "；".join(g9_issues),
    ))
    if not g9_pass:
        revisions.extend([f"[G9] {x}" for x in g9_issues])

    # G10 (6分, 重要): 人生总结 Life Summary 反思与忠告深度
    ls = pkg.life_summary
    g10_issues: list[str] = []
    cc_valid = [s for s in _flatten_strings(ls.get("core_contributions", []) if isinstance(ls, dict) else (getattr(ls, "core_contributions", []) if ls is not None else [])) if s.strip()]
    mr_valid = [s for s in _flatten_strings(ls.get("mistakes_and_reflections", []) if isinstance(ls, dict) else (getattr(ls, "mistakes_and_reflections", []) if ls is not None else [])) if s.strip()]
    ad_valid = [s for s in _flatten_strings(ls.get("advice_to_successor", []) if isinstance(ls, dict) else (getattr(ls, "advice_to_successor", []) if ls is not None else [])) if s.strip()]
    if len(cc_valid) < 1:
        g10_issues.append("人生总结缺少核心贡献清单")
    if len(mr_valid) < 1:
        g10_issues.append("人生总结缺少踩坑/误判反思（严禁只写功劳不写反思）")
    if len(ad_valid) < 2:
        g10_issues.append("给下一代同型智能体的避坑忠告少于 2 条")
    g10_pass = len(g10_issues) == 0
    g10_score = 6 if g10_pass else max(0, 6 - 2 * len(g10_issues))
    gates.append(HandoffGateScore(
        gate_id="G10", gate_name="人生总结（Life Summary）反思深度", weight=6,
        is_fatal_redline=False, passed=g10_pass, score=g10_score,
        findings="人生总结包含具体贡献、教训反思与可执行继任忠告。" if g10_pass else "；".join(g10_issues),
    ))
    if not g10_pass:
        revisions.extend([f"[G10] {x}" for x in g10_issues])

    total_score = sum(g.score for g in gates)
    passed_all = (len(fatal_failures) == 0) and (total_score >= 90)
    verdict = Verdict.PASS if passed_all else Verdict.REJECT
    if not passed_all and total_score < 90 and len(fatal_failures) == 0:
        revisions.append(f"[总分未达标] 当前 {total_score}/100 < 90 分严审放行线，必须补齐扣分项后重审。")

    return HandoffAuditResult(
        review_round=review_round,
        auditor_id=auditor.agent_id,
        auditor_label=auditor.display_name,
        verdict=verdict,
        total_score=total_score,
        fatal_failures=fatal_failures,
        gate_scores=gates,
        vague_terms_detected=vague_terms,
        required_revisions=revisions,
    )
