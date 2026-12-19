"""
心泉科研生态系统 — Antigravity 原生全真多会话运行时账本与实时大屏渲染引擎。

核心原则：
1. 100% 真实会话驱动：所有智能体均为真实的 Antigravity 主会话 / 后台 Subagent 会话，
   零假前端聊天机器人、零外部 API Key 弹窗、零凭空编造指标。
2. 真实 Transcript 采收：直接解析 Antigravity 后台子会话的 transcript.jsonl，提取
   真实工具调用序列、真实上下文占用估计（70% 强制换代预警）与真实输入输出。
3. 实时可视化大屏同步：每次真实会话动作后调用 render_dashboard()，将真实 state.json
   原子渲染为侧边栏黑底蓝绿自上而下生态网络图（点击任意节点直看真实输入输出与
   conversation:// 会话编号）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(os.environ.get("XINQUAN_BASE_DIR") or Path(__file__).resolve().parent)
RUNTIME_DIR = BASE_DIR / "runtime_state"
STATE_FILE = RUNTIME_DIR / "state.json"
CHECKPOINTS_DIR = RUNTIME_DIR / "checkpoints"
PAPER_VAULT_DIR = RUNTIME_DIR / "paper_vault"
VAULT_DIR = RUNTIME_DIR / "vault"
DELIVERABLES_DIR = RUNTIME_DIR / "deliverables"
WORKSPACE_MIRROR_HTML = BASE_DIR / "web" / "index.html"


def set_base_dir(base_dir: Path | str) -> Path:
    """动态切换运行时根目录（多工作区运行或单元测试隔离使用，绝不污染其他目录）。"""
    global BASE_DIR, RUNTIME_DIR, STATE_FILE, CHECKPOINTS_DIR, PAPER_VAULT_DIR, VAULT_DIR, DELIVERABLES_DIR, WORKSPACE_MIRROR_HTML
    BASE_DIR = Path(base_dir).resolve()
    RUNTIME_DIR = BASE_DIR / "runtime_state"
    STATE_FILE = RUNTIME_DIR / "state.json"
    CHECKPOINTS_DIR = RUNTIME_DIR / "checkpoints"
    PAPER_VAULT_DIR = RUNTIME_DIR / "paper_vault"
    VAULT_DIR = RUNTIME_DIR / "vault"
    DELIVERABLES_DIR = RUNTIME_DIR / "deliverables"
    WORKSPACE_MIRROR_HTML = BASE_DIR / "web" / "index.html"
    return BASE_DIR


def resolve_artifact_html_path(
    state: Optional[dict[str, Any]] = None,
    artifact_html_path: Optional[Path | str] = None,
) -> Path:
    """动态解析当前 Antigravity 会话的侧边栏大屏 HTML 制品路径（零写死会话 ID，跨会话即插即用）。"""
    if artifact_html_path is not None:
        return Path(artifact_html_path)
    env_html = os.environ.get("XINQUAN_ARTIFACT_HTML", "").strip()
    if env_html:
        return Path(env_html)
    env_dir = os.environ.get("XINQUAN_ARTIFACT_DIR", "").strip()
    if env_dir:
        return Path(env_dir) / "xinquan_research_ecosystem.html"
    if state:
        st_dir = str(state.get("artifact_dir") or "").strip()
        if st_dir:
            return Path(st_dir) / "xinquan_research_ecosystem.html"
        conv_id = str(state.get("router_conversation_id") or state.get("chief_conversation_id") or "").strip()
        if conv_id:
            candidate_dir = Path.home() / ".gemini" / "jetski" / "brain" / conv_id
            if candidate_dir.is_dir():
                return candidate_dir / "xinquan_research_ecosystem.html"
    return WORKSPACE_MIRROR_HTML


DEFAULT_ARTIFACT_HTML = resolve_artifact_html_path()

STAGE_ORDER = ["SURVEY", "IDEA_DESIGN", "EXP_PLAN", "EXP_EXECUTION", "VERIFY_CONCLUDE"]
STAGE_INDEX = {
    "IDLE": 0,
    "SURVEY": 1,
    "IDEA_DESIGN": 2,
    "EXP_PLAN": 3,
    "EXP_EXECUTION": 4,
    "VERIFY_CONCLUDE": 5,
}
PRE_EXECUTION_STAGES = {"IDLE", "SURVEY", "IDEA_DESIGN", "EXP_PLAN"}

# 跨阶段全局治理角色（仅指挥、交接审核、档案沉淀；绝不越权承担具体阶段的科研执行任务）
GOVERNANCE_ROLES = {"chief_director", "handoff_auditor", "archivist_scribe"}

# 五阶段严格专职子 Agent 隔离表：每个专业角色仅归属唯一阶段，严禁跨阶段混用！
STAGE_DEDICATED_ROLES: dict[str, tuple[str, ...]] = {
    "IDLE": (),
    "SURVEY": ("literature_scout", "survey_synthesizer", "baseline_inspector"),
    "IDEA_DESIGN": ("theory_architect", "idea_redteam_reviewer"),
    "EXP_PLAN": ("experiment_designer", "plan_fairness_auditor"),
    "EXP_EXECUTION": ("research_engineer", "code_auditor", "experiment_auditor"),
    "VERIFY_CONCLUDE": ("result_verifier", "paper_writer"),
}

STAGE_ALLOWED_ROLES: dict[str, set[str]] = {
    st: (set(roles) | GOVERNANCE_ROLES) for st, roles in STAGE_DEDICATED_ROLES.items()
}

EXECUTION_ONLY_ROLES = set(STAGE_DEDICATED_ROLES["EXP_EXECUTION"]) | {"experiment_operator"}

ROLE_OWNER_STAGE: dict[str, str] = {
    **{r: "ALL_STAGES" for r in GOVERNANCE_ROLES},
    **{r: st for st, roles in STAGE_DEDICATED_ROLES.items() for r in roles},
}

ROLE_META = {
    # ── 跨阶段全局治理（ALL_STAGES，3 角色）──
    "chief_director": {
        "role_name": "科研主管",
        "subagent_type": "xq_chief_session",
        "owner_stage": "ALL_STAGES",
        "stage_label": "全阶段主控",
        "tag": "唯一独立主管 · 可70%真换代",
        "effort": "xhigh",
        "mission": "同级平铺架构下的唯一独立科研主管子会话：专注科研战略决策、五阶段门控、失败斩杀回退决策与下属调度令起草；满 70% 经 10 闸 6 红线换代 Gen-(N+1)，回收旧代绝不误杀在岗科研下属。",
    },
    "handoff_auditor": {
        "role_name": "工作交接审核员",
        "subagent_type": "xq_handoff_auditor",
        "owner_stage": "ALL_STAGES",
        "stage_label": "全阶段治理",
        "tag": "70% 10闸守门 · high",
        "effort": "high",
        "mission": "任意真实会话上下文触达 70% 时按 10 闸 6 红线极严打分审查交接文档与人生总结（严禁自审），不达标坚决打回重写。",
    },
    "archivist_scribe": {
        "role_name": "学术档案与沉淀编纂员",
        "subagent_type": "xq_archivist_scribe",
        "owner_stage": "ALL_STAGES",
        "stage_label": "全阶段治理",
        "tag": "沉淀与斩杀档案 · high",
        "effort": "high",
        "mission": "封存退役智能体人生轨迹与人生总结入沉淀库，并在实验触发 Kill Gate 斩杀 Idea 回退阶段时编纂不可篡改的《斩杀尸检报告》防止失忆重踩旧坑。",
    },
    # ── 阶段 1 · SURVEY（文献与基线调研，3 专职角色）──
    "literature_scout": {
        "role_name": "专项文献调研员",
        "subagent_type": "xq_literature_scout",
        "owner_stage": "SURVEY",
        "stage_label": "阶段1专属",
        "tag": "前沿检索 · high",
        "effort": "high",
        "mission": "仅限阶段 1 (SURVEY)：按细分赛道实时检索最新 arXiv 与顶会论文、拉取原文 PDF 并核验同行评审接收状态，萃取精确模型规模、精度差距与实测硬件加速比。",
    },
    "survey_synthesizer": {
        "role_name": "前沿综述综合员",
        "subagent_type": "xq_survey_synthesizer",
        "owner_stage": "SURVEY",
        "stage_label": "阶段1专属",
        "tag": "量化综述 · high",
        "effort": "high",
        "mission": "仅限阶段 1 (SURVEY)：整合多名专项文献调研员与文献基线纠察员落盘的实证文件，输出区分已接收/预印本的横向量化对比、技术谱系与科学空白（绝不越界写阶段 2 Idea 或阶段 3 实验方案）。",
    },
    "baseline_inspector": {
        "role_name": "文献与基线纠察员",
        "subagent_type": "xq_baseline_inspector",
        "owner_stage": "SURVEY",
        "stage_label": "阶段1专属",
        "tag": "原文验真防幻觉 · high",
        "effort": "high",
        "mission": "仅限阶段 1 (SURVEY)：反幻觉与接收状态一票否决守门人，强制拉取论文 PDF 落盘校验 64 位 SHA-256 与两阶段同行评审接收状态，拦截过旧基线与预印本混充。",
    },
    # ── 阶段 2 · IDEA_DESIGN（Idea 与理论假设，2 专职角色）──
    "theory_architect": {
        "role_name": "理论与 Idea 架构师",
        "subagent_type": "xq_theory_architect",
        "owner_stage": "IDEA_DESIGN",
        "stage_label": "阶段2专属",
        "tag": "理论创新与证明 · high",
        "effort": "high",
        "mission": "仅限阶段 2 (IDEA_DESIGN)：基于冻结已接收白名单与既有斩杀尸检避坑清单，提出原创可证伪 Idea、严谨数学定理证明、硬件可行性界与硬证伪 Kill Criteria（绝不兼职阶段 1 综述或阶段 3 实验方案）。",
    },
    "idea_redteam_reviewer": {
        "role_name": "Idea 理论红队审稿人",
        "subagent_type": "xq_idea_redteam_reviewer",
        "owner_stage": "IDEA_DESIGN",
        "stage_label": "阶段2专属",
        "tag": "理论反例与防撞车 · high",
        "effort": "high",
        "mission": "仅限阶段 2 (IDEA_DESIGN)：以顶会审稿人零信任标准对候选 Idea 执行独立 Python 数值反例攻防、数学边界验算、顶会撞车查重与 Kill Gate 严苛度审查，持有 VETO_BLOCKER 一票否决权。",
    },
    # ── 阶段 3 · EXP_PLAN（实验方案与公平性预审，2 专职角色）──
    "experiment_designer": {
        "role_name": "实验方案设计师",
        "subagent_type": "xq_experiment_designer",
        "owner_stage": "EXP_PLAN",
        "stage_label": "阶段3专属",
        "tag": "算力排期与实验矩阵 · high",
        "effort": "high",
        "mission": "仅限阶段 3 (EXP_PLAN)：锚定本地实测真实硬件家底（ISA/VRAM/带宽/磁盘/预算），设计分层实验矩阵、快验里程碑（如 M0.5 Fast-Track）、单变量对照与多 seed 统计功效协议（严禁输出阶段 4 可运行源码）。",
    },
    "plan_fairness_auditor": {
        "role_name": "实验方案公平性预审官",
        "subagent_type": "xq_plan_fairness_auditor",
        "owner_stage": "EXP_PLAN",
        "stage_label": "阶段3专属",
        "tag": "方案公平与算力复算 · high",
        "effort": "high",
        "mission": "仅限阶段 3 (EXP_PLAN)：零信任独立编写只读 Python 脚本复算 VRAM/FLOPs/MFU/卡时/磁盘/Roofline 与统计功效，严查稻草人基线、隐性偏袒与阶段 3 零源码边界，持有 VETO_BLOCKER 一票否决权。",
    },
    # ── 阶段 4 · EXP_EXECUTION（实验子网代码严审与执行，3 专职角色，强制绑定 experiment_id）──
    "research_engineer": {
        "role_name": "算法实现工程师",
        "subagent_type": "xq_research_engineer",
        "owner_stage": "EXP_EXECUTION",
        "stage_label": "阶段4专属",
        "tag": "实验实现与探针 · high",
        "effort": "high",
        "mission": "仅限阶段 4 (EXP_EXECUTION) 按实验组动态拉起：实现受控算法代码、2 步健康探针与真机实验执行，逐条闭环代码审核与执行公平审核否决项。",
    },
    "code_auditor": {
        "role_name": "代码审核员",
        "subagent_type": "xq_code_auditor",
        "owner_stage": "EXP_EXECUTION",
        "stage_label": "阶段4专属",
        "tag": "实验专属代码闸 · high",
        "effort": "high",
        "mission": "仅限阶段 4 (EXP_EXECUTION) 随每组实验 1 对 1 动态拉起：逐行核查算法代码、数值精度、缩放地板与数据零泄漏，拥有一票否决权。",
    },
    "experiment_auditor": {
        "role_name": "执行公平审核员",
        "subagent_type": "xq_experiment_auditor",
        "owner_stage": "EXP_EXECUTION",
        "stage_label": "阶段4专属",
        "tag": "实验专属执行闸 · high",
        "effort": "high",
        "mission": "仅限阶段 4 (EXP_EXECUTION) 随每组实验 1 对 1 动态拉起：审核实际运行配置 diff、单变量控制、评测公平性并实时监测 Kill Criteria（一旦触发立即呈报斩杀回退），拥有一票否决权。",
    },
    # ── 阶段 5 · VERIFY_CONCLUDE（统计验真、消融与结题，2 专职角色）──
    "result_verifier": {
        "role_name": "统计与结果验真员",
        "subagent_type": "xq_result_verifier",
        "owner_stage": "VERIFY_CONCLUDE",
        "stage_label": "阶段5专属",
        "tag": "原始日志统计验真 · high",
        "effort": "high",
        "mission": "仅限阶段 5 (VERIFY_CONCLUDE)：从原始逐条 JSONL/训练日志独立重算多 seed 均值/方差/置信区间与显著性检验，终判是否触发 Kill Criteria 并拦截假阳性，拥有一票否决权。",
    },
    "paper_writer": {
        "role_name": "顶会论文与实验报告编纂员",
        "subagent_type": "xq_paper_writer",
        "owner_stage": "VERIFY_CONCLUDE",
        "stage_label": "阶段5专属",
        "tag": "论文与结题编纂 · high",
        "effort": "high",
        "mission": "仅限阶段 5 (VERIFY_CONCLUDE)：严格基于统计与结果验真员 PASS 的原始数据与已接收文献白名单撰写顶会级论文/实验结题报告，严禁夸大与无出处数字。",
    },
}


def now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def mk_id(prefix: str) -> str:
    raw = f"{prefix}-{datetime.now(timezone.utc).timestamp()}-{os.urandom(4).hex()}"
    return f"{prefix}-{hashlib.sha1(raw.encode()).hexdigest()[:6].upper()}"


def ensure_dirs() -> None:
    for d in (RUNTIME_DIR, CHECKPOINTS_DIR, PAPER_VAULT_DIR, VAULT_DIR, DELIVERABLES_DIR):
        d.mkdir(parents=True, exist_ok=True)


def normalize_path(uri_or_path: str) -> Optional[Path]:
    if not uri_or_path:
        return None
    s = str(uri_or_path).strip()
    for prefix in ("devbox://", "file://"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    p = Path(s)
    return p if p.exists() else None


def harvest_transcript(transcript_uri: str, context_limit_tokens: int = 128000) -> dict[str, Any]:
    """
    真实解析 Antigravity 后台子会话的 transcript.jsonl，提取：
    - 实际文件字节数、估算 token 消耗与 70% 上下文水位；
    - 真实调用过的工具列表与摘要；
    - 关键文本摘录（便于大屏检查真实工作轨迹）。
    """
    p = normalize_path(transcript_uri)
    if p is None or not p.is_file():
        return {
            "found": False,
            "path": str(transcript_uri or ""),
            "bytes": 0,
            "lines": 0,
            "estimated_tokens": 0,
            "context_pct": 0.0,
            "tool_calls": [],
            "excerpt_lines": [],
        }

    total_bytes = p.stat().st_size
    lines_count = 0
    total_chars = 0
    tool_calls: list[dict[str, str]] = []
    excerpt_lines: list[str] = []

    try:
        with p.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                lines_count += 1
                total_chars += len(line)
                line_s = line.strip()
                if not line_s:
                    continue
                try:
                    obj = json.loads(line_s)
                except Exception:
                    continue

                # 兼容 Antigravity transcript.jsonl 常见结构
                ts = str(obj.get("timestamp") or obj.get("created_at") or "")[:19]
                blob = json.dumps(obj, ensure_ascii=False)

                # 提取工具调用名与摘要
                for key in ("tool_name", "toolName", "name", "function_name"):
                    val = obj.get(key)
                    if isinstance(val, str) and val and val not in ("user", "model", "assistant", "system"):
                        summary = str(obj.get("toolSummary") or obj.get("toolAction") or obj.get("summary") or "")[:100]
                        tool_calls.append({"tool": val, "summary": summary, "timestamp": ts})
                        break
                else:
                    # 递归查 nested tool call
                    for m in re.finditer(r'"(?:tool_name|toolName|functionCall|name)"\s*:\s*"([a-zA-Z0-9_:-]{3,40})"', blob):
                        tname = m.group(1)
                        if tname in (
                            "run_command", "view_file", "write_to_file", "replace_file_content",
                            "google_search", "google:browse", "invoke_subagent", "send_message",
                            "manage_subagents", "define_subagent", "find_by_name", "grep_search",
                        ):
                            tool_calls.append({"tool": tname, "summary": "", "timestamp": ts})
                            if len(tool_calls) >= 40:
                                break

                # 收集简洁可读行摘录
                role = obj.get("role") or obj.get("type") or obj.get("kind") or ""
                text = obj.get("text") or obj.get("content") or obj.get("message") or ""
                if isinstance(text, str) and text.strip():
                    excerpt_lines.append(f"[{role or 'event'}] {text.strip()[:220]}")
                elif len(excerpt_lines) < 12:
                    excerpt_lines.append(blob[:220])
    except Exception:
        pass

    # 估算上下文 token（中文/JSON 混合按约 3.2 字符 ≈ 1 token 保守估算，避免低估 70% 红线）
    est_tokens = max(600, int(total_chars / 3.2))
    pct = round(min(100.0, (est_tokens / max(1, context_limit_tokens)) * 100.0), 1)

    # 去重连续相同工具名保留最多 25 条
    dedup_tools: list[dict[str, str]] = []
    for tc in tool_calls:
        if len(dedup_tools) >= 25:
            break
        dedup_tools.append(tc)

    return {
        "found": True,
        "path": str(p),
        "bytes": total_bytes,
        "lines": lines_count,
        "estimated_tokens": est_tokens,
        "context_pct": pct,
        "tool_calls": dedup_tools,
        "excerpt_lines": excerpt_lines[-14:],
    }


def create_empty_state(
    project_name: str = "心泉科研空间（待立项）",
    default_model: str = "Gemini 4 Neon",
    chief_conversation_id: str = "",
    router_conversation_id: str = "",
    artifact_dir: str = "",
) -> dict[str, Any]:
    ensure_dirs()
    state: dict[str, Any] = {
        "version": "v12_strict_stage_isolated_with_rewind",
        "engine_mode": "ANTIGRAVITY_SIBLING_POOL_GUARDIAN",
        "project_id": mk_id("PROJ"),
        "project_name": project_name,
        "default_model": default_model,
        "research_stage": "IDLE",
        "research_iteration": 1,
        "global_frozen": False,
        "freeze_reason": "",
        "stage_gate": None,
        "goal": None,
        "artifact_dir": artifact_dir,
        "router_conversation_id": router_conversation_id or chief_conversation_id,
        "chief_conversation_id": chief_conversation_id,
        "active_chief_agent_id": "",
        "active_chief_conversation_id": "",
        "chief_generation": 0,
        "agents": [],
        "experiments": [],
        "papers": [],
        "audits": [],
        "handoffs": [],
        "archived_agents": [],
        "killed_ideas": [],
        "stage_rewinds": [],
        "chief_chat": [],
        "logs": [],
        "checkpoints": [],
        "updated_at": now_ts(),
    }
    return state


def load_state() -> dict[str, Any]:
    ensure_dirs()
    if STATE_FILE.is_file():
        st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        st.setdefault("research_iteration", 1)
        st.setdefault("killed_ideas", [])
        st.setdefault("stage_rewinds", [])
        return st
    st = create_empty_state()
    save_state(st)
    return st


def save_state(state: dict[str, Any]) -> None:
    ensure_dirs()
    state["updated_at"] = now_ts()
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def append_log(
    state: dict[str, Any],
    *,
    category: str,
    action: str,
    actor_label: str,
    target_label: str,
    detail: str,
    verdict: str = "INFO",
    severity: str = "INFO",
    actor_context_pct: float = 0.0,
    evidence_refs: Optional[list[str]] = None,
) -> dict[str, Any]:
    seq = len(state["logs"]) + 1
    rec = {
        "seq": seq,
        "log_id": f"LOG-{seq:04d}",
        "timestamp": now_ts(),
        "category": category,
        "severity": severity,
        "action": action,
        "actor_label": actor_label,
        "target_label": target_label,
        "actor_context_pct": round(float(actor_context_pct), 1),
        "detail": detail,
        "verdict": verdict,
        "evidence_refs": list(evidence_refs or []),
    }
    state["logs"].append(rec)
    return rec


def create_checkpoint(state: dict[str, Any], label: str, trigger: str = "TURN_SNAPSHOT") -> dict[str, Any]:
    ensure_dirs()
    seq = len(state["checkpoints"]) + 1
    cp_id = f"CP-{seq:03d}"
    snap = copy.deepcopy({k: v for k, v in state.items() if k != "checkpoints"})
    cp_file = CHECKPOINTS_DIR / f"{cp_id}.json"
    cp_file.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {
        "checkpoint_id": cp_id,
        "seq": seq,
        "label": label,
        "trigger": trigger,
        "timestamp": now_ts(),
        "file": str(cp_file),
        "summary_counts": {
            "agents": len(state["agents"]),
            "experiments": len(state["experiments"]),
            "papers": len(state["papers"]),
            "audits": len(state["audits"]),
            "handoffs": len(state["handoffs"]),
            "archived": len(state["archived_agents"]),
            "killed_ideas": len(state.get("killed_ideas", [])),
            "stage_rewinds": len(state.get("stage_rewinds", [])),
            "chat_turns": len(state["chief_chat"]),
        },
    }
    state["checkpoints"].append(meta)
    return meta


def rollback_checkpoint(state: dict[str, Any], checkpoint_id: str) -> tuple[dict[str, Any], list[str]]:
    """
    真实回溯到指定时间节点快照，并返回「快照之后新建的真实 Subagent conversationId 列表」
    以便守护层立即用 manage_subagents(kill) 终止多余会话（绝不终止外层主会话）！
    """
    target = next((c for c in state.get("checkpoints", []) if c["checkpoint_id"] == checkpoint_id), None)
    if not target:
        raise ValueError(f"CHECKPOINT_NOT_FOUND: {checkpoint_id}")
    cp_file = Path(target["file"])
    if not cp_file.is_file():
        raise FileNotFoundError(f"CHECKPOINT_FILE_MISSING: {cp_file}")

    old_cids = {a.get("conversation_id") for a in state.get("agents", []) if a.get("conversation_id")}
    restored = json.loads(cp_file.read_text(encoding="utf-8"))
    new_cids = {a.get("conversation_id") for a in restored.get("agents", []) if a.get("conversation_id")}
    protected = {restored.get("router_conversation_id") or restored.get("chief_conversation_id") or ""}
    cids_to_kill = sorted(cid for cid in (old_cids - new_cids) if cid and cid not in protected)

    idx = next(i for i, c in enumerate(state["checkpoints"]) if c["checkpoint_id"] == checkpoint_id)
    restored["checkpoints"] = state["checkpoints"][: idx + 1]
    append_log(
        restored,
        category="TIME_TRAVEL",
        severity="MAJOR",
        actor_label="最高权限用户（你）",
        target_label=checkpoint_id,
        action="CHECKPOINT_ROLLED_BACK",
        detail=f"时间节点回溯至 [{checkpoint_id}]《{target['label']}》，需终止多余真实子会话 {len(cids_to_kill)} 个。",
        verdict="ROLLED_BACK",
        evidence_refs=[checkpoint_id, *cids_to_kill],
    )
    save_state(restored)
    return restored, cids_to_kill


def _archive_agent_to_vault(
    state: dict[str, Any],
    ag: dict[str, Any],
    *,
    reason: str,
    handoff_id: str,
    successor_id: str = "",
) -> str:
    """内部辅助：将指定退役/阶段切换智能体无损封存入沉淀库并返回其旧 conversation_id。"""
    ensure_dirs()
    archived = copy.deepcopy(ag)
    archived["status"] = "ARCHIVED"
    archived["live_state"] = "archived"
    archived["archived_at"] = now_ts()
    archived["successor_id"] = successor_id
    archived["handoff_id"] = handoff_id
    archived.setdefault(
        "life_summary",
        {
            "core_contributions": [reason],
            "defects_intercepted": [],
            "mistakes_and_reflections": [f"阶段切换/回退自动归档：{reason}"],
            "advice_to_successor": ["严格遵守当前阶段专职角色边界，绝不跨阶段混用；启动前先核阅沉淀库与已斩杀 Idea 尸检报告。"],
            "final_context_pct": float(ag.get("context_pct", 0.0)),
            "total_tasks_handled": len(ag.get("io_records", [])),
            "total_audits_or_vetoes": 0,
        },
    )
    safe_tag = re.sub(r"[^A-Za-z0-9_-]", "_", f"{ag['agent_id']}_gen{ag.get('generation', 1)}_{handoff_id}")
    vf = VAULT_DIR / f"{safe_tag}.json"
    vf.write_text(json.dumps(archived, ensure_ascii=False, indent=2), encoding="utf-8")
    archived["vault_file"] = str(vf)
    state.setdefault("archived_agents", []).insert(0, archived)
    return str(ag.get("conversation_id") or "")


def advance_stage(
    state: dict[str, Any],
    next_stage: str,
    *,
    approved_by: str = "最高权限用户（你）",
    summary: str = "",
    archive_previous_stage_agents: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    """
    严格按序推进科研阶段（IDLE→SURVEY→IDEA_DESIGN→EXP_PLAN→EXP_EXECUTION→VERIFY_CONCLUDE）：
    1. 禁止跳级跨阶段；
    2. 自动将上一阶段已完结的专职子会话无损封存入沉淀库，并返回待守护层 manage_subagents(kill) 回收的旧会话列表
       （100% 保护唯一科研主管与全局治理角色存活！），从代码层杜绝跨阶段角色混用；
    3. 自动落盘检查点快照。
    """
    curr_stage = state.get("research_stage", "IDLE")
    if next_stage not in STAGE_ORDER:
        raise ValueError(f"INVALID_NEXT_STAGE: {next_stage} 不在合法五阶段 {STAGE_ORDER} 中")
    curr_idx = STAGE_INDEX.get(curr_stage, 0)
    next_idx = STAGE_INDEX[next_stage]
    if next_idx != curr_idx + 1:
        raise RuntimeError(
            f"STAGE_ORDER_VIOLATION: 当前处于 {curr_stage} (idx={curr_idx})，仅允许顺序推进至下一阶段，严禁跳级进入 {next_stage}！"
        )

    protected_cids = {
        str(state.get("router_conversation_id") or ""),
        str(state.get("active_chief_conversation_id") or ""),
    }
    cids_to_kill: list[str] = []
    archived_ids: list[str] = []
    if archive_previous_stage_agents:
        kept_agents: list[dict[str, Any]] = []
        for ag in state.get("agents", []):
            rid = ag.get("role_id", "")
            owner = ROLE_OWNER_STAGE.get(rid, "ALL_STAGES")
            if rid in GOVERNANCE_ROLES or owner == "ALL_STAGES" or owner == next_stage:
                kept_agents.append(ag)
                continue
            cid = _archive_agent_to_vault(
                state,
                ag,
                reason=f"阶段 {curr_stage} 已获批推进至 {next_stage}，原阶段专职角色自动退场封存",
                handoff_id=f"STAGE-ADV-{curr_stage}-TO-{next_stage}",
            )
            archived_ids.append(ag["agent_id"])
            if cid and cid not in protected_cids:
                cids_to_kill.append(cid)
        state["agents"] = kept_agents

    state["research_stage"] = next_stage
    state["stage_gate"] = {
        "stage": next_stage,
        "next_stage": STAGE_ORDER[next_idx] if next_idx < len(STAGE_ORDER) else None,
        "status": "IN_PROGRESS",
        "title": f"阶段 {next_idx} ({next_stage}) 已获批启动（第 {state.get('research_iteration', 1)} 轮迭代）",
        "summary": summary or f"已由 {approved_by} 批准从 {curr_stage} 推进至 {next_stage}；本阶段仅允许拉起专职角色 {list(STAGE_DEDICATED_ROLES[next_stage])}。",
        "requested_at": now_ts(),
        "requested_by": approved_by,
    }
    append_log(
        state,
        category="STAGE_GATE",
        severity="MAJOR",
        actor_label=approved_by,
        target_label=f"{curr_stage} → {next_stage}",
        action="STAGE_ADVANCED_STRICT_ISOLATED",
        detail=(
            f"正式从 {curr_stage} 推进至 {next_stage}；自动封存上一阶段专职节点 {len(archived_ids)} 位"
            f"（待回收会话 {len(cids_to_kill)} 个），现仅开放本阶段专职角色：{', '.join(STAGE_DEDICATED_ROLES[next_stage])}。"
        ),
        verdict="APPROVED",
        evidence_refs=[curr_stage, next_stage, *archived_ids],
    )
    create_checkpoint(state, label=f"阶段推进：{curr_stage} → {next_stage}（封存旧阶段专职 {len(archived_ids)} 位）", trigger="STAGE_ADVANCE")
    save_state(state)
    return state, sorted(set(cids_to_kill))


def rewind_stage(
    state: dict[str, Any],
    target_stage: str,
    *,
    reason: str,
    triggered_by: str = "唯一科研主管 + 最高权限用户",
    killed_idea: Optional[dict[str, Any]] = None,
    archive_rewound_agents: bool = True,
    unfreeze: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """
    非破坏性「失败斩杀与科学阶段回退」（Idea Kill & Stage Rewind）：
    当阶段 3 预审/阶段 4 实验/阶段 5 验真触发 Kill Criteria 证实 Idea 不可行或效果太差时，
    绝不丢失任何已拉取论文、失败实验证据与审计教训，而是：
    1. 若传入 killed_idea，永久生成并落盘《斩杀尸检报告》（runtime_state/vault/POSTMORTEM_*.json + state['killed_ideas']），
       强制供回退后新一轮的理论架构师/实验设计师作为避坑铁律，彻底杜绝「失忆重踩旧坑」；
    2. 将处于回退目标阶段及之后阶段的专职子会话自动无损封存入沉淀库并返回 cids_to_kill（供守护层 manage_subagents(kill) 回收），
       同时 100% 保护唯一科研主管（chief_director）与治理角色存活主持转向；
    3. 若回退至 EXP_EXECUTION 之前，将相关进行中实验标记为 KILLED_BY_REWIND（保留历史记录而非抹除）；
    4. 切换 research_stage = target_stage、递增 research_iteration、记录 stage_rewinds 与检查点 CP-XXX。
    """
    ensure_dirs()
    curr_stage = state.get("research_stage", "IDLE")
    if target_stage not in STAGE_ORDER:
        raise ValueError(f"INVALID_REWIND_TARGET: {target_stage} 必须是 {STAGE_ORDER} 之一")
    curr_idx = STAGE_INDEX.get(curr_stage, 0)
    target_idx = STAGE_INDEX[target_stage]
    if target_idx >= curr_idx:
        raise RuntimeError(
            f"INVALID_REWIND_DIRECTION: 当前处于 {curr_stage} (idx={curr_idx})，阶段回退目标 {target_stage} (idx={target_idx}) 必须严格早于当前阶段！"
        )
    if not (reason or "").strip():
        raise ValueError("REWIND_REASON_REQUIRED: 阶段回退必须提供明确的实证失败/斩杀原因！")

    rewind_id = mk_id("REWIND")
    kill_id: Optional[str] = None
    postmortem_file_str = ""

    # 1. 若因实验效果太差斩杀 Idea，生成并永久落盘《斩杀尸检报告》
    if killed_idea:
        kill_id = str(killed_idea.get("kill_id") or mk_id("KILL"))
        idea_id = str(killed_idea.get("idea_id") or "IDEA-UNKNOWN")
        codename = str(killed_idea.get("codename") or idea_id)
        pm = {
            "kill_id": kill_id,
            "rewind_id": rewind_id,
            "idea_id": idea_id,
            "codename": codename,
            "killed_from_stage": curr_stage,
            "rewound_to_stage": target_stage,
            "triggered_kill_criteria": list(killed_idea.get("triggered_kill_criteria") or []),
            "empirical_metrics_summary": str(killed_idea.get("empirical_metrics_summary") or reason),
            "root_cause_analysis": str(killed_idea.get("root_cause_analysis") or reason),
            "do_not_repeat_lessons": list(killed_idea.get("do_not_repeat_lessons") or [reason]),
            "reusable_assets": list(killed_idea.get("reusable_assets") or []),
            "evidence_refs": list(killed_idea.get("evidence_refs") or []),
            "authorized_by": triggered_by,
            "killed_at": now_ts(),
        }
        safe_pm_name = re.sub(r"[^A-Za-z0-9_-]", "_", f"POSTMORTEM_{idea_id}_{kill_id}")
        pm_file = VAULT_DIR / f"{safe_pm_name}.json"
        pm["vault_file"] = str(pm_file)
        pm_file.write_text(json.dumps(pm, ensure_ascii=False, indent=2), encoding="utf-8")
        postmortem_file_str = str(pm_file)
        state.setdefault("killed_ideas", []).insert(0, pm)

    # 2. 若回退至阶段 4 之前，将进行中实验标记为 KILLED_BY_REWIND（保留历史供复盘）
    if target_idx < STAGE_INDEX["EXP_EXECUTION"]:
        for exp in state.get("experiments", []):
            if exp.get("status") not in ("KILLED_BY_REWIND", "TERMINATED", "ARCHIVED"):
                exp["status"] = "KILLED_BY_REWIND"
                exp["killed_by_rewind_id"] = rewind_id
                exp["kill_reason"] = reason

    # 3. 封存并准备回收所有归属阶段 >= target_idx 的非治理专职子会话（保护科研主管存活！）
    protected_cids = {
        str(state.get("router_conversation_id") or ""),
        str(state.get("active_chief_conversation_id") or ""),
    }
    cids_to_kill: list[str] = []
    archived_ids: list[str] = []
    if archive_rewound_agents:
        kept_agents: list[dict[str, Any]] = []
        for ag in state.get("agents", []):
            rid = ag.get("role_id", "")
            owner = ROLE_OWNER_STAGE.get(rid, "ALL_STAGES")
            owner_idx = STAGE_INDEX.get(owner, 0)
            if rid in GOVERNANCE_ROLES or owner == "ALL_STAGES" or owner_idx < target_idx:
                kept_agents.append(ag)
                continue
            cid = _archive_agent_to_vault(
                state,
                ag,
                reason=f"触发科学阶段回退 {curr_stage} → {target_stage}（{rewind_id}）：{reason}",
                handoff_id=rewind_id,
            )
            archived_ids.append(ag["agent_id"])
            if cid and cid not in protected_cids:
                cids_to_kill.append(cid)
        state["agents"] = kept_agents

    # 4. 切换回目标阶段并递增科研迭代轮次
    state["research_stage"] = target_stage
    state["research_iteration"] = int(state.get("research_iteration", 1)) + 1
    if unfreeze:
        state["global_frozen"] = False
        state["freeze_reason"] = ""

    next_idx = target_idx
    state["stage_gate"] = {
        "stage": target_stage,
        "next_stage": STAGE_ORDER[next_idx] if next_idx < len(STAGE_ORDER) else None,
        "status": "REWIND_PIVOT_ACTIVE",
        "title": f"已科学回退至阶段 {target_idx} ({target_stage}) · 第 {state['research_iteration']} 轮转向迭代（{rewind_id}）",
        "summary": (
            f"因「{reason}」从 {curr_stage} 回退至 {target_stage}"
            + (f"，已永久归档斩杀尸检 {kill_id}（{killed_idea.get('codename', '')}）" if killed_idea else "")
            + f"；全部 {len(state.get('papers', []))} 篇论文实证与历史审计 100% 保留，现开放本阶段专职角色：{', '.join(STAGE_DEDICATED_ROLES[target_stage])}。"
        ),
        "requested_at": now_ts(),
        "requested_by": triggered_by,
    }

    append_log(
        state,
        category="IDEA_KILL" if killed_idea else "STAGE_REWIND",
        severity="BLOCKER" if killed_idea else "MAJOR",
        actor_label=triggered_by,
        target_label=f"{curr_stage} ↩ {target_stage} ({rewind_id})",
        action="IDEA_KILLED_AND_STAGE_REWOUND" if killed_idea else "STAGE_REWOUND",
        detail=(
            f"触发知识保留型科学回退 {curr_stage} → {target_stage}（迭代轮次 #{state['research_iteration']}）：{reason}。"
            f"封存回收后续阶段专职节点 {len(archived_ids)} 位（待 kill {len(cids_to_kill)} 个）；"
            + (f"已沉淀斩杀尸检 {kill_id} -> {postmortem_file_str}。" if kill_id else "无 Idea 斩杀，仅重构当前目标阶段。")
        ),
        verdict="KILLED_REWOUND" if killed_idea else "REWOUND",
        evidence_refs=[x for x in [rewind_id, kill_id or "", postmortem_file_str, *archived_ids] if x],
    )

    cp = create_checkpoint(
        state,
        label=f"科学阶段回退 ({rewind_id})：{curr_stage} ↩ {target_stage}" + (f" [斩杀 {killed_idea.get('idea_id', '')}]" if killed_idea else ""),
        trigger="IDEA_KILL_REWIND" if killed_idea else "STAGE_REWIND",
    )

    rewind_rec = {
        "rewind_id": rewind_id,
        "from_stage": curr_stage,
        "to_stage": target_stage,
        "iteration_after": state["research_iteration"],
        "reason": reason,
        "triggered_by": triggered_by,
        "kill_id": kill_id,
        "archived_agent_ids": archived_ids,
        "killed_conversation_ids": sorted(set(cids_to_kill)),
        "checkpoint_id": cp["checkpoint_id"],
        "timestamp": now_ts(),
    }
    state.setdefault("stage_rewinds", []).insert(0, rewind_rec)
    save_state(state)
    return state, sorted(set(cids_to_kill))


def upsert_agent(
    state: dict[str, Any],
    *,
    agent_id: str,
    role_id: str,
    generation: int = 1,
    conversation_id: str = "",
    transcript_uri: str = "",
    live_state: str = "running",
    scope_tag: str = "",
    experiment_id: str = "",
    model: str = "",
    spawned_by: str = "唯一科研主管",
    context_limit_tokens: int = 128000,
    allow_legacy_update: bool = False,
) -> dict[str, Any]:
    if role_id not in ROLE_META:
        raise ValueError(f"UNKNOWN_ROLE_ID: 未知角色 {role_id!r}，合法角色为 {sorted(ROLE_META.keys())}")

    stage = state.get("research_stage", "IDLE")
    meta = ROLE_META[role_id]
    existing = next((a for a in state["agents"] if a["agent_id"] == agent_id), None)

    # 严格五阶段专职角色隔离闸门：每个阶段只能创建并启用归属本阶段的专属角色 + 跨阶段治理角色！
    allowed = STAGE_ALLOWED_ROLES.get(stage, GOVERNANCE_ROLES)
    if role_id not in allowed and not (existing is not None and allow_legacy_update):
        owner = ROLE_OWNER_STAGE.get(role_id, "UNKNOWN")
        if stage in PRE_EXECUTION_STAGES and role_id in EXECUTION_ONLY_ROLES:
            raise RuntimeError(
                f"STAGE_GATE_BLOCKED: 当前处于阶段 {stage}，未获最高权限用户批准进入阶段 4 (EXP_EXECUTION) 前严禁创建 {role_id} ({meta['role_name']})！"
            )
        raise RuntimeError(
            f"STAGE_ROLE_ISOLATION_VIOLATION: 当前处于阶段 {stage}，角色 {role_id} ({meta['role_name']}) 专属于阶段 {owner}，严禁跨阶段混用！当前阶段合法专职角色为：{list(STAGE_DEDICATED_ROLES.get(stage, ()))}"
        )

    if stage == "EXP_EXECUTION" and role_id in STAGE_DEDICATED_ROLES["EXP_EXECUTION"] and not (experiment_id or (existing and existing.get("experiment_id"))):
        raise ValueError(
            f"STAGE4_EXPERIMENT_ID_REQUIRED: 阶段 4 角色 {role_id} ({meta['role_name']}) 必须绑定具体 experiment_id（1 组实验配 1 套专属子网）！"
        )

    harvest = harvest_transcript(transcript_uri, context_limit_tokens) if transcript_uri else None

    if existing:
        if conversation_id:
            existing["conversation_id"] = conversation_id
        if transcript_uri:
            existing["transcript_uri"] = transcript_uri
        existing["live_state"] = live_state
        if model:
            existing["model"] = model
        if harvest and harvest["found"]:
            existing["context_used_tokens"] = harvest["estimated_tokens"]
            existing["context_pct"] = harvest["context_pct"]
            existing["tool_calls"] = harvest["tool_calls"]
            existing["transcript_excerpt"] = harvest["excerpt_lines"]
            existing["transcript_bytes"] = harvest["bytes"]
        return existing

    ag = {
        "agent_id": agent_id,
        "role_id": role_id,
        "role_name": meta["role_name"],
        "subagent_type": meta["subagent_type"],
        "owner_stage": meta["owner_stage"],
        "generation": generation,
        "scope_tag": scope_tag,
        "experiment_id": experiment_id,
        "model": model or state.get("default_model", "Gemini 4 Neon"),
        "thinking_effort": meta["effort"],
        "conversation_id": conversation_id,
        "transcript_uri": transcript_uri,
        "transcript_bytes": harvest["bytes"] if harvest else 0,
        "live_state": live_state,
        "state_detail": "",
        "status": "ACTIVE",
        "spawned_by": spawned_by,
        "created_at": now_ts(),
        "context_limit_tokens": context_limit_tokens,
        "context_used_tokens": harvest["estimated_tokens"] if (harvest and harvest["found"]) else 1200,
        "context_pct": harvest["context_pct"] if (harvest and harvest["found"]) else 0.9,
        "handoff_threshold_pct": 70,
        "io_records": [],
        "tool_calls": harvest["tool_calls"] if harvest else [],
        "transcript_excerpt": harvest["excerpt_lines"] if harvest else [],
        "life_trajectory": [
            {
                "timestamp": now_ts(),
                "phase": "SESSION_SPAWNED",
                "summary": f"真实 Antigravity 会话上线（{meta['subagent_type']} · {meta['stage_label']}）",
                "detail": f"由 {spawned_by} 通过原生 invoke_subagent 启动真实后台会话，conversationId={conversation_id or 'MAIN_SESSION'}。",
                "context_pct": harvest["context_pct"] if (harvest and harvest["found"]) else 0.9,
            }
        ],
    }
    state["agents"].append(ag)
    if role_id == "chief_director":
        state["active_chief_agent_id"] = ag["agent_id"]
        state["active_chief_conversation_id"] = ag.get("conversation_id", "")
        state["chief_generation"] = int(ag.get("generation", 1))
    return ag


def record_dispatch_started(
    state: dict[str, Any],
    *,
    agent_id: str,
    title: str,
    input_from: str,
    input_prompt: str,
    state_detail: str = "后台子会话正在执行中…",
) -> dict[str, Any]:
    """派发子会话瞬间立刻在大屏点亮「正在干活 (running)」实况卡片，杜绝黑箱等待。"""
    ag = next((a for a in state["agents"] if a["agent_id"] == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")
    ag["live_state"] = "running"
    ag["state_detail"] = state_detail
    rec = {
        "io_id": mk_id("IO"),
        "timestamp": now_ts(),
        "stage": state.get("research_stage", "IDLE"),
        "title": title,
        "context_pct": ag.get("context_pct", 0.0),
        "conversation_id": ag.get("conversation_id", ""),
        "input": {"from": input_from, "prompt": input_prompt, "context_refs": []},
        "output": {
            "to": input_from,
            "verdict": "IN_PROGRESS",
            "summary": state_detail,
            "deliverable_body": "⏳ 该真实后台子会话正在独立执行中，尚未返回终态交付物；可在主聊天框点击其 conversation:// 链接直看实时轨迹，或发送「查岗」获取此刻正在调用的工具。",
            "artifacts": [],
        },
        "tool_calls_snapshot": list(ag.get("tool_calls", []))[:20],
    }
    ag["io_records"] = [r for r in ag.get("io_records", []) if r.get("output", {}).get("verdict") != "IN_PROGRESS"]
    ag["io_records"].insert(0, rec)
    return rec


def sync_live_states(state: dict[str, Any], live_list: list[dict[str, Any]]) -> int:
    """将 manage_subagents(list) 返回的实时 state 与 stateDetail（正在调用的工具）同步到大屏状态。"""
    by_cid = {str(x.get("conversationId") or ""): x for x in (live_list or []) if x.get("conversationId")}
    updated = 0
    for ag in state.get("agents", []):
        cid = str(ag.get("conversation_id") or "")
        if cid in by_cid:
            item = by_cid[cid]
            ag["live_state"] = str(item.get("state") or ag.get("live_state") or "idle")
            if item.get("stateDetail"):
                ag["state_detail"] = str(item["stateDetail"])
            elif ag["live_state"] == "idle" and not ag.get("state_detail"):
                ag["state_detail"] = "已完成当前轮次，待命中"
            updated += 1
    return updated


def record_agent_io(
    state: dict[str, Any],
    *,
    agent_id: str,
    title: str,
    input_from: str,
    input_prompt: str,
    output_to: str,
    output_verdict: str,
    output_summary: str,
    output_deliverable: str,
    artifacts: Optional[list[str]] = None,
    context_refs: Optional[list[str]] = None,
    transcript_uri: str = "",
    tool_calls: Optional[list[dict[str, str]]] = None,
) -> dict[str, Any]:
    ag = next((a for a in state["agents"] if a["agent_id"] == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")
    if transcript_uri:
        ag["transcript_uri"] = transcript_uri
    if ag.get("transcript_uri"):
        hv = harvest_transcript(ag["transcript_uri"], ag.get("context_limit_tokens", 128000))
        if hv["found"]:
            ag["context_used_tokens"] = hv["estimated_tokens"]
            ag["context_pct"] = hv["context_pct"]
            ag["tool_calls"] = hv["tool_calls"]
            ag["transcript_excerpt"] = hv["excerpt_lines"]
            ag["transcript_bytes"] = hv["bytes"]
    if tool_calls:
        ag["tool_calls"] = list(ag.get("tool_calls", [])) + list(tool_calls)

    if output_verdict != "IN_PROGRESS":
        ag["live_state"] = "idle"
        ag["state_detail"] = f"已交付：{title[:44]}"
        ag["io_records"] = [r for r in ag.get("io_records", []) if r.get("output", {}).get("verdict") != "IN_PROGRESS"]

    rec = {
        "io_id": mk_id("IO"),
        "timestamp": now_ts(),
        "stage": state.get("research_stage", "IDLE"),
        "title": title,
        "context_pct": ag.get("context_pct", 0.0),
        "conversation_id": ag.get("conversation_id", ""),
        "input": {
            "from": input_from,
            "prompt": input_prompt,
            "context_refs": list(context_refs or []),
        },
        "output": {
            "to": output_to,
            "verdict": output_verdict,
            "summary": output_summary,
            "deliverable_body": output_deliverable,
            "artifacts": list(artifacts or []),
        },
        "tool_calls_snapshot": list(ag.get("tool_calls", []))[:20],
    }
    ag["io_records"].insert(0, rec)
    ag["life_trajectory"].append(
        {
            "timestamp": now_ts(),
            "phase": output_verdict,
            "summary": title[:40],
            "detail": output_summary[:180],
            "context_pct": ag.get("context_pct", 0.0),
        }
    )
    return rec


def display_name(ag: dict[str, Any]) -> str:
    extra = f" [{ag['experiment_id']}]" if ag.get("experiment_id") else (f" [{ag['scope_tag']}]" if ag.get("scope_tag") else "")
    return f"{ag['role_name']}{extra} Gen-{ag.get('generation', 1)}"


def track_session_tokens(
    state: dict[str, Any],
    *,
    agent_id: str,
    input_text: str = "",
    output_text: str = "",
    extra_file_paths: Optional[list[str]] = None,
    overhead_tokens: int = 1200,
) -> dict[str, Any]:
    """
    保守累计任意真实后台子会话（含独立科研主管 Gen-N）的上下文水位，
    返回是否已触达 70% 强制换代红线（needs_handoff）。
    """
    ag = next((a for a in state["agents"] if a["agent_id"] == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")

    file_chars = 0
    for fp in extra_file_paths or []:
        p = Path(fp)
        if p.is_file():
            file_chars += min(p.stat().st_size, 120000)

    delta_chars = len(input_text or "") + len(output_text or "") + file_chars
    delta_tokens = int(delta_chars / 2.6) + max(0, int(overhead_tokens))
    limit = max(1, int(ag.get("context_limit_tokens", 128000)))
    ag["context_used_tokens"] = min(limit, int(ag.get("context_used_tokens", 0)) + delta_tokens)
    ag["context_pct"] = round((ag["context_used_tokens"] / limit) * 100.0, 1)
    threshold = float(ag.get("handoff_threshold_pct", 70))
    needs_handoff = ag["context_pct"] >= threshold
    if needs_handoff and ag.get("status") == "ACTIVE":
        ag["status"] = "HANDOFF_REQUIRED"
        append_log(
            state,
            category="HANDOFF",
            severity="MAJOR",
            actor_label="极简守护层（Router）",
            target_label=display_name(ag),
            action="CONTEXT_70PCT_THRESHOLD_HIT",
            actor_context_pct=ag["context_pct"],
            detail=f"检测到【{display_name(ag)}】({ag.get('conversation_id','')[:12]}…) 上下文达 {ag['context_pct']}% >= {threshold}%，强制锁停新任务并启动 10 闸 6 红线交接换代！",
            verdict="THRESHOLD_HIT",
            evidence_refs=[ag["agent_id"], ag.get("conversation_id", "")],
        )
    return {
        "agent_id": agent_id,
        "context_used_tokens": ag["context_used_tokens"],
        "context_pct": ag["context_pct"],
        "needs_handoff": needs_handoff,
    }


def audit_runtime_handoff(
    state: dict[str, Any],
    *,
    handoff_id: str,
    outgoing_agent_id: str,
    incoming_label: str,
    auditor_agent_id: str,
    pkg_dict: dict[str, Any],
    expected_blockers: Optional[list[str]] = None,
    review_round: int = 1,
) -> dict[str, Any]:
    """
    调用真实 10 闸 6 红线规则引擎 (handoff_auditor.py) 严审任意智能体（含科研主管 Gen-N）的交接包，
    严禁自审！将完整 10 闸逐项得分与打回/放行记录落入 state["handoffs"]。
    """
    import sys

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from handoff_auditor import audit_handoff_package
    from models import AgentInstance, AgentStatus, HandoffPackage, LifeSummary, LifeTrajectoryEvent

    out_ag = next((a for a in state["agents"] if a["agent_id"] == outgoing_agent_id), None)
    aud_ag = next((a for a in state["agents"] if a["agent_id"] == auditor_agent_id), None)
    if not out_ag or not aud_ag:
        raise ValueError("OUTGOING_OR_AUDITOR_AGENT_NOT_FOUND")
    if out_ag["agent_id"] == aud_ag["agent_id"] or (
        out_ag.get("conversation_id") and out_ag.get("conversation_id") == aud_ag.get("conversation_id")
    ):
        raise ValueError("ZERO_SELF_AUDIT_VIOLATION: 严禁同一会话自审交接文档！")

    ls_raw = pkg_dict.get("life_summary") or {}
    ls_obj = LifeSummary(
        core_contributions=list(ls_raw.get("core_contributions") or []),
        defects_intercepted=list(ls_raw.get("defects_intercepted") or []),
        mistakes_and_reflections=list(ls_raw.get("mistakes_and_reflections") or []),
        advice_to_successor=list(ls_raw.get("advice_to_successor") or []),
        final_context_pct=float(ls_raw.get("final_context_pct") or out_ag.get("context_pct", 70.0)),
        total_tasks_handled=int(ls_raw.get("total_tasks_handled") or len(out_ag.get("io_records") or [])),
        total_audits_or_vetoes=int(ls_raw.get("total_audits_or_vetoes") or 0),
    )
    traj_raw = pkg_dict.get("life_trajectory_snapshot") or out_ag.get("life_trajectory") or []
    traj_objs = [
        LifeTrajectoryEvent(
            timestamp=str(t.get("timestamp") or now_ts()),
            phase=str(t.get("phase") or "WORK"),
            summary=str(t.get("summary") or ""),
            detail=str(t.get("detail") or ""),
            context_pct=float(t.get("context_pct") or 0.0),
            related_id=str(t.get("related_id") or ""),
        )
        for t in traj_raw
    ]
    pkg_obj = HandoffPackage(
        revision=int(review_round),
        verified_facts=list(pkg_dict.get("verified_facts") or []),
        disputed_or_unverified=list(pkg_dict.get("disputed_or_unverified") or []),
        open_hypotheses=list(pkg_dict.get("open_hypotheses") or []),
        known_pitfalls_and_failures=list(pkg_dict.get("known_pitfalls_and_failures") or []),
        exact_resume_breakpoint=dict(pkg_dict.get("exact_resume_breakpoint") or {}),
        redline_checklist=list(pkg_dict.get("redline_checklist") or []),
        inter_agent_commitments=list(pkg_dict.get("inter_agent_commitments") or []),
        unresolved_blockers=list(pkg_dict.get("unresolved_blockers") or []),
        life_trajectory_snapshot=traj_objs,
        life_summary=ls_obj,
    )
    out_model = AgentInstance(
        agent_id=out_ag["agent_id"],
        role_id=out_ag["role_id"],
        role_name=out_ag["role_name"],
        generation=int(out_ag.get("generation", 1)),
        status=AgentStatus.HANDOFF_AUDITING,
        context_used_tokens=int(out_ag.get("context_used_tokens", 0)),
        model=out_ag.get("model", "Gemini 4 Neon"),
        thinking_effort=out_ag.get("thinking_effort", "high"),
    )
    aud_model = AgentInstance(
        agent_id=aud_ag["agent_id"],
        role_id=aud_ag["role_id"],
        role_name=aud_ag["role_name"],
        generation=int(aud_ag.get("generation", 1)),
        status=AgentStatus.ACTIVE,
        context_used_tokens=int(aud_ag.get("context_used_tokens", 0)),
        model=aud_ag.get("model", "Gemini 4 Neon"),
        thinking_effort="high",
    )

    res = audit_handoff_package(
        pkg_obj,
        outgoing=out_model,
        auditor=aud_model,
        expected_unresolved_blockers=list(expected_blockers or []),
        review_round=review_round,
    )
    audit_dict = {
        "review_round": review_round,
        "auditor_id": aud_ag["agent_id"],
        "auditor_label": display_name(aud_ag),
        "verdict": res.verdict.value,
        "total_score": res.total_score,
        "fatal_failures": list(res.fatal_failures),
        "vague_terms_detected": list(res.vague_terms_detected),
        "required_revisions": list(res.required_revisions),
        "gate_scores": [
            {
                "gate_id": g.gate_id,
                "gate_name": g.gate_name,
                "weight": g.weight,
                "score": g.score,
                "fatal": g.is_fatal_redline,
                "passed": g.passed,
                "findings": g.findings,
            }
            for g in res.gate_scores
        ],
        "reviewed_at": now_ts(),
    }

    ho = next((h for h in state["handoffs"] if h["handoff_id"] == handoff_id), None)
    if not ho:
        ho = {
            "handoff_id": handoff_id,
            "role_id": out_ag["role_id"],
            "outgoing_agent_id": out_ag["agent_id"],
            "outgoing_label": display_name(out_ag),
            "incoming_label": incoming_label,
            "auditor_agent_id": aud_ag["agent_id"],
            "auditor_label": display_name(aud_ag),
            "trigger_context_pct": out_ag.get("context_pct", 70.0),
            "status": "AUDITING",
            "revisions": [],
            "audit_history": [],
            "created_at": now_ts(),
        }
        state["handoffs"].insert(0, ho)
    ho["revisions"].append({"revision": review_round, **pkg_dict})
    ho["audit_history"].append(audit_dict)
    ho["status"] = "APPROVED_READY_TRANSFER" if audit_dict["verdict"] == "PASS" else "REJECTED_REVISING"

    append_log(
        state,
        category="HANDOFF",
        severity="BLOCKER" if audit_dict["verdict"] != "PASS" else "INFO",
        actor_label=display_name(aud_ag),
        target_label=display_name(out_ag),
        action=f"HANDOFF_AUDIT_{audit_dict['verdict']}",
        actor_context_pct=aud_ag.get("context_pct", 0.0),
        detail=f"交接单 {handoff_id} Rev-{review_round} 获 {audit_dict['total_score']}/100 ({audit_dict['verdict']})；致命红线失守 {len(audit_dict['fatal_failures'])} 项。",
        verdict=audit_dict["verdict"],
        evidence_refs=[handoff_id],
    )
    return audit_dict


def complete_agent_rotation(
    state: dict[str, Any],
    *,
    handoff_id: str,
    outgoing_agent_id: str,
    incoming_agent_id: str,
    incoming_conversation_id: str,
    life_summary: dict[str, Any],
) -> str:
    """
    原子完成同型代际换代（特别支持「科研主管 Gen-N → Gen-(N+1)」无感换代且绝不误杀在岗同级下属！）：
    1. 校验 handoff_id 最新一轮 10 闸严审必须为 PASS；
    2. 将旧代完整人生轨迹、人生总结与生前 I/O 永久封存入 runtime_state/vault/ 与 state["archived_agents"]；
    3. 激活新代 Gen-(N+1) 接管路由（若是主管，更新 active_chief_* 且保持全部同级科研下属 100% 存活）；
    4. 返回需要由外层守护层 manage_subagents(kill) 回收的旧代 conversation_id。
    """
    ensure_dirs()
    ho = next((h for h in state["handoffs"] if h["handoff_id"] == handoff_id), None)
    if not ho or not ho.get("audit_history") or ho["audit_history"][-1].get("verdict") != "PASS":
        raise PermissionError(f"HANDOFF_NOT_APPROVED: 交接单 {handoff_id} 尚未通过工作交接审核员 10 闸 PASS 放行，严禁交接换代！")

    out_ag = next((a for a in state["agents"] if a["agent_id"] == outgoing_agent_id), None)
    if not out_ag:
        raise ValueError(f"OUTGOING_AGENT_NOT_FOUND: {outgoing_agent_id}")

    old_cid = out_ag.get("conversation_id", "")
    next_gen = int(out_ag.get("generation", 1)) + 1

    # 封存旧代入沉淀库
    archived = copy.deepcopy(out_ag)
    archived["status"] = "ARCHIVED"
    archived["live_state"] = "archived"
    archived["archived_at"] = now_ts()
    archived["successor_id"] = incoming_agent_id
    archived["handoff_id"] = handoff_id
    archived["life_summary"] = copy.deepcopy(life_summary)
    vault_file = VAULT_DIR / f"{out_ag['agent_id']}_gen{out_ag.get('generation', 1)}.json"
    vault_file.write_text(json.dumps(archived, ensure_ascii=False, indent=2), encoding="utf-8")
    archived["vault_file"] = str(vault_file)
    state["archived_agents"].insert(0, archived)

    # 移除旧代、同级激活新代（所有其他同级下属节点原封不动存活！）
    state["agents"] = [a for a in state["agents"] if a["agent_id"] != outgoing_agent_id]
    inc_ag = upsert_agent(
        state,
        agent_id=incoming_agent_id,
        role_id=out_ag["role_id"],
        generation=next_gen,
        scope_tag=out_ag.get("scope_tag", ""),
        experiment_id=out_ag.get("experiment_id", ""),
        conversation_id=incoming_conversation_id,
        live_state="idle",
        model=out_ag.get("model", state.get("default_model", "Gemini 4 Neon")),
        spawned_by="极简守护层（70% 10闸过审换代）",
    )
    inc_ag["predecessor_id"] = outgoing_agent_id
    inc_ag["handoff_id"] = handoff_id
    ho["status"] = "APPROVED_TRANSFERRED"
    ho["incoming_agent_id"] = incoming_agent_id
    ho["incoming_label"] = display_name(inc_ag)
    ho["completed_at"] = now_ts()

    siblings_alive = [display_name(a) for a in state["agents"] if a["agent_id"] != incoming_agent_id]
    append_log(
        state,
        category="ARCHIVE",
        severity="MAJOR",
        actor_label="学术档案与论文编纂员 + 极简守护层",
        target_label=f"{display_name(out_ag)} → {display_name(inc_ag)}",
        action="ROTATION_TRANSFERRED_AND_ARCHIVED",
        actor_context_pct=out_ag.get("context_pct", 70.0),
        detail=(
            f"交接单 {handoff_id} 经 10 闸严审放行，{display_name(out_ag)} 已封存入沉淀库（{vault_file.name}），"
            f"由全新会话 {display_name(inc_ag)} ({incoming_conversation_id[:12]}…) 无缝接棒；同级在岗节点存活 {len(siblings_alive)} 位（零误杀）。"
        ),
        verdict="ARCHIVED",
        evidence_refs=[handoff_id, str(vault_file), old_cid, incoming_conversation_id],
    )
    return old_cid


def render_dashboard(
    state: dict[str, Any],
    artifact_html_path: Optional[Path | str] = None,
    mirror_html_path: Optional[Path | str] = WORKSPACE_MIRROR_HTML,
) -> Path:
    """
    将 100% 真实的 Antigravity 多会话生态 state.json 渲染为侧边栏实时监视大屏：
    - 保留黑底蓝绿 (#030609 + teal/cyan) 自上而下纯代码 SVG 简笔画生态网络图
    - 彻底移除假前端聊天框与外部 API Key 弹窗，诚实透明展示真实 Antigravity 会话状态
    - 点击任意节点直接查看该真实 Subagent 会话的 conversationId、真实输入 Prompt、
      从 transcript.jsonl 提取的真实工具调用列表与真实产出全文！
    """
    target_path = resolve_artifact_html_path(state=state, artifact_html_path=artifact_html_path)
    payload_json = json.dumps(state, ensure_ascii=False).replace("</", "<\\/")
    html = load_dashboard_template().replace("__REAL_STATE_JSON__", payload_json)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(html, encoding="utf-8")
    if mirror_html_path is not None:
        mirror_path = Path(mirror_html_path)
        if mirror_path.resolve() != target_path.resolve():
            mirror_path.parent.mkdir(parents=True, exist_ok=True)
            mirror_path.write_text(html, encoding="utf-8")
    return target_path


def load_dashboard_template() -> str:
    """从同级 assets/ 目录或当前目录装配黑底蓝绿实时大屏模板（模块化零截断跨会话分发）。"""
    search_roots = (
        BASE_DIR / "assets",
        Path(__file__).resolve().parent / "assets",
        Path(__file__).resolve().parent.parent / "assets",
        BASE_DIR,
        Path(__file__).resolve().parent,
    )
    for root in search_roots:
        shell_p = root / "dashboard_shell.html"
        graph_p = root / "dashboard_graph.js"
        tabs_p = root / "dashboard_tabs.js"
        inter_p = root / "dashboard_interaction.js"
        if shell_p.is_file() and graph_p.is_file() and tabs_p.is_file() and inter_p.is_file():
            return (
                shell_p.read_text(encoding="utf-8")
                .replace("/*__DASHBOARD_GRAPH_JS__*/", graph_p.read_text(encoding="utf-8"))
                .replace("/*__DASHBOARD_TABS_JS__*/", tabs_p.read_text(encoding="utf-8"))
                .replace("/*__DASHBOARD_INTERACTION_JS__*/", inter_p.read_text(encoding="utf-8"))
            )
    raise FileNotFoundError(
        f"DASHBOARD_ASSETS_MISSING: 未找到 dashboard_shell.html / dashboard_graph.js / dashboard_tabs.js / dashboard_interaction.js (BASE_DIR={BASE_DIR})"
    )


DASHBOARD_TEMPLATE = load_dashboard_template()
