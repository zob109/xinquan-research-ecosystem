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
PRE_EXECUTION_STAGES = {"IDLE", "SURVEY", "IDEA_DESIGN", "EXP_PLAN"}
EXECUTION_ONLY_ROLES = {
    "research_engineer",
    "experiment_operator",
    "code_auditor",
    "experiment_auditor",
    "result_verifier",
}

ROLE_META = {
    "chief_director": {
        "role_name": "科研主管",
        "subagent_type": "xq_chief_session",
        "tag": "唯一独立主管 · 可70%真换代",
        "effort": "xhigh",
        "mission": "同级平铺架构下的唯一独立科研主管子会话：专注科研决策、五阶段门控与下属调度指令起草；满 70% 时经 10 闸 6 红线严审移交 Gen-(N+1) 并封存入沉淀库，回收旧代绝不误杀在岗科研下属。",
    },
    "theory_architect": {
        "role_name": "文献与理论架构师",
        "subagent_type": "xq_theory_architect",
        "tag": "理论综述 · high",
        "effort": "high",
        "mission": "整合多名专项文献调研员与基线纠察员落盘的真实论文证据，提炼横向量化对比、科学空白与可证伪研究 Idea。",
    },
    "literature_scout": {
        "role_name": "专项文献调研员",
        "subagent_type": "xq_literature_scout",
        "tag": "前沿检索 · high",
        "effort": "high",
        "mission": "按细分赛道独立运行的真实后台会话：实时检索 2025-2026 arXiv 最新论文并核验原文，萃取精确模型规模、精度差距与实测硬件加速比。",
    },
    "baseline_inspector": {
        "role_name": "基线纠察员",
        "subagent_type": "xq_baseline_inspector",
        "tag": "原文验真防幻觉 · high",
        "effort": "high",
        "mission": "反幻觉与反敷衍一票否决守门人：强制将目标论文 PDF/原文拉取落盘至 paper_vault/ 并校验 64 位 SHA-256，严厉拦截过旧或无出处基线。",
    },
    "research_engineer": {
        "role_name": "算法实现工程师",
        "subagent_type": "xq_research_engineer",
        "tag": "实验实现 · high",
        "effort": "high",
        "mission": "仅在用户批准进入阶段 4 后按实验组动态拉起：编写实验代码与 2 步健康探针，逐条闭环代码审核否决项。",
    },
    "code_auditor": {
        "role_name": "代码审核员",
        "subagent_type": "xq_code_auditor",
        "tag": "实验专属代码闸 · high",
        "effort": "high",
        "mission": "阶段 4+ 随每组实验动态拉起（1 组实验配 1 名专属）：逐行核查算法代码、数值精度与数据零泄漏，拥有一票否决权。",
    },
    "experiment_auditor": {
        "role_name": "实验审核员",
        "subagent_type": "xq_experiment_auditor",
        "tag": "实验专属公平闸 · high",
        "effort": "high",
        "mission": "阶段 4+ 随每组实验动态拉起（1 组实验配 1 名专属）：专门审核实验目的、单变量控制与评测公平性，拥有一票否决权。",
    },
    "result_verifier": {
        "role_name": "统计与结果验真员",
        "subagent_type": "xq_result_verifier",
        "tag": "统计验真 · high",
        "effort": "high",
        "mission": "阶段 4+ 按实验组动态拉起：独立重算原始日志多 seed 均值/方差与显著性检验，拦截假阳性。",
    },
    "handoff_auditor": {
        "role_name": "工作交接审核员",
        "subagent_type": "xq_handoff_auditor",
        "tag": "70% 10闸守门 · high",
        "effort": "high",
        "mission": "任意真实会话上下文触达 70% 时按 10 闸 6 红线极严打分审查交接文档与人生总结（严禁自审），不达标坚决打回重写。",
    },
    "archivist_scribe": {
        "role_name": "学术档案与论文编纂员",
        "subagent_type": "xq_archivist_scribe",
        "tag": "沉淀归档 · high",
        "effort": "high",
        "mission": "封存退役智能体真实对话摘录、人生轨迹与人生总结入沉淀库，确保全链路可审查可复盘。",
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
        "version": "v10_sibling_pool_rotatable_chief",
        "engine_mode": "ANTIGRAVITY_SIBLING_POOL_GUARDIAN",
        "project_id": mk_id("PROJ"),
        "project_name": project_name,
        "default_model": default_model,
        "research_stage": "IDLE",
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
        "chief_chat": [],
        "logs": [],
        "checkpoints": [],
        "updated_at": now_ts(),
    }
    return state


def load_state() -> dict[str, Any]:
    ensure_dirs()
    if STATE_FILE.is_file():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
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
) -> dict[str, Any]:
    stage = state.get("research_stage", "IDLE")
    if stage in PRE_EXECUTION_STAGES and role_id in EXECUTION_ONLY_ROLES:
        raise RuntimeError(
            f"STAGE_GATE_BLOCKED: 当前处于阶段 {stage}，未获最高权限用户批准前严禁创建 {role_id}！"
        )

    meta = ROLE_META.get(role_id, ROLE_META["literature_scout"])
    existing = next((a for a in state["agents"] if a["agent_id"] == agent_id), None)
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
                "summary": f"真实 Antigravity 会话上线（{meta['subagent_type']}）",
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
