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
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

BASE_DIR = Path(os.environ.get("XINQUAN_BASE_DIR") or Path(__file__).resolve().parent)
RUNTIME_DIR = BASE_DIR / "runtime_state"
STATE_FILE = RUNTIME_DIR / "state.json"
STATE_LOCK_FILE = RUNTIME_DIR / "state.json.lock"
CHECKPOINTS_DIR = RUNTIME_DIR / "checkpoints"
PAPER_VAULT_DIR = RUNTIME_DIR / "paper_vault"
VAULT_DIR = RUNTIME_DIR / "vault"
DELIVERABLES_DIR = RUNTIME_DIR / "deliverables"
EXTERNAL_JOBS_DIR = RUNTIME_DIR / "external_jobs"
WORKSPACE_MIRROR_HTML = BASE_DIR / "web" / "index.html"
_LOCK_TLS = threading.local()


def set_base_dir(base_dir: Path | str) -> Path:
    """动态切换运行时根目录（多工作区运行或单元测试隔离使用，绝不污染其他目录）。"""
    global BASE_DIR, RUNTIME_DIR, STATE_FILE, STATE_LOCK_FILE, CHECKPOINTS_DIR, PAPER_VAULT_DIR, VAULT_DIR, DELIVERABLES_DIR, EXTERNAL_JOBS_DIR, WORKSPACE_MIRROR_HTML
    BASE_DIR = Path(base_dir).resolve()
    RUNTIME_DIR = BASE_DIR / "runtime_state"
    STATE_FILE = RUNTIME_DIR / "state.json"
    STATE_LOCK_FILE = RUNTIME_DIR / "state.json.lock"
    CHECKPOINTS_DIR = RUNTIME_DIR / "checkpoints"
    PAPER_VAULT_DIR = RUNTIME_DIR / "paper_vault"
    VAULT_DIR = RUNTIME_DIR / "vault"
    DELIVERABLES_DIR = RUNTIME_DIR / "deliverables"
    EXTERNAL_JOBS_DIR = RUNTIME_DIR / "external_jobs"
    WORKSPACE_MIRROR_HTML = BASE_DIR / "web" / "index.html"
    return BASE_DIR


@contextmanager
def state_file_lock(timeout_sec: float = 30.0, poll_interval: float = 0.02) -> Iterator[Path]:
    """
    轻量跨进程文件锁（Windows msvcrt / POSIX fcntl，锁文件 runtime_state/state.json.lock）：
    - 线程内支持可重入（避免 load_state -> sanitize -> save_state 自死锁）；
    - 保护多槽后台 Codex 与主会话并发读写 state.json 的原子性，杜绝竞态覆盖。
    """
    lock_path = STATE_LOCK_FILE
    lock_key = os.path.normcase(str(lock_path.resolve()))
    held_map: dict[str, int] = getattr(_LOCK_TLS, "held_map", None) or {}
    if held_map.get(lock_key, 0) > 0:
        held_map[lock_key] = held_map[lock_key] + 1
        _LOCK_TLS.held_map = held_map
        try:
            yield lock_path
        finally:
            held_map[lock_key] = held_map[lock_key] - 1
            if held_map[lock_key] <= 0:
                held_map.pop(lock_key, None)
        return

    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.fstat(fd).st_size == 0:
            os.write(fd, b" ")
        deadline = time.monotonic() + max(0.1, float(timeout_sec))
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"STATE_LOCK_TIMEOUT: 获取跨进程文件锁 {lock_path} 超时 ({timeout_sec}s): {exc}") from exc
                time.sleep(max(0.005, float(poll_interval)))

        held_map[lock_key] = 1
        _LOCK_TLS.held_map = held_map
        try:
            yield lock_path
        finally:
            held_map.pop(lock_key, None)
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
    finally:
        os.close(fd)


def _atomic_write_text(path: Path, text: str) -> None:
    """原子落盘写入：先写同目录临时文件再 os.replace，杜绝急停/中断导致 JSON 或大屏 HTML 半截损坏。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except Exception:
                pass
        raise


def _as_str_list(val: Any) -> list[str]:
    """安全将外部字段规整为字符串列表，杜绝 str 被 list() 拆成单字符数组绕过校验。"""
    if val is None:
        return []
    if isinstance(val, str):
        s = val.strip()
        return [s] if s else []
    if isinstance(val, (list, tuple)):
        return [str(x) for x in val if x is not None and str(x).strip()]
    return [str(val)]


def _safe_float(val: Any, default: float = 0.0) -> float:
    """安全将外部字段转为有限浮点数（拒绝 bool / NaN / Inf / 非数字字符串）。"""
    if isinstance(val, bool) or val is None:
        return default
    try:
        num = float(val)
        return num if math.isfinite(num) else default
    except (TypeError, ValueError):
        return default


def _safe_nonneg_int(val: Any, default: int = 0) -> int:
    """安全将外部字段转为非负整数（拒绝 bool / NaN / Inf / 非数字字符串）。"""
    if isinstance(val, bool) or val is None:
        return default
    try:
        num = float(val)
        if not math.isfinite(num):
            return default
        return max(0, int(num))
    except (TypeError, ValueError):
        return default


def _normalize_state_containers(st: dict[str, Any]) -> dict[str, Any]:
    """将 state 中的轮次、12 个顶层列表字段及外援线程字典规整为安全容器（防御 JSON null 或畸形类型）。"""
    if st.get("research_iteration") is None or isinstance(st.get("research_iteration"), bool):
        st["research_iteration"] = 1
    else:
        st["research_iteration"] = max(1, _safe_nonneg_int(st.get("research_iteration"), 1) or 1)
    for list_k in ("agents", "experiments", "papers", "paper_taxonomy", "audits", "external_consults", "handoffs", "archived_agents", "killed_ideas", "stage_rewinds", "chief_chat", "logs", "checkpoints"):
        if not isinstance(st.get(list_k), list):
            st[list_k] = []
    if not isinstance(st.get("external_expert_threads"), dict):
        st["external_expert_threads"] = {}
    if not isinstance(st.get("external_expert_running"), dict):
        st["external_expert_running"] = {}
    if not isinstance(st.get("perf_locked_hashes"), dict):
        st["perf_locked_hashes"] = {}
    if not str(st.get("external_expert_model") or "").strip():
        st["external_expert_model"] = "gpt-6.3-astra"
    raw_ext_eff = str(st.get("external_expert_effort") or "").strip().lower()
    if raw_ext_eff not in ("low", "medium", "high", "xhigh", "max", "ultra", "persistent"):
        st["external_expert_effort"] = "high"
    else:
        st["external_expert_effort"] = raw_ext_eff
    return st


def _maybe_log_compaction_alert(state: dict[str, Any], ag: dict[str, Any], hv: dict[str, Any], tpath: str) -> None:
    if hv.get("compaction_detected") and not ag.get("compaction_alert_logged"):
        ag["compaction_alert_logged"] = True
        append_log(
            state,
            category="HANDOFF",
            severity="BLOCKER",
            actor_label="极简守护层（压缩掉崖哨兵）",
            target_label=display_name(ag),
            action="COMPACTION_LEAK_DETECTED",
            actor_context_pct=_safe_float(hv.get("context_pct"), 0.0),
            detail=f"检测到 {display_name(ag)} 的 transcript.jsonl 发生 >30% 平台隐式有损压缩，请立即核查上下文完整性并安排交接换代！",
            verdict="COMPACTION_ALERT",
            evidence_refs=[ag["agent_id"], str(ag.get("conversation_id") or ""), tpath],
        )


def resolve_transcript_path(conversation_id: str) -> str:
    """根据真实 Antigravity Subagent conversationId 自动定位本机 transcript.jsonl（兼容 antigravity 与 legacy jetski 目录，防御路径穿越）。"""
    cid = str(conversation_id or "").strip()
    if not cid or ".." in cid or "/" in cid or "\\" in cid or ":" in cid:
        return ""
    for root_name in ("antigravity", "jetski"):
        candidate = Path.home() / ".gemini" / root_name / "brain" / cid / ".system_generated" / "logs" / "transcript.jsonl"
        if candidate.is_file():
            return str(candidate)
    return ""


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
        if conv_id and ".." not in conv_id and "/" not in conv_id and "\\" not in conv_id and ":" not in conv_id:
            for root_name in ("antigravity", "jetski"):
                candidate_dir = Path.home() / ".gemini" / root_name / "brain" / conv_id
                if candidate_dir.is_dir():
                    return candidate_dir / "xinquan_research_ecosystem.html"
    return WORKSPACE_MIRROR_HTML


DEFAULT_ARTIFACT_HTML = resolve_artifact_html_path()

STAGE_ORDER = [
    "SURVEY",
    "IDEA_DESIGN",
    "EXP_PLAN",
    "CODE_IMPL",
    "PERF_OPT",
    "EXP_EXECUTION",
    "VERIFY_CONCLUDE",
]
STAGE_INDEX = {
    "IDLE": 0,
    "SURVEY": 1,
    "IDEA_DESIGN": 2,
    "EXP_PLAN": 3,
    "CODE_IMPL": 4,
    "PERF_OPT": 5,
    "EXP_EXECUTION": 6,
    "VERIFY_CONCLUDE": 7,
}
PRE_EXECUTION_STAGES = {"IDLE", "SURVEY", "IDEA_DESIGN", "EXP_PLAN"}
PER_EXPERIMENT_STAGES = {"CODE_IMPL", "PERF_OPT", "EXP_EXECUTION"}

# 跨阶段全局治理角色（仅指挥、交接审核、档案沉淀；绝不越权承担具体阶段的科研执行任务）
GOVERNANCE_ROLES = {"chief_director", "handoff_auditor", "archivist_scribe"}
SINGLETON_ROLES = {"chief_director"}
KILLED_EXPERIMENT_STATUSES = {"KILLED_BY_REWIND", "KILLED_BRANCH", "TERMINATED", "ARCHIVED"}

# 各阶段出口独立审核官（用于多轮严审状态核验）
STAGE_AUDITOR_ROLES: dict[str, tuple[str, ...]] = {
    "SURVEY": ("baseline_inspector",),
    "IDEA_DESIGN": ("idea_redteam_reviewer",),
    "EXP_PLAN": ("plan_fairness_auditor",),
    "CODE_IMPL": ("code_auditor",),
    "PERF_OPT": ("perf_equiv_auditor",),
    "EXP_EXECUTION": ("experiment_auditor",),
    "VERIFY_CONCLUDE": ("result_verifier",),
}
VALID_AUDIT_VERDICTS = {"PASS", "VETO_BLOCKER", "REJECT"}
EXTERNAL_EXPERT_LIFECYCLE_EXEMPT = True
EXTERNAL_GATE_REVIEW_KINDS = {
    "SURVEY_REVIEW",
    "IDEA_REVIEW",
    "PLAN_REVIEW",
    "CODE_REVIEW",
    "PERF_OPT_REVIEW",
    "CONFIG_REVIEW",
    "RUN_AUDIT_REVIEW",
    "FINAL_REVIEW",
}
EXTERNAL_MANDATORY_STAGES = {
    "SURVEY",
    "IDEA_DESIGN",
    "EXP_PLAN",
    "CODE_IMPL",
    "PERF_OPT",
    "EXP_EXECUTION",
    "VERIFY_CONCLUDE",
}
EXTERNAL_OPTIONAL_STAGES = {"IDLE"}
EXTERNAL_MAX_REVISE_ROUNDS = 10
GOVERNANCE_PAIR_POOL_SIZE = 3   # 默认常备 3 对并行池（3 位工作交接审核员 + 3 位学术档案与沉淀编纂员）
EXTERNAL_EXPERT_POOL_SIZE = 3   # 默认常备 3 个并发蓝色常驻联网外援槽位（Codex #1/#2/#3）
EXTERNAL_GATE_REQUIRED_SLOTS: tuple[int, ...] = (1, 2, 3)  # 出口闸门 3 槽位分片并行审查 + 3/3 全票通过硬锁

# 七阶段严格专职子 Agent 隔离表：每个专业角色仅归属唯一阶段，严禁跨阶段混用！
STAGE_DEDICATED_ROLES: dict[str, tuple[str, ...]] = {
    "IDLE": (),
    "SURVEY": ("literature_scout", "survey_synthesizer", "baseline_inspector"),
    "IDEA_DESIGN": ("theory_architect", "idea_redteam_reviewer"),
    "EXP_PLAN": ("experiment_designer", "plan_fairness_auditor"),
    "CODE_IMPL": ("research_engineer", "code_auditor"),
    "PERF_OPT": ("perf_kernel_engineer", "perf_equiv_auditor"),
    "EXP_EXECUTION": ("exp_runner", "experiment_auditor"),
    "VERIFY_CONCLUDE": ("result_verifier", "paper_writer"),
}

STAGE_ALLOWED_ROLES: dict[str, set[str]] = {
    st: (set(roles) | GOVERNANCE_ROLES) for st, roles in STAGE_DEDICATED_ROLES.items()
}

EXECUTION_ONLY_ROLES = (
    set(STAGE_DEDICATED_ROLES["CODE_IMPL"])
    | set(STAGE_DEDICATED_ROLES["PERF_OPT"])
    | set(STAGE_DEDICATED_ROLES["EXP_EXECUTION"])
    | {"experiment_operator"}
)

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
        "mission": "同级平铺架构下的唯一独立科研主管子会话：专注科研战略决策、七阶段门控、失败斩杀回退决策与下属调度令起草；满 70% 经 10 闸 6 红线换代 Gen-(N+1)，回收旧代绝不误杀在岗科研下属。",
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
        "tag": "波次封存与斩杀尸检 · high",
        "effort": "high",
        "mission": "核验并编纂退役波次智能体的真实人生轨迹与人生总结入沉淀库（拒绝空洞占位模板），并在实验触发 Kill Gate 斩杀 Idea 回退阶段时编纂不可篡改的《斩杀尸检报告》防止失忆重踩旧坑。",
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
    # ── 阶段 4 · CODE_IMPL（Golden Reference 算法实现与代码严审，2 专职角色，强制绑定 experiment_id）──
    "research_engineer": {
        "role_name": "算法实现工程师",
        "subagent_type": "xq_research_engineer",
        "owner_stage": "CODE_IMPL",
        "stage_label": "阶段4专属",
        "tag": "参考实现与探针 · high",
        "effort": "high",
        "mission": "仅限阶段 4 (CODE_IMPL) 按实验组动态拉起：实现数学正确、零泄漏的 Golden Reference 代码与 2 步健康探针并锁定参考数值快照，过审后交阶段 5 极致提速。",
    },
    "code_auditor": {
        "role_name": "代码审核员",
        "subagent_type": "xq_code_auditor",
        "owner_stage": "CODE_IMPL",
        "stage_label": "阶段4专属",
        "tag": "正确性代码闸 · high",
        "effort": "high",
        "mission": "仅限阶段 4 (CODE_IMPL) 按实验组动态拉起（每组至少 1 名，可按模块/维度通过 scope_tag 并行多开）：逐行核查 Golden Reference 代码、数值精度、缩放地板与数据零泄漏，拥有一票否决权。",
    },
    # ── 阶段 5 · PERF_OPT（训练速度极致压缩与算子优化，2 专职角色，强制绑定 experiment_id）──
    "perf_kernel_engineer": {
        "role_name": "性能与算子优化工程师",
        "subagent_type": "xq_perf_kernel_engineer",
        "owner_stage": "PERF_OPT",
        "stage_label": "阶段5专属",
        "tag": "融合算子与极限提速 · high",
        "effort": "high",
        "mission": "仅限阶段 5 (PERF_OPT) 按实验组动态拉起：执行 Profiler/Roofline 定位，编写自定义融合算子（Triton/CUDA/Ascend C/Graph/编译/IO 优化）并保持数值等价，把训练速度拉满。",
    },
    "perf_equiv_auditor": {
        "role_name": "等价性与性能真实性严审官",
        "subagent_type": "xq_perf_equiv_auditor",
        "owner_stage": "PERF_OPT",
        "stage_label": "阶段5专属",
        "tag": "等价与Roofline闸 · high",
        "effort": "high",
        "mission": "仅限阶段 5 (PERF_OPT) 按实验组动态拉起（每组至少 1 名，可按算子/维度通过 scope_tag 并行多开）：独立核验与 Golden Reference 数值等价、反作弊计时、基线同等加速公平与 Roofline 榨干程度，未拉满坚决打回。",
    },
    # ── 阶段 6 · EXP_EXECUTION（正式实验执行与公平监控，2 专职角色，强制绑定 experiment_id）──
    "exp_runner": {
        "role_name": "实验执行与监控员",
        "subagent_type": "xq_exp_runner",
        "owner_stage": "EXP_EXECUTION",
        "stage_label": "阶段6专属",
        "tag": "正式实验执行 · high",
        "effort": "high",
        "mission": "仅限阶段 6 (EXP_EXECUTION) 按实验组动态拉起：使用阶段 5 锁定 SHA-256 指纹的极致提速代码运行正式多 seed 实验并保存完整日志，严禁中途私改算子。",
    },
    "experiment_auditor": {
        "role_name": "执行公平审核员",
        "subagent_type": "xq_experiment_auditor",
        "owner_stage": "EXP_EXECUTION",
        "stage_label": "阶段6专属",
        "tag": "实验专属执行闸 · high",
        "effort": "high",
        "mission": "仅限阶段 6 (EXP_EXECUTION) 按实验组动态拉起（每组至少 1 名，可按维度通过 scope_tag 并行多开）：审核实际运行配置 diff、阶段 5 算子指纹未篡改、公平性并实时监测 Kill Criteria（越线立即呈报止损），拥有一票否决权。",
    },
    # ── 阶段 7 · VERIFY_CONCLUDE（统计验真、消融与结题，2 专职角色）──
    "result_verifier": {
        "role_name": "统计与结果验真员",
        "subagent_type": "xq_result_verifier",
        "owner_stage": "VERIFY_CONCLUDE",
        "stage_label": "阶段7专属",
        "tag": "原始日志统计验真 · high",
        "effort": "high",
        "mission": "仅限阶段 7 (VERIFY_CONCLUDE)：从原始逐条 JSONL/训练日志独立重算多 seed 均值/方差/置信区间与显著性检验，终判是否触发 Kill Criteria 并拦截假阳性，拥有一票否决权。",
    },
    "paper_writer": {
        "role_name": "顶会论文与实验报告编纂员",
        "subagent_type": "xq_paper_writer",
        "owner_stage": "VERIFY_CONCLUDE",
        "stage_label": "阶段7专属",
        "tag": "论文与结题编纂 · high",
        "effort": "high",
        "mission": "仅限阶段 7 (VERIFY_CONCLUDE)：严格基于统计与结果验真员 PASS 的原始数据与已接收文献白名单撰写顶会级论文/实验结题报告，严禁夸大与无出处数字。",
    },
}


def now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def mk_id(prefix: str) -> str:
    raw = f"{prefix}-{datetime.now(timezone.utc).timestamp()}-{os.urandom(4).hex()}"
    return f"{prefix}-{hashlib.sha1(raw.encode()).hexdigest()[:6].upper()}"


def ensure_dirs() -> None:
    for d in (RUNTIME_DIR, CHECKPOINTS_DIR, PAPER_VAULT_DIR, VAULT_DIR, DELIVERABLES_DIR, EXTERNAL_JOBS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def normalize_path(uri_or_path: str) -> Optional[Path]:
    if not uri_or_path:
        return None
    from urllib.parse import unquote

    s = str(uri_or_path).strip()
    is_file_uri = s.startswith("file://")
    for prefix in ("devbox://", "file://"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    if is_file_uri:
        s = unquote(s)
        # Windows file:///C:/... 剥离 file:// 后会多出前导 '/'，需还原为 C:/...
        if re.match(r"^/[A-Za-z]:[/\\]", s):
            s = s[1:]
    p = Path(s)
    return p if p.exists() else None


def _summarize_tool_args(args: Any) -> str:
    """从 Antigravity 原生 tool_calls.args 中提取简明可读摘要（兼容 JSON 字符串编码的参数字典）。"""
    if isinstance(args, str) and args.lstrip().startswith("{"):
        try:
            args = json.loads(args)
        except Exception:
            pass
    if not isinstance(args, dict):
        return str(args or "")[:80]
    for k in ("toolSummary", "focus", "Path", "query", "Role", "TypeName", "Action", "CommandLine", "Description"):
        v = args.get(k)
        if v is not None and str(v).strip():
            s = str(v).strip()
            if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
                try:
                    s = str(json.loads(s))
                except Exception:
                    s = s.strip('"')
            return s.replace("\n", " ")[:90]
    return ""


DEFAULT_CONTEXT_LIMIT_TOKENS = 512_000
TIERED_CONTEXT_LIMIT_TOKENS = 128_000


def resolve_context_limit_tokens(model: str = "", override: Optional[int] = None) -> int:
    """
    依据实测 Antigravity 平台压缩水位动态解析模型可用上下文总长：
    - 显式传入有效正整数 override 时优先尊重；
    - 本机 transcript.jsonl 实测 `gemini-4-hydrogen-tiered-*` / `gpt-oss-*` 压缩中位 ~100K–194K，采用 128,000；
    - 其余 `gemini-4-neon` / `gemini-4-carbon` / `gemini-4-hydrogen` / `gemini-helium` 等实测均在 ~512K 触发平台自动压缩，
      采用 512,000（70% 换代线 = 358,400，既能完整读多篇论文又不至于晚于平台隐式压缩才预警）。
    """
    if override is not None and not isinstance(override, bool):
        try:
            ov = int(override)
            if ov > 0:
                return ov
        except (TypeError, ValueError):
            pass
    m = str(model or "").strip().lower()
    if "tiered" in m or "gpt-oss" in m:
        return TIERED_CONTEXT_LIMIT_TOKENS
    return DEFAULT_CONTEXT_LIMIT_TOKENS


def harvest_transcript(transcript_uri: str, context_limit_tokens: Optional[int] = None) -> dict[str, Any]:
    """
    真实解析 Antigravity 后台子会话的 transcript.jsonl，优先读取原生精确数据：
    1. 精确 API Token：直接读取最新 PLANNER_RESPONSE 的 input_tokens + cache_read_tokens + output_tokens
       （并监测是否存在 >30% 的平台意外有损压缩掉崖 compaction_detected）；无原生字段时回退字符保守估算；
    2. 原生结构化工具调用：直接解析 PLANNER_RESPONSE.tool_calls 数组（完整覆盖 read_file/write_file/edit_file/
       run_command/search_web/call_mcp_tool 等全部现代工具），并保留最新 25 条（而非最早 25 条）；
    3. 关键文本摘录（便于大屏检查真实工作轨迹）。
    """
    p = normalize_path(transcript_uri)
    if p is None or not p.is_file():
        return {
            "found": False,
            "path": str(transcript_uri or ""),
            "bytes": 0,
            "lines": 0,
            "estimated_tokens": 0,
            "token_source": "none",
            "model": "",
            "compaction_detected": False,
            "context_pct": 0.0,
            "tool_calls": [],
            "excerpt_lines": [],
        }

    total_bytes = p.stat().st_size
    lines_count = 0
    total_chars = 0
    tool_calls: list[dict[str, str]] = []
    excerpt_lines: list[str] = []
    latest_api_tokens = 0
    peak_api_tokens = 0
    compaction_detected = False
    latest_model = ""

    known_tools = {
        "run_command", "read_file", "write_file", "edit_file", "search_web",
        "call_mcp_tool", "list_resources", "read_resource",
        "invoke_subagent", "send_message", "manage_subagents", "define_subagent",
        "manage_task", "schedule", "run_workflow",
        "view_file", "write_to_file", "replace_file_content",
        "google_search", "google:browse", "find_by_name", "grep_search",
    }

    def _safe_int(v: Any) -> int:
        if isinstance(v, bool) or v is None:
            return 0
        try:
            return max(0, int(v))
        except (TypeError, ValueError):
            return 0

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
                if not isinstance(obj, dict):
                    continue

                ts = str(obj.get("timestamp") or obj.get("created_at") or "")[:19]

                # 1. 原生 PLANNER_RESPONSE：精确 API Token + 结构化 tool_calls 数组
                if obj.get("type") == "PLANNER_RESPONSE" or any(
                    k in obj for k in ("input_tokens", "cache_read_tokens", "output_tokens")
                ):
                    if obj.get("model"):
                        latest_model = str(obj["model"])
                    step_tok = (
                        _safe_int(obj.get("input_tokens"))
                        + _safe_int(obj.get("cache_read_tokens"))
                        + _safe_int(obj.get("output_tokens"))
                    )
                    if step_tok > 0:
                        if peak_api_tokens >= 15000 and step_tok < peak_api_tokens * 0.7:
                            compaction_detected = True
                        if step_tok > peak_api_tokens:
                            peak_api_tokens = step_tok
                        latest_api_tokens = step_tok

                raw_tcs = obj.get("tool_calls")
                if isinstance(raw_tcs, list) and raw_tcs:
                    for tc in raw_tcs:
                        if isinstance(tc, dict):
                            tname = str(tc.get("name") or tc.get("tool_name") or tc.get("toolName") or "").strip()
                            if tname:
                                tool_calls.append({
                                    "tool": tname,
                                    "summary": _summarize_tool_args(tc.get("args") or tc.get("arguments")),
                                    "timestamp": ts,
                                })
                        elif isinstance(tc, str) and tc.strip():
                            tool_calls.append({"tool": tc.strip()[:40], "summary": "", "timestamp": ts})
                else:
                    # 兼容旧版单事件工具格式（严禁将 CHECKPOINT/SYSTEM_MESSAGE 等非工具事件的 name 字段误采为假工具！）
                    ev_type = str(obj.get("type") or "").upper()
                    matched_top = False
                    if ev_type not in ("CHECKPOINT", "SYSTEM_MESSAGE", "USER_INPUT", "ERROR_MESSAGE", "PLANNER_RESPONSE"):
                        for key in ("tool_name", "toolName", "name", "function_name"):
                            val = obj.get(key)
                            if isinstance(val, str) and val and (key != "name" or val in known_tools) and val not in ("user", "model", "assistant", "system"):
                                summary = str(obj.get("toolSummary") or obj.get("toolAction") or obj.get("summary") or "")[:100]
                                tool_calls.append({"tool": val, "summary": summary, "timestamp": ts})
                                matched_top = True
                                break
                        if not matched_top:
                            blob = json.dumps(obj, ensure_ascii=False)
                            for m in re.finditer(r'"(?:tool_name|toolName|functionCall|name)"\s*:\s*"([a-zA-Z0-9_:-]{3,40})"', blob):
                                tname = m.group(1)
                                if tname in known_tools:
                                    tool_calls.append({"tool": tname, "summary": "", "timestamp": ts})

                # 收集简洁可读行摘录
                role = obj.get("role") or obj.get("type") or obj.get("kind") or ""
                text = obj.get("text") or obj.get("content") or obj.get("message") or ""
                if isinstance(text, str) and text.strip():
                    excerpt_lines.append(f"[{role or 'event'}] {text.strip()[:220]}")
                elif len(excerpt_lines) < 12:
                    excerpt_lines.append(json.dumps(obj, ensure_ascii=False)[:220])
    except Exception:
        pass

    if latest_api_tokens > 0:
        est_tokens = latest_api_tokens
        token_source = "exact_api"
    else:
        # 无原生 token 字段时按约 3.2 字符 ≈ 1 token 保守估算
        est_tokens = max(600, int(total_chars / 3.2))
        token_source = "char_estimate_fallback"

    limit = resolve_context_limit_tokens(latest_model, context_limit_tokens)
    pct = round(min(100.0, (est_tokens / limit) * 100.0), 1)
    recent_tools = tool_calls[-25:]

    return {
        "found": True,
        "path": str(p),
        "bytes": total_bytes,
        "lines": lines_count,
        "estimated_tokens": est_tokens,
        "context_limit_tokens": limit,
        "token_source": token_source,
        "model": latest_model,
        "compaction_detected": compaction_detected,
        "context_pct": pct,
        "tool_calls": recent_tools,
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
        "version": "v13.0_7stage_perf_opt_web_codex",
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
        "paper_taxonomy": [],
        "audits": [],
        "external_consults": [],
        "external_expert_model": "gpt-6.3-astra",
        "external_expert_effort": "high",
        "external_expert_threads": {},
        "external_expert_running": {},
        "perf_locked_hashes": {},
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


def load_state(*, auto_sanitize: bool = True) -> dict[str, Any]:
    ensure_dirs()
    with state_file_lock():
        if STATE_FILE.is_file():
            st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if not isinstance(st, dict):
                st = create_empty_state()
            _normalize_state_containers(st)
            if auto_sanitize:
                curr_stage = st.get("research_stage", "IDLE")
                allowed = STAGE_ALLOWED_ROLES.get(curr_stage, GOVERNANCE_ROLES)
                has_stale = any(
                    (not isinstance(a, dict))
                    or (a.get("role_id", "") not in allowed)
                    or (a.get("status") == "FROZEN_KILLED")
                    or (a.get("live_state") == "killed")
                    for a in st.get("agents", [])
                )
                if has_stale:
                    sanitize_stage_agents(
                        st,
                        reason=f"load_state 自动按 v13.0 隔离规则归档阶段 {curr_stage} 的跨阶段遗留与已急停旧节点",
                    )
            return st
        st = create_empty_state()
        save_state(st)
        return st


def save_state(state: dict[str, Any]) -> None:
    ensure_dirs()
    with state_file_lock():
        state["updated_at"] = now_ts()
        _atomic_write_text(STATE_FILE, json.dumps(state, ensure_ascii=False, indent=2))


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
    seq = max((_safe_nonneg_int(l.get("seq"), 0) for l in state.get("logs", []) if isinstance(l, dict)), default=0) + 1
    rec = {
        "seq": seq,
        "log_id": f"LOG-{seq:04d}",
        "timestamp": now_ts(),
        "category": category,
        "severity": severity,
        "action": action,
        "actor_label": actor_label,
        "target_label": target_label,
        "actor_context_pct": round(_safe_float(actor_context_pct, 0.0), 1),
        "detail": detail,
        "verdict": verdict,
        "evidence_refs": list(evidence_refs or []),
    }
    state["logs"].append(rec)
    return rec


def create_checkpoint(state: dict[str, Any], label: str, trigger: str = "TURN_SNAPSHOT") -> dict[str, Any]:
    ensure_dirs()
    seq = max((_safe_nonneg_int(c.get("seq"), 0) for c in state.get("checkpoints", []) if isinstance(c, dict)), default=0) + 1
    cp_id = f"CP-{seq:03d}"
    snap = copy.deepcopy({k: v for k, v in state.items() if k != "checkpoints"})
    cp_file = CHECKPOINTS_DIR / f"{cp_id}.json"
    _atomic_write_text(cp_file, json.dumps(snap, ensure_ascii=False, indent=2))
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
            "external_consults": len(state.get("external_consults", [])),
            "handoffs": len(state["handoffs"]),
            "archived": len(state["archived_agents"]),
            "killed_ideas": len(state.get("killed_ideas", [])),
            "stage_rewinds": len(state.get("stage_rewinds", [])),
            "chat_turns": len(state["chief_chat"]),
        },
    }
    state["checkpoints"].append(meta)
    return meta


def rollback_checkpoint(
    state: dict[str, Any],
    checkpoint_id: str,
    *,
    auto_sanitize: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    """
    真实回溯到指定时间节点快照，并返回「快照之后新建的真实 Subagent conversationId 列表」
    以便守护层立即用 manage_subagents(kill) 终止多余会话（绝不终止外层主会话）！
    开启 auto_sanitize=True（默认）时，若回溯目标是旧版 v10/v11 快照，会自动清理跨阶段遗留与失效旧节点入沉淀库，
    防止回溯 CP-022 等历史快照后把基线纠察员/旧侦察员复活到当前阶段画布！
    """
    target = next((c for c in state.get("checkpoints", []) if isinstance(c, dict) and c.get("checkpoint_id") == checkpoint_id), None)
    if not target:
        raise ValueError(f"CHECKPOINT_NOT_FOUND: {checkpoint_id}")
    raw_cp_file = target.get("file")
    cp_file = Path(raw_cp_file) if raw_cp_file else (CHECKPOINTS_DIR / f"{checkpoint_id}.json")
    if not cp_file.is_file():
        fallback = CHECKPOINTS_DIR / f"{checkpoint_id}.json"
        if fallback.is_file():
            cp_file = fallback
        else:
            raise FileNotFoundError(f"CHECKPOINT_FILE_MISSING: {cp_file} (fallback {fallback} also missing)")

    old_cids = {a.get("conversation_id") for a in state.get("agents", []) if isinstance(a, dict) and a.get("conversation_id")}
    restored = json.loads(cp_file.read_text(encoding="utf-8"))
    if not isinstance(restored, dict):
        raise ValueError(f"CHECKPOINT_CORRUPTED: {cp_file} 根节点不是 JSON 对象！")
    _normalize_state_containers(restored)
    # 快照若在 Codex 并发运行途中拍下，回溯时必须清理残留 RUNNING 心跳，杜绝幽灵流动蓝线
    restored["external_expert_running"] = {}
    curr_router_cid = str(state.get("router_conversation_id") or "").strip()
    curr_artifact_dir = str(state.get("artifact_dir") or "").strip()
    new_cids = {a.get("conversation_id") for a in restored.get("agents", []) if isinstance(a, dict) and a.get("conversation_id")}
    protected = {
        curr_router_cid,
        str(restored.get("router_conversation_id") or restored.get("chief_conversation_id") or ""),
    }
    protected.discard("")
    if curr_router_cid:
        restored["router_conversation_id"] = curr_router_cid
    if curr_artifact_dir:
        restored["artifact_dir"] = curr_artifact_dir
    cids_to_kill = sorted(cid for cid in (old_cids - new_cids) if cid and cid not in protected)

    idx = next(i for i, c in enumerate(state["checkpoints"]) if isinstance(c, dict) and c.get("checkpoint_id") == checkpoint_id)
    restored["checkpoints"] = state["checkpoints"][: idx + 1]
    append_log(
        restored,
        category="TIME_TRAVEL",
        severity="MAJOR",
        actor_label="最高权限用户（你）",
        target_label=checkpoint_id,
        action="CHECKPOINT_ROLLED_BACK",
        detail=f"时间节点回溯至 [{checkpoint_id}]《{target.get('label', '')}》，需终止多余真实子会话 {len(cids_to_kill)} 个。",
        verdict="ROLLED_BACK",
        evidence_refs=[checkpoint_id, *cids_to_kill],
    )
    if auto_sanitize:
        _, extra_kills = sanitize_stage_agents(
            restored,
            reason=f"回溯快照 {checkpoint_id} 后自动按 v13.0 隔离规则清理旧阶段遗留与失效节点",
            save=False,
        )
        cids_to_kill = sorted(set(cids_to_kill) | set(extra_kills))
    else:
        _sync_active_chief_pointers(restored)
    save_state(restored)
    return restored, cids_to_kill


def _sync_active_chief_pointers(state: dict[str, Any]) -> None:
    """保持 state['active_chief_*'] 与当前活跃池中唯一科研主管严格同步，避免残留已归档/已急停指针。"""
    active_chief = next(
        (
            a for a in state.get("agents", [])
            if isinstance(a, dict)
            and a.get("role_id") == "chief_director"
            and a.get("status") not in ("ARCHIVED", "FROZEN_KILLED")
            and a.get("live_state") != "killed"
        ),
        None,
    )
    if active_chief:
        state["active_chief_agent_id"] = active_chief["agent_id"]
        state["active_chief_conversation_id"] = active_chief.get("conversation_id", "")
        state["chief_generation"] = max(1, _safe_nonneg_int(active_chief.get("generation"), 1) or 1)
    else:
        state["active_chief_agent_id"] = ""
        state["active_chief_conversation_id"] = ""


def _validate_real_life_summary(life_summary: Optional[dict[str, Any]]) -> dict[str, Any]:
    """校验归档人生总结必须为真实有内容的沉淀（严禁空字段或占位模板灌水入沉淀库）。"""
    if not isinstance(life_summary, dict):
        raise ValueError("LIFE_SUMMARY_INCOMPLETE: 必须提供结构化 life_summary 字典！")
    cc = [x.strip() for x in _as_str_list(life_summary.get("core_contributions")) if x.strip()]
    mr = [x.strip() for x in _as_str_list(life_summary.get("mistakes_and_reflections")) if x.strip()]
    ad = [x.strip() for x in _as_str_list(life_summary.get("advice_to_successor")) if x.strip()]
    di = [x.strip() for x in _as_str_list(life_summary.get("defects_intercepted")) if x.strip()]
    missing = []
    if not cc:
        missing.append("core_contributions")
    if not mr:
        missing.append("mistakes_and_reflections")
    if not ad:
        missing.append("advice_to_successor")
    if missing:
        raise ValueError(f"LIFE_SUMMARY_INCOMPLETE: 人生总结缺少真实必填项 {missing}，严禁空模板入沉淀库！")
    joined = "\n".join(cc + mr + ad)
    if "阶段切换/回退自动归档" in joined:
        raise ValueError("LIFE_SUMMARY_BOILERPLATE_FORBIDDEN: 严禁使用系统自动占位模板充当真实人生总结！")
    return {
        "core_contributions": cc,
        "defects_intercepted": di,
        "mistakes_and_reflections": mr,
        "advice_to_successor": ad,
        "final_context_pct": _safe_float(life_summary.get("final_context_pct"), 0.0),
        "total_tasks_handled": _safe_nonneg_int(life_summary.get("total_tasks_handled"), 0),
        "total_audits_or_vetoes": _safe_nonneg_int(life_summary.get("total_audits_or_vetoes"), 0),
    }


def _archive_agent_to_vault(
    state: dict[str, Any],
    ag: dict[str, Any],
    *,
    reason: str,
    handoff_id: str,
    successor_id: str = "",
    life_summary: Optional[dict[str, Any]] = None,
    archived_by: str = "系统阶段/治理自动归档",
) -> str:
    """内部辅助（仅限阶段推进/回退/急停/清理/接管等系统迁移调用；业务完工退役请务必调用公开接口 retire_completed_agent()！）。"""
    ensure_dirs()
    archived = copy.deepcopy(ag)
    archived["status"] = "ARCHIVED"
    archived["live_state"] = "archived"
    archived["archived_at"] = now_ts()
    archived["archived_by"] = archived_by
    archived["archived_in_stage"] = state.get("research_stage", "IDLE")
    iter_no = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    archived["archived_in_iteration"] = iter_no
    archived["successor_id"] = successor_id
    archived["handoff_id"] = handoff_id
    if life_summary is not None:
        archived["life_summary"] = copy.deepcopy(life_summary)
    else:
        archived.setdefault(
            "life_summary",
            {
                "core_contributions": [reason],
                "defects_intercepted": [],
                "mistakes_and_reflections": [f"系统阶段/迁移归档：{reason}"],
                "advice_to_successor": ["严格遵守当前阶段专职角色边界，启动前先核阅沉淀库与已斩杀 Idea 尸检报告。"],
                "final_context_pct": _safe_float(ag.get("context_pct"), 0.0),
                "total_tasks_handled": len(ag.get("io_records") if isinstance(ag.get("io_records"), list) else []),
                "total_audits_or_vetoes": 0,
            },
        )
    ag_gen = max(1, _safe_nonneg_int(ag.get("generation"), 1) or 1)
    safe_tag = re.sub(r"[^A-Za-z0-9_-]", "_", f"{ag['agent_id']}_iter{iter_no}_gen{ag_gen}_{handoff_id}")
    vf = VAULT_DIR / f"{safe_tag}.json"
    _atomic_write_text(vf, json.dumps(archived, ensure_ascii=False, indent=2))
    archived["vault_file"] = str(vf)
    state.setdefault("archived_agents", []).insert(0, archived)
    return str(ag.get("conversation_id") or "")


def _is_agent_active(ag: dict[str, Any]) -> bool:
    return (
        ag.get("status") not in ("FROZEN_KILLED", "ARCHIVED")
        and ag.get("live_state") not in ("killed", "archived")
    )


def _norm_module_target(val: Any) -> str:
    """规范化 module_target 路径分隔符与 ./ 冗余前缀，避免 Windows/POSIX 写法差异绕过血脉锁。"""
    s = str(val or "").strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    s = re.sub(r"/{2,}", "/", s).rstrip("/")
    return s


def _sha256_file_prefix(path: Path, prefix_len: int = 12, chunk_size: int = 1024 * 1024) -> tuple[int, str]:
    """流式分块计算文件字节数与 SHA-256 前缀，杜绝大体积 checkpoint/safetensors 触发 OOM。"""
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            total += len(chunk)
            h.update(chunk)
    return total, h.hexdigest()[:prefix_len]


def _merge_disk_external_state(
    state: dict[str, Any],
    *,
    skip_running_slot: str = "",
    active_run_slot: str = "",
    active_run_token: str = "",
) -> None:
    """在持有 state_file_lock() 前提下，将磁盘最新外援记录/分槽线程/运行态/日志无损并入内存 state，彻底杜绝跨进程写丢！"""
    if not STATE_FILE.is_file():
        return
    try:
        disk_st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(disk_st, dict):
        return
    # 绝不将同目录下另一项目（不同 project_id）的历史外援记录串扰并入当前状态！
    mem_pid = str(state.get("project_id") or "")
    disk_pid = str(disk_st.get("project_id") or "")
    if mem_pid and disk_pid and mem_pid != disk_pid:
        return
    _normalize_state_containers(state)
    _normalize_state_containers(disk_st)

    # 1) external_consults 按 consult_id 去重合并（保留内存新增顺序 + 补回磁盘并发写入记录）
    mem_cids = {str(c.get("consult_id") or "") for c in state["external_consults"] if isinstance(c, dict) and c.get("consult_id")}
    missing_c = [
        c for c in disk_st["external_consults"]
        if isinstance(c, dict) and str(c.get("consult_id") or "") and str(c.get("consult_id") or "") not in mem_cids
    ]
    if missing_c:
        state["external_consults"].extend(missing_c)
        state["external_consults"].sort(key=lambda c: str(c.get("timestamp") or c.get("created_at") or "") if isinstance(c, dict) else "", reverse=True)

    # 2) external_expert_threads 按 (round, updated_at) 保留最新，绝不回滚高轮次裁定
    mem_threads = state["external_expert_threads"]
    for tk, dv in disk_st["external_expert_threads"].items():
        if not isinstance(dv, dict):
            continue
        mv = mem_threads.get(tk)
        if not isinstance(mv, dict):
            mem_threads[tk] = dv
            continue
        d_key = (_safe_nonneg_int(dv.get("round"), 0), str(dv.get("updated_at") or ""))
        m_key = (_safe_nonneg_int(mv.get("round"), 0), str(mv.get("updated_at") or ""))
        if d_key > m_key:
            mem_threads[tk] = dv

    # 3) external_expert_running 保留其他槽位运行态，及本槽位更新的 run_token
    mem_run = state["external_expert_running"]
    for dk, dv in disk_st["external_expert_running"].items():
        if not isinstance(dv, dict):
            continue
        if dk == skip_running_slot:
            d_tok = str(dv.get("run_token") or "")
            if active_run_token and d_tok and d_tok != active_run_token:
                mem_run[dk] = dv
            continue
        if dk == active_run_slot:
            continue
        if dk not in mem_run:
            mem_run[dk] = dv

    # 4) 补回磁盘并发写入的日志行（按 log_id 去重）
    mem_lids = {str(l.get("log_id") or "") for l in state["logs"] if isinstance(l, dict) and l.get("log_id")}
    missing_l = [
        l for l in disk_st["logs"]
        if isinstance(l, dict) and str(l.get("log_id") or "") and str(l.get("log_id") or "") not in mem_lids
    ]
    if missing_l:
        state["logs"].extend(missing_l)
        state["logs"].sort(key=lambda l: _safe_nonneg_int(l.get("seq"), 0) if isinstance(l, dict) else 0, reverse=True)


def _is_agent_handoff_locked(ag: dict[str, Any]) -> bool:
    thr = _safe_float(ag.get("handoff_threshold_pct"), 70.0) or 70.0
    return (
        _safe_float(ag.get("context_pct"), 0.0) >= thr
        or ag.get("status") in ("HANDOFF_REQUIRED", "HANDOFF_PREPARING", "HANDOFF_AUDITING", "HANDOFF_REVISION")
    )


def _record_governance_assignment(state: dict[str, Any], ag: dict[str, Any]) -> None:
    seq = _safe_nonneg_int(state.get("governance_rr_seq"), 0) + 1
    state["governance_rr_seq"] = seq
    ag["governance_dispatch_count"] = _safe_nonneg_int(ag.get("governance_dispatch_count"), 0) + 1
    ag["governance_last_seq"] = seq
    ag["last_governance_assigned_at"] = now_ts()


def get_governance_pool_status(state: dict[str, Any], role_id: str = "") -> list[dict[str, Any]]:
    """返回并行治理池（handoff_auditor / archivist_scribe）各席实时水位、忙闲态与派单计数（按最优推荐顺序排列）。"""
    clean_rid = str(role_id or "").strip()
    if clean_rid and clean_rid not in ("handoff_auditor", "archivist_scribe"):
        raise ValueError(f"INVALID_GOVERNANCE_ROLE: 仅支持 'handoff_auditor' 或 'archivist_scribe'（当前 {role_id!r}）！")
    roles = (clean_rid,) if clean_rid else ("handoff_auditor", "archivist_scribe")
    rows: list[dict[str, Any]] = []
    for ag in state.get("agents", []):
        if not isinstance(ag, dict):
            continue
        rid = str(ag.get("role_id") or "")
        if rid not in roles or not _is_agent_active(ag):
            continue
        io_cnt = len(ag.get("io_records") if isinstance(ag.get("io_records"), list) else [])
        disp_cnt = _safe_nonneg_int(ag.get("governance_dispatch_count"), 0)
        ctx_pct = _safe_float(ag.get("context_pct"), 0.0)
        live_st = str(ag.get("live_state") or "idle")
        over_70 = _is_agent_handoff_locked(ag)
        rows.append({
            "agent_id": str(ag.get("agent_id") or ""),
            "role_id": rid,
            "display_name": display_name(ag),
            "scope_tag": str(ag.get("scope_tag") or ""),
            "conversation_id": str(ag.get("conversation_id") or ""),
            "live_state": live_st,
            "status": str(ag.get("status") or "ACTIVE"),
            "context_pct": ctx_pct,
            "context_used_tokens": _safe_nonneg_int(ag.get("context_used_tokens"), 0),
            "io_count": io_cnt,
            "governance_dispatch_count": disp_cnt,
            "governance_last_seq": _safe_nonneg_int(ag.get("governance_last_seq"), 0),
            "last_governance_assigned_at": str(ag.get("last_governance_assigned_at") or ""),
            "eligible": not over_70,
            "_sort_key": (
                0 if rid == "handoff_auditor" else 1,
                1 if over_70 else 0,
                1 if live_st == "running" else 0,
                round(ctx_pct, 1),
                disp_cnt + io_cnt,
                _safe_nonneg_int(ag.get("governance_last_seq"), 0),
                str(ag.get("agent_id") or ""),
            ),
        })
    rows.sort(key=lambda x: x["_sort_key"])
    for r in rows:
        r.pop("_sort_key", None)
    return rows


def pick_governance_agent(
    state: dict[str, Any],
    role_id: str,
    *,
    exclude_ids: Optional[list[str] | set[str]] = None,
    exclude_conversation_ids: Optional[list[str] | set[str]] = None,
    allow_busy: bool = True,
    allow_over_70: bool = False,
) -> dict[str, Any]:
    """
    从并行治理池自动选出最闲、负载最低的一席（杜绝永远盯着 1 号席干到 70% 而 2/3 号看戏！）：
    优先级：1) 活跃且未达 70% 锁；2) idle 优先于 running；3) context_pct 最低；
    4) (governance_dispatch_count + io_count) 最少；5) 单调 governance_last_seq 最久（同秒真轮转）。
    """
    if role_id not in ("handoff_auditor", "archivist_scribe"):
        raise ValueError(f"INVALID_GOVERNANCE_ROLE: 仅支持 'handoff_auditor' 或 'archivist_scribe'（当前 {role_id!r}）！")
    ex_ids = {str(x).strip() for x in (exclude_ids or ()) if str(x or "").strip()}
    ex_cids = {str(x).strip() for x in (exclude_conversation_ids or ()) if str(x or "").strip()}

    cands: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    any_non_excluded = False
    all_busy = True
    for ag in state.get("agents", []):
        if not isinstance(ag, dict) or ag.get("role_id") != role_id or not _is_agent_active(ag):
            continue
        aid = str(ag.get("agent_id") or "")
        cid = str(ag.get("conversation_id") or "").strip()
        if aid in ex_ids or (cid and cid in ex_cids):
            continue
        any_non_excluded = True
        over_70 = _is_agent_handoff_locked(ag)
        if over_70 and not allow_over_70:
            continue
        is_busy = str(ag.get("live_state") or "idle") == "running"
        if not is_busy:
            all_busy = False
        elif not allow_busy:
            continue
        io_cnt = len(ag.get("io_records") if isinstance(ag.get("io_records"), list) else [])
        disp_cnt = _safe_nonneg_int(ag.get("governance_dispatch_count"), 0)
        key = (
            1 if over_70 else 0,
            1 if is_busy else 0,
            round(_safe_float(ag.get("context_pct"), 0.0), 1),
            disp_cnt + io_cnt,
            _safe_nonneg_int(ag.get("governance_last_seq"), 0),
            aid,
        )
        cands.append((key, ag))

    if not cands:
        if any_non_excluded and (not allow_busy) and all_busy:
            raise RuntimeError(f"GOVERNANCE_POOL_ALL_BUSY: 全部可用 {role_id} 席位当前均处于 running 态，请稍候或增开新席位！")
        if any_non_excluded and not allow_over_70:
            raise RuntimeError(f"GOVERNANCE_POOL_OVER_70PCT: 全部可用 {role_id} 席位均已达 >=70% 强制换代线，请先完成交接换代或增开新席位！")
        raise RuntimeError(f"GOVERNANCE_POOL_EMPTY: 当前活跃池中没有可用的 {role_id} 席位！")

    cands.sort(key=lambda item: item[0])
    return cands[0][1]


def retire_completed_agent(
    state: dict[str, Any],
    *,
    agent_id: str,
    life_summary: dict[str, Any],
    archivist_agent_id: str = "",
    reason: str = "",
    handoff_id: str = "",
    require_archivist: bool = True,
    require_external_approval: bool = True,
    approved_slot: Optional[int] = None,
) -> tuple[dict[str, Any], str]:
    """
    正式公开接口：将「一次性完工且不再同型接棒」的在岗子会话经【学术档案与沉淀编纂员】核验编纂真实人生总结后封存入沉淀库。
    铁律：
    1. 硬锁 A（PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL）：未满 70% 且处于当前阶段的专职执行/审核工位，
       须留岗待命（idle）直至对应外援槽位（approved_slot 或全 3/3）正式 APPROVE 且零 STALE，严禁内部红队过审即提前清场！
    2. 硬锁 B（OVER70_HANDOFF_AUDIT_REQUIRED）：context_pct >= 70% 或处于交接锁定态的工位严禁跳过 10 闸交接审核直接退役！
    3. 强制校验真实非空 life_summary（拒收占位模板），默认 require_archivist=True，必须由在岗 xq_archivist_scribe 核验落盘！
    4. 全程受跨进程文件锁 `state.json.lock` 保护，返回 (state, old_conversation_id_to_kill)。
    """
    with state_file_lock():
        return _retire_completed_agent_unlocked(
            state,
            agent_id=agent_id,
            life_summary=life_summary,
            archivist_agent_id=archivist_agent_id,
            reason=reason,
            handoff_id=handoff_id,
            require_archivist=require_archivist,
            require_external_approval=require_external_approval,
            approved_slot=approved_slot,
        )


def _retire_completed_agent_unlocked(
    state: dict[str, Any],
    *,
    agent_id: str,
    life_summary: dict[str, Any],
    archivist_agent_id: str = "",
    reason: str = "",
    handoff_id: str = "",
    require_archivist: bool = True,
    require_external_approval: bool = True,
    approved_slot: Optional[int] = None,
) -> tuple[dict[str, Any], str]:
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁执行常规结项退役！")
    ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")
    if ag.get("role_id") == "chief_director":
        raise PermissionError(
            "CHIEF_RETIRE_REQUIRES_ROTATION: 唯一独立科研主管严禁直接结项退役，必须经 xq_handoff_auditor 10 闸 PASS 后走 complete_agent_rotation() 换代！"
        )
    if ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or ag.get("live_state") in ("killed", "archived"):
        raise RuntimeError(
            f"AGENT_INACTIVE_OR_KILLED: 节点 {agent_id} 状态为 {ag.get('status')}/{ag.get('live_state')}，严禁对已终止或归档节点重复执行完工退役！"
        )

    retire_locked = _is_agent_handoff_locked(ag)
    if retire_locked:
        clean_ret_hid = str(handoff_id or "").strip()
        ho_match = next(
            (
                h for h in state.get("handoffs", [])
                if isinstance(h, dict)
                and h.get("handoff_id") == clean_ret_hid
                and h.get("outgoing_agent_id") == ag["agent_id"]
                and h.get("status") != "APPROVED_TRANSFERRED"
                and isinstance(h.get("audit_history"), list)
                and h["audit_history"]
                and isinstance(h["audit_history"][-1], dict)
                and h["audit_history"][-1].get("verdict") == "PASS"
            ),
            None,
        ) if clean_ret_hid else None
        if ho_match is None:
            raise PermissionError(
                f"OVER70_HANDOFF_AUDIT_REQUIRED: 超70%红线工位严禁跳过10闸交接审核直接退役！"
                f"节点 {display_name(ag)} 上下文已达 {ag.get('context_pct', 0.0)}% >= 70% 或处于交接锁定态 ({ag.get('status')})，"
                f"请先取得在岗 xq_handoff_auditor 签发的未消费 PASS handoff_id 并传入（若需同职责接棒请直接走 complete_agent_rotation()）。"
            )
    elif (
        require_external_approval
        and ag.get("role_id") not in GOVERNANCE_ROLES
        and ag.get("owner_stage") == state.get("research_stage")
        and ag.get("owner_stage") in EXTERNAL_MANDATORY_STAGES
    ):
        if approved_slot is not None:
            if isinstance(approved_slot, bool) or not isinstance(approved_slot, int) or approved_slot not in EXTERNAL_GATE_REQUIRED_SLOTS:
                raise ValueError(
                    f"INVALID_EXTERNAL_SLOT: approved_slot 必须为 {EXTERNAL_GATE_REQUIRED_SLOTS} 之一（当前 {approved_slot!r}）！"
                )
            req_slots: tuple[int, ...] = (int(approved_slot),)
        else:
            req_slots = EXTERNAL_GATE_REQUIRED_SLOTS
        ag_stage = str(ag.get("owner_stage") or state.get("research_stage") or "")
        ag_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
        ag_exp = str(ag.get("experiment_id") or "")
        gate = get_external_expert_gate_status(
            state,
            stage=ag_stage,
            iteration=ag_iter,
            experiment_id=ag_exp,
            check_disk_hashes=True,
            required_slots=req_slots,
        )
        if not gate.get("approved"):
            pss = gate.get("per_slot_status") if isinstance(gate.get("per_slot_status"), dict) else {}
            raise PermissionError(
                f"PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL: 未满70%的工位须留岗待命直至对应外援正式APPROVE，严禁内部红队过审即提前清场！"
                f"（节点={display_name(ag)}, stage={ag_stage}, exp={ag_exp or 'STAGE'}, slots={list(req_slots)}, "
                f"status={gate.get('status')}, approved_slots={pss.get('approved_slots', [])}, stale_slots={pss.get('stale_slots', [])}）"
            )

    clean_ls = _validate_real_life_summary(life_summary)
    clean_ls["final_context_pct"] = _safe_float(clean_ls.get("final_context_pct"), 0.0) or _safe_float(ag.get("context_pct"), 0.0)
    clean_ls["total_tasks_handled"] = _safe_nonneg_int(clean_ls.get("total_tasks_handled"), 0) or len(ag.get("io_records") if isinstance(ag.get("io_records"), list) else [])

    arch_label = "极简守护层（人工特批直归档）"
    if require_archivist or archivist_agent_id:
        out_cid_s = str(ag.get("conversation_id") or "").strip()
        if archivist_agent_id:
            arch_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == archivist_agent_id), None)
        else:
            # 未显式指定时自动从 archivist_scribe 并行池按 idle + 最低水位 + 最少任务负载均衡派单！
            try:
                arch_ag = pick_governance_agent(
                    state,
                    "archivist_scribe",
                    exclude_ids={ag["agent_id"]},
                    exclude_conversation_ids={out_cid_s} if out_cid_s else None,
                )
            except RuntimeError as exc:
                raise PermissionError(
                    f"ARCHIVIST_SCRIBE_REQUIRED: 完工节点封存入沉淀库必须由在岗活跃的「学术档案与沉淀编纂员」(xq_archivist_scribe) 核验编纂（自动选席失败：{exc}）！"
                ) from exc
        if not arch_ag or arch_ag.get("role_id") != "archivist_scribe" or not _is_agent_active(arch_ag):
            raise PermissionError(
                f"ARCHIVIST_SCRIBE_REQUIRED: 完工节点封存入沉淀库必须由在岗活跃的「学术档案与沉淀编纂员」(xq_archivist_scribe) 核验编纂（当前 archivist_agent_id={archivist_agent_id!r} 无效或已停止）！"
            )
        if arch_ag["agent_id"] == ag["agent_id"]:
            raise ValueError("ZERO_SELF_ARCHIVE_VIOLATION: 学术档案与沉淀编纂员不得自归档！")
        _record_governance_assignment(state, arch_ag)
        arch_label = display_name(arch_ag)

    retire_tag = handoff_id or mk_id("RETIRE")
    old_cid = _archive_agent_to_vault(
        state,
        ag,
        reason=reason or f"任务 100% 完工结项封存（{retire_tag}）",
        handoff_id=retire_tag,
        life_summary=clean_ls,
        archived_by=arch_label,
    )
    state["agents"] = [a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") != agent_id]
    append_log(
        state,
        category="ARCHIVE",
        severity="INFO",
        actor_label=arch_label,
        target_label=display_name(ag),
        action="COMPLETED_AGENT_RETIRED_TO_VAULT",
        actor_context_pct=_safe_float(ag.get("context_pct"), 0.0),
        detail=f"经【{arch_label}】核验编纂真实人生总结，已将完工节点 {display_name(ag)} (ctx={ag.get('context_pct', 0.0)}%) 封存入沉淀库（{retire_tag}）。{reason}",
        verdict="ARCHIVED",
        evidence_refs=[retire_tag, ag["agent_id"], old_cid],
    )
    save_state(state)
    return state, old_cid


def get_active_postmortem_refs(state: dict[str, Any]) -> list[str]:
    """返回全部已沉淀《斩杀尸检报告》的关键溯源标识（kill_id 与 vault_file），用于强制防失忆注入。"""
    refs: list[str] = []
    for pm in state.get("killed_ideas", []):
        if not isinstance(pm, dict):
            continue
        kid = str(pm.get("kill_id") or "").strip()
        vf = str(pm.get("vault_file") or "").strip()
        if kid:
            refs.append(kid)
        if vf:
            refs.append(vf)
    return refs


def get_active_postmortem_brief(state: dict[str, Any]) -> list[dict[str, Any]]:
    """返回供回退后新阶段专职 Agent 必读的《斩杀尸检》结构化避坑摘要。"""
    return [
        {
            "kill_id": pm.get("kill_id", ""),
            "idea_id": pm.get("idea_id", ""),
            "codename": pm.get("codename", ""),
            "killed_from_stage": pm.get("killed_from_stage", ""),
            "triggered_kill_criteria": list(pm.get("triggered_kill_criteria") or []),
            "root_cause_analysis": pm.get("root_cause_analysis", ""),
            "do_not_repeat_lessons": list(pm.get("do_not_repeat_lessons") or []),
            "vault_file": pm.get("vault_file", ""),
        }
        for pm in state.get("killed_ideas", [])
        if isinstance(pm, dict)
    ]


def _infer_audit_stage(audit: dict[str, Any]) -> str:
    st = str(audit.get("stage") or "").strip()
    if st in STAGE_INDEX:
        return st
    blob = f"{audit.get('audit_id', '')} {audit.get('audit_type', '')} {audit.get('auditor_role', '')}".upper()
    if "STAGE7" in blob or "RESULT_VERIF" in blob or "FINAL_MANUSCRIPT" in blob:
        return "VERIFY_CONCLUDE"
    if "STAGE6" in blob or "EXPERIMENT_AUDIT" in blob or "RUN_AUDIT" in blob:
        return "EXP_EXECUTION"
    if "STAGE5" in blob or "PERF_OPT" in blob or "PERF_EQUIV" in blob or "ROOFLINE" in blob:
        return "PERF_OPT"
    if "STAGE4" in blob or "CODE_AUDIT" in blob:
        return "CODE_IMPL"
    if "STAGE3" in blob or "EXP_PLAN" in blob or "PLAN_FAIRNESS" in blob:
        return "EXP_PLAN"
    if "STAGE2" in blob or "IDEA_REDTEAM" in blob or "REDTEAM_KILLGATE" in blob or "ACCEPTED_POOL" in blob:
        return "IDEA_DESIGN"
    if "STAGE1" in blob or "BASELINE_INSPECTION" in blob:
        return "SURVEY"
    return ""


def _infer_auditor_role_id(audit: dict[str, Any]) -> str:
    rid = str(audit.get("auditor_role_id") or "").strip()
    if rid:
        return rid
    atype = str(audit.get("audit_type") or "").upper()
    arole = str(audit.get("auditor_role") or "")
    if "PERF" in atype or "EQUIV" in atype or "ROOFLINE" in atype or "等价" in arole or "性能" in arole:
        return "perf_equiv_auditor"
    if "CODE" in atype or "代码" in arole:
        return "code_auditor"
    if "EXPERIMENT" in atype or "EXEC" in atype or "RUN_AUDIT" in atype or "RUN_FAIRNESS" in atype or "执行公平" in arole or "实验数据" in arole:
        return "experiment_auditor"
    if "PLAN" in atype or "FAIRNESS" in atype or "方案" in arole:
        return "plan_fairness_auditor"
    if "IDEA" in atype or "THEORY" in atype or "红队" in arole:
        return "idea_redteam_reviewer"
    if "BASELINE" in atype or "PAPER" in atype or "基线" in arole:
        return "baseline_inspector"
    if "VERIFY" in atype or "RESULT_VERIF" in atype or "MANUSCRIPT" in atype or "验真" in arole:
        return "result_verifier"
    return ""


def get_unresolved_stage_vetoes(
    state: dict[str, Any],
    stage: Optional[str] = None,
    *,
    iteration: Optional[int] = None,
) -> list[dict[str, Any]]:
    """
    识别指定阶段（且匹配当前迭代轮次）中仍未闭环的 VETO_BLOCKER / REJECT 严审单（兼容多轮审查 R1 VETO → R2 VETO → R3 PASS）：
    - 按 research_iteration 与 (audit_track, experiment_id) 严格隔离，避免迭代串台与多实验组互相误消 VETO；
    - 严格按时间新→旧顺序（state["audits"] index 0 为最新）扫描：仅当**更新**的 PASS/SUPREME_OVERRIDE 出现于同一轨道，
      或显式 superseded_by 非空、或所属实验组已被 kill_experiment() 斩杀、或全部 findings 已 resolved 时才视为闭环；
      若先前 PASS 后又新增了更新的 VETO_BLOCKER/REJECT，绝不会被旧 PASS 错误吞掉！
    """
    target_stage = stage or state.get("research_stage", "IDLE")
    target_iter = (max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)) if iteration is None else (max(1, _safe_nonneg_int(iteration, 1) or 1))
    killed_exp_ids = {
        str(e.get("exp_id") or "")
        for e in state.get("experiments", [])
        if isinstance(e, dict) and e.get("status") in KILLED_EXPERIMENT_STATUSES and e.get("exp_id")
    }
    stage_audits = [
        a for a in state.get("audits", [])
        if isinstance(a, dict) and _infer_audit_stage(a) == target_stage and (max(1, _safe_nonneg_int(a.get("iteration"), 1) or 1)) == target_iter
    ]

    unresolved: list[dict[str, Any]] = []
    seen_newer_pass_keys: set[tuple[str, str, str]] = set()
    seen_newer_pass_role_exps: set[tuple[str, str]] = set()
    seen_newer_pass_untyped_exps: set[str] = set()
    seen_newer_override_keys: set[tuple[str, str]] = set()
    seen_newer_override_exps: set[str] = set()
    for a in stage_audits:
        if not isinstance(a, dict):
            continue
        v = str(a.get("verdict") or "")
        trk = str(a.get("audit_track") or "").strip()
        exp_id = str(a.get("experiment_id") or "").strip()
        aud_role = _infer_auditor_role_id(a)
        if v == "SUPREME_OVERRIDE":
            if trk:
                seen_newer_override_keys.add((trk, exp_id))
            else:
                seen_newer_override_exps.add(exp_id)
            continue
        if v == "PASS":
            if trk:
                seen_newer_pass_keys.add((trk, exp_id, aud_role))
            if aud_role:
                seen_newer_pass_role_exps.add((exp_id, aud_role))
            else:
                seen_newer_pass_untyped_exps.add(exp_id)
            continue
        if v not in ("VETO_BLOCKER", "REJECT"):
            continue
        if a.get("superseded_by"):
            continue
        if exp_id and exp_id in killed_exp_ids:
            continue
        if trk and ((trk, exp_id) in seen_newer_override_keys or (trk, exp_id, aud_role) in seen_newer_pass_keys):
            continue
        findings = a.get("findings")
        if isinstance(findings, list) and findings and all(isinstance(f, dict) and f.get("resolved") is True for f in findings):
            continue
        if not trk:
            if exp_id in seen_newer_override_exps:
                continue
            if aud_role:
                if (exp_id, aud_role) in seen_newer_pass_role_exps:
                    continue
            elif exp_id in seen_newer_pass_untyped_exps:
                continue
        unresolved.append(a)
    return unresolved


def emergency_stop(
    state: dict[str, Any],
    *,
    reason: str,
    triggered_by: str = "最高权限用户（你）",
) -> tuple[dict[str, Any], list[str]]:
    """
    全局急停：强制冻结生态、将全部在岗真实子会话统一标记为 FROZEN_KILLED（杜绝残留绿灯僵尸节点），
    返回待 manage_subagents(kill_all/kill) 清理的 conversation_id 列表并原子落盘快照。
    """
    ensure_dirs()
    if not (reason or "").strip():
        raise ValueError("FREEZE_REASON_REQUIRED: 全局急停必须注明原因")
    router_cid = str(state.get("router_conversation_id") or "")
    cids_to_kill: list[str] = []
    for ag in state.get("agents", []):
        if not isinstance(ag, dict):
            continue
        cid = str(ag.get("conversation_id") or "")
        if cid and cid != router_cid:
            cids_to_kill.append(cid)
        ag["status"] = "FROZEN_KILLED"
        ag["live_state"] = "killed"
        ag["state_detail"] = f"全局急停冻结：{reason[:60]}"
    state["global_frozen"] = True
    state["freeze_reason"] = reason
    state["external_expert_running"] = {}
    _sync_active_chief_pointers(state)
    append_log(
        state,
        category="EMERGENCY_STOP",
        severity="BLOCKER",
        actor_label=triggered_by,
        target_label="全生态全部子会话",
        action="GLOBAL_EMERGENCY_STOP",
        detail=f"执行全局急停：{reason}；共冻结标记 {len(state.get('agents', []))} 个节点，待终止子会话 {len(set(cids_to_kill))} 个。",
        verdict="FROZEN",
        evidence_refs=sorted(set(cids_to_kill)),
    )
    create_checkpoint(state, label=f"全局急停冻结：{reason[:36]}", trigger="EMERGENCY_STOP")
    save_state(state)
    return state, sorted(set(cids_to_kill))


def resume_ecosystem(
    state: dict[str, Any],
    *,
    approved_by: str = "最高权限用户（你）",
    note: str = "",
    archive_frozen_agents: bool = True,
) -> dict[str, Any]:
    """解冻全局急停状态，并默认将已终止的 FROZEN_KILLED 旧节点归档入沉淀库，恢复干净活跃池。"""
    ensure_dirs()
    state["global_frozen"] = False
    state["freeze_reason"] = ""
    state["external_expert_running"] = {}
    archived_ids: list[str] = []
    if archive_frozen_agents:
        kept: list[dict[str, Any]] = []
        for ag in state.get("agents", []):
            if not isinstance(ag, dict):
                continue
            if ag.get("status") == "FROZEN_KILLED" or ag.get("live_state") == "killed":
                _archive_agent_to_vault(
                    state,
                    ag,
                    reason=f"解冻重启清理历史急停节点：{note or '恢复运行'}",
                    handoff_id=mk_id("RESUME"),
                )
                archived_ids.append(ag["agent_id"])
            else:
                kept.append(ag)
        state["agents"] = kept
    _sync_active_chief_pointers(state)
    append_log(
        state,
        category="EMERGENCY_STOP",
        severity="MAJOR",
        actor_label=approved_by,
        target_label=state.get("research_stage", "IDLE"),
        action="ECOSYSTEM_RESUMED",
        detail=f"解除全局急停冻结；清理归档冻结旧节点 {len(archived_ids)} 位。{note}",
        verdict="RESUMED",
        evidence_refs=archived_ids,
    )
    create_checkpoint(state, label=f"解冻恢复运行（清理旧冻结节点 {len(archived_ids)} 位）", trigger="RESUME")
    save_state(state)
    return state


def sanitize_stage_agents(
    state: dict[str, Any],
    *,
    reason: str = "按 v13.0 七阶段严格隔离清理历史跨阶段残留节点",
    save: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    """
    清理 state['agents'] 中不属于当前阶段专职隔离表、已处于 FROZEN_KILLED/ARCHIVED/killed/archived、
    或同一单例角色（如 chief_director）多出的旧代僵尸节点，无损归档入沉淀库。
    """
    ensure_dirs()
    curr_stage = state.get("research_stage", "IDLE")
    allowed = STAGE_ALLOWED_ROLES.get(curr_stage, GOVERNANCE_ROLES)
    protected_cids = {
        str(state.get("router_conversation_id") or ""),
        str(state.get("active_chief_conversation_id") or ""),
    }
    kept: list[dict[str, Any]] = []
    archived_ids: list[str] = []
    cids_to_kill: list[str] = []
    tag = mk_id("SANITIZE")
    # 针对单例角色保留最新（generation 最大、且非 dead/archived）的一位
    best_singleton_id: dict[str, str] = {}
    for srole in SINGLETON_ROLES:
        cands = [
            a for a in state.get("agents", [])
            if isinstance(a, dict)
            and a.get("role_id") == srole
            and a.get("status") not in ("FROZEN_KILLED", "ARCHIVED")
            and a.get("live_state") not in ("killed", "archived")
        ]
        if cands:
            cands.sort(key=lambda x: max(1, _safe_nonneg_int(x.get("generation"), 1) or 1), reverse=True)
            best_singleton_id[srole] = cands[0]["agent_id"]

    for ag in state.get("agents", []):
        if not isinstance(ag, dict):
            continue
        rid = ag.get("role_id", "")
        is_dead = ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or ag.get("live_state") in ("killed", "archived")
        is_dup_singleton = rid in SINGLETON_ROLES and best_singleton_id.get(rid) != ag.get("agent_id")
        if rid in allowed and not is_dead and not is_dup_singleton:
            kept.append(ag)
            continue
        cid = _archive_agent_to_vault(state, ag, reason=reason, handoff_id=tag)
        archived_ids.append(ag["agent_id"])
        if cid and cid not in protected_cids:
            cids_to_kill.append(cid)
    state["agents"] = kept
    _sync_active_chief_pointers(state)
    state["version"] = "v13.0_7stage_perf_opt_web_codex"
    if archived_ids:
        append_log(
            state,
            category="STAGE_GATE",
            severity="MAJOR",
            actor_label="极简守护层（v13.0 隔离巡检）",
            target_label=curr_stage,
            action="STALE_STAGE_AGENTS_SANITIZED",
            detail=f"在阶段 {curr_stage} 自动清理归档跨阶段/已失效历史节点 {len(archived_ids)} 位：{', '.join(archived_ids)}。",
            verdict="SANITIZED",
            evidence_refs=archived_ids,
        )
        if save:
            save_state(state)
    return state, sorted(set(cids_to_kill))


def adopt_workspace_in_new_session(
    state: dict[str, Any],
    *,
    router_conversation_id: str,
    artifact_dir: str = "",
    live_subagents: Optional[list[dict[str, Any]]] = None,
    unfreeze: bool = False,
    note: str = "",
) -> dict[str, Any]:
    """
    新 Antigravity 会话接管已有科研工作区的一键干净迁移入口：
    1. 更新 router_conversation_id 与 artifact_dir 指向新主会话；
    2. 将所有不在新会话 live_subagents 活跃池中的前序会话/云端历史子会话（无论是否曾标 ACTIVE），
       以及全部跨阶段/急停旧节点一次性无损封存入 runtime_state/vault/（100% 保留论文、严审单、尸检档案与检查点！）；
    3. 升级账本至 v13.0 并落盘检查点，保证新会话大屏 0 历史幽灵节点，干净起手拉起本会话主管与当前阶段专职团队！
    """
    ensure_dirs()
    clean_router_cid = str(router_conversation_id or "").strip()
    if not clean_router_cid:
        raise ValueError("INVALID_ROUTER_CONVERSATION_ID: 新会话接管必须提供真实非空的 router_conversation_id！")
    live_cids = {
        str(x.get("conversationId") or "").strip()
        for x in (live_subagents if isinstance(live_subagents, (list, tuple)) else [])
        if isinstance(x, dict) and str(x.get("conversationId") or "").strip()
    }
    curr_stage = state.get("research_stage", "IDLE")
    allowed = STAGE_ALLOWED_ROLES.get(curr_stage, GOVERNANCE_ROLES)

    state["router_conversation_id"] = clean_router_cid
    if artifact_dir:
        state["artifact_dir"] = artifact_dir
    if unfreeze:
        state["global_frozen"] = False
        state["freeze_reason"] = ""
    # 接管新会话时清理前序会话残留的外援 RUNNING 心跳，防止蓝线永久空转
    state["external_expert_running"] = {}

    best_singleton_id: dict[str, str] = {}
    for srole in SINGLETON_ROLES:
        cands = [
            a for a in state.get("agents", [])
            if isinstance(a, dict)
            and a.get("role_id") == srole
            and str(a.get("conversation_id") or "") in live_cids
            and a.get("status") not in ("FROZEN_KILLED", "ARCHIVED")
            and a.get("live_state") not in ("killed", "archived")
        ]
        if cands:
            cands.sort(key=lambda x: max(1, _safe_nonneg_int(x.get("generation"), 1) or 1), reverse=True)
            best_singleton_id[srole] = cands[0]["agent_id"]

    kept: list[dict[str, Any]] = []
    archived_ids: list[str] = []
    tag = mk_id("ADOPT")
    for ag in state.get("agents", []):
        if not isinstance(ag, dict):
            continue
        cid = str(ag.get("conversation_id") or "").strip()
        rid = ag.get("role_id", "")
        is_live_here = bool(cid and cid in live_cids)
        is_dead = ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or ag.get("live_state") in ("killed", "archived")
        is_dup_singleton = rid in SINGLETON_ROLES and best_singleton_id.get(rid) != ag.get("agent_id")
        if is_live_here and (rid in allowed) and not is_dead and not is_dup_singleton:
            kept.append(ag)
            continue
        _archive_agent_to_vault(
            state,
            ag,
            reason=f"新 Antigravity 会话 ({clean_router_cid[:12]}…) 接管工作区，原会话历史节点自动无损归档入沉淀库",
            handoff_id=tag,
        )
        archived_ids.append(ag["agent_id"])

    state["agents"] = kept
    _sync_active_chief_pointers(state)
    state["version"] = "v13.0_7stage_perf_opt_web_codex"

    append_log(
        state,
        category="SYSTEM",
        severity="MAJOR",
        actor_label="极简守护层（新会话接管）",
        target_label=f"{curr_stage} ({router_conversation_id[:12]}…)",
        action="NEW_SESSION_WORKSPACE_ADOPTED",
        detail=(
            f"新会话接管已有科研工作区，已自动封存前序会话/跨阶段历史节点 {len(archived_ids)} 位至沉淀库"
            f"（100% 保留 {len(state.get('papers', []))} 篇实盘论文、{len(state.get('audits', []))} 份严审与 {len(state.get('killed_ideas', []))} 份斩杀尸检）。{note}"
        ),
        verdict="ADOPTED",
        evidence_refs=[router_conversation_id, *archived_ids],
    )
    create_checkpoint(
        state,
        label=f"新会话接管工作区（归档旧节点 {len(archived_ids)} 位，保留 {len(state.get('papers', []))} 篇实证论文）",
        trigger="NEW_SESSION_ADOPT",
    )
    save_state(state)
    return state


def register_experiment(
    state: dict[str, Any],
    *,
    exp_id: str,
    name: str,
    idea_id: str = "",
    milestone: str = "",
    purpose: str = "",
    hypothesis: str = "",
    eval_protocol: str = "",
) -> dict[str, Any]:
    """在阶段 4/5/6 (CODE_IMPL / PERF_OPT / EXP_EXECUTION) 注册受控里程碑实验组（1 experiment_id = 1 个里程碑实验组，严禁按单 seed 爆炸拆组）。"""
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁注册新实验组！")
    if state.get("research_stage") not in PER_EXPERIMENT_STAGES:
        raise RuntimeError(f"STAGE_GATE_BLOCKED: 当前处于 {state.get('research_stage')}，仅允许在 {sorted(PER_EXPERIMENT_STAGES)} 注册实验组！")
    clean_exp_id = str(exp_id or "").strip()
    if not clean_exp_id:
        raise ValueError("INVALID_EXPERIMENT_ID: exp_id 不能为空或纯空白！")
    if any(isinstance(e, dict) and e.get("exp_id") == clean_exp_id for e in state.get("experiments", [])):
        raise ValueError(f"DUPLICATE_EXPERIMENT_ID: 实验组 {clean_exp_id} 已存在！")
    exp = {
        "exp_id": clean_exp_id,
        "name": name,
        "idea_id": idea_id,
        "milestone": milestone,
        "iteration": max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1),
        "purpose": purpose,
        "hypothesis": hypothesis,
        "eval_protocol": eval_protocol,
        "status": "DESIGNING",
        "created_at": now_ts(),
    }
    state.setdefault("experiments", []).append(exp)
    append_log(
        state,
        category="STAGE_GATE",
        severity="INFO",
        actor_label="唯一科研主管",
        target_label=clean_exp_id,
        action="EXPERIMENT_GROUP_REGISTERED",
        detail=f"注册阶段 {state.get('research_stage')} 里程碑实验组 [{clean_exp_id}]《{name}》（Idea={idea_id or 'N/A'}，迭代 #{exp['iteration']}）。",
        verdict="REGISTERED",
        evidence_refs=[clean_exp_id],
    )
    return exp


VALID_PAPER_ROLES = frozenset({
    "CORE_BASELINE",
    "METHOD_PILLAR",
    "COMPETITOR_COLLISION",
    "REFERENCE_ONLY",
    "EXCLUDED_REJECTED",
})


def set_paper_taxonomy(
    state: dict[str, Any],
    taxonomy: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """
    为当前具体研究项目动态定义论文主题赛道表（完全领域无关，随课题自定义，零硬编码）：
    每项形如 `{"id": "track_1", "label": "赛道中文/英文名", "desc": "可选说明"}`。
    大屏「📚 论文实证库」的默认分组头直接从本表及各论文 `topic` 动态生成。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁修改论文赛道分类表！")
    if not isinstance(taxonomy, list):
        raise ValueError("INVALID_PAPER_TAXONOMY: taxonomy 必须为字典列表！")
    cleaned: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(taxonomy, 1):
        if not isinstance(item, dict):
            raise ValueError(f"INVALID_PAPER_TAXONOMY: 第 {idx} 项不是字典！")
        tid = str(item.get("id") or "").strip()
        label = str(item.get("label") or tid).strip()
        desc = str(item.get("desc") or "").strip()
        if not tid or not label:
            raise ValueError(f"INVALID_PAPER_TAXONOMY: 第 {idx} 项缺少非空 id 或 label！")
        if tid in seen_ids:
            raise ValueError(f"DUPLICATE_TAXONOMY_ID: 赛道 id {tid!r} 重复！")
        seen_ids.add(tid)
        cleaned.append({"id": tid, "label": label, "desc": desc})
    state["paper_taxonomy"] = cleaned
    return cleaned


def register_paper(
    state: dict[str, Any],
    paper: Any,
    *,
    require_acceptance_verified: bool = True,
) -> dict[str, Any]:
    """
    防幻觉论文入库一等入口：
    1. 调用 paper_fetcher.verify_paper_grounding() 强制验证磁盘文件存在、64 位 SHA-256 精确匹配及同行评审接收状态已核验；
    2. 按标准化去版本号 arxiv_id 自动去重更新，防止同一篇论文重复入库污染白名单。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁入库新论文！")
    import sys
    from dataclasses import asdict, is_dataclass

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from models import FetchedPaper
    from paper_fetcher import normalize_arxiv_id, verify_paper_grounding

    if is_dataclass(paper) and not isinstance(paper, type):
        p_dict = asdict(paper)
    elif isinstance(paper, dict):
        p_dict = dict(paper)
    else:
        raise ValueError(f"INVALID_PAPER_PAYLOAD: paper 必须为 FetchedPaper 或字典（当前 {type(paper).__name__}）！")
    raw_sz_val = p_dict.get("size_bytes")
    if isinstance(raw_sz_val, bool):
        raw_sz = 0
    else:
        try:
            raw_sz = int(raw_sz_val or 0)
        except (TypeError, ValueError):
            raw_sz = 0
    raw_role = str(p_dict.get("paper_role") or "").strip().upper()
    if raw_role and raw_role not in VALID_PAPER_ROLES:
        raise ValueError(
            f"INVALID_PAPER_ROLE: 非法论文用途分类 {raw_role!r}，允许 {sorted(VALID_PAPER_ROLES)} 或留空！"
        )
    fp = FetchedPaper(
        paper_id=str(p_dict.get("paper_id") or "").strip() or mk_id("PAPER"),
        arxiv_id=re.sub(r"v\d+$", "", normalize_arxiv_id(str(p_dict.get("arxiv_id") or "")), flags=re.IGNORECASE),
        title=str(p_dict.get("title") or ""),
        authors=_as_str_list(p_dict.get("authors")),
        venue_year=str(p_dict.get("venue_year") or ""),
        source_url=str(p_dict.get("source_url") or ""),
        pdf_url=str(p_dict.get("pdf_url") or ""),
        local_path=str(p_dict.get("local_path") or ""),
        sha256=str(p_dict.get("sha256") or ""),
        size_bytes=raw_sz,
        fetched_by=str(p_dict.get("fetched_by") or ""),
        fetched_at=str(p_dict.get("fetched_at") or now_ts()),
        fetch_status=str(p_dict.get("fetch_status") or "VERIFIED_LOCAL"),
        abstract_excerpt=str(p_dict.get("abstract_excerpt") or ""),
        extracted_metrics=_as_str_list(p_dict.get("extracted_metrics")),
        key_hyperparams=_as_str_list(p_dict.get("key_hyperparams")),
        code_repo_url=str(p_dict.get("code_repo_url") or ""),
        acceptance_status=str(p_dict.get("acceptance_status") or "STATUS_UNVERIFIED"),
        accepted_venue=str(p_dict.get("accepted_venue") or ""),
        arxiv_comment=str(p_dict.get("arxiv_comment") or ""),
        journal_ref=str(p_dict.get("journal_ref") or ""),
        acceptance_evidence=str(p_dict.get("acceptance_evidence") or ""),
        topic=str(p_dict.get("topic") or "").strip(),
        tags=[t.strip() for t in _as_str_list(p_dict.get("tags")) if t.strip()],
        paper_role=raw_role,
        origin_stage=str(p_dict.get("origin_stage") or "").strip(),
        classification_note=str(p_dict.get("classification_note") or "").strip(),
    )
    ok, msg = verify_paper_grounding(fp, require_acceptance_verified=require_acceptance_verified)
    if not ok:
        raise ValueError(f"PAPER_GROUNDING_FAILED: {msg}")
    # 强制用磁盘真实文件字节数覆盖外部传入值，杜绝大屏显示伪造体积！
    fp.size_bytes = os.path.getsize(fp.local_path)

    out_rec = asdict(fp)
    for k, v in p_dict.items():
        out_rec.setdefault(k, v)
    out_rec["arxiv_id"] = fp.arxiv_id

    papers = state.setdefault("papers", [])
    existing_idx = next(
        (i for i, x in enumerate(papers) if isinstance(x, dict) and re.sub(r"v\d+$", "", str(x.get("arxiv_id") or ""), flags=re.IGNORECASE) == fp.arxiv_id),
        None,
    )
    if existing_idx is not None:
        papers[existing_idx] = out_rec
    else:
        papers.append(out_rec)
    append_log(
        state,
        category="PAPER_GROUNDING",
        severity="INFO",
        actor_label=fp.fetched_by or "文献拉取器",
        target_label=f"arXiv:{fp.arxiv_id}",
        action="PAPER_GROUNDED_LOCAL",
        detail=f"论文 [{fp.paper_id}] arXiv:{fp.arxiv_id} 物理验真入库（SHA-256={fp.sha256[:12]}，状态={fp.acceptance_status} · {fp.accepted_venue}）。",
        verdict="VERIFIED_LOCAL",
        evidence_refs=[fp.paper_id, f"arXiv:{fp.arxiv_id}", fp.local_path],
    )
    return out_rec


def kill_experiment(
    state: dict[str, Any],
    exp_id: str,
    *,
    reason: str,
    triggered_by: str = "唯一科研主管 + 最高权限用户",
    postmortem: Optional[dict[str, Any]] = None,
) -> tuple[dict[str, Any], list[str]]:
    """
    阶段 4/5/6 (CODE_IMPL / PERF_OPT / EXP_EXECUTION) 单实验分支局部斩杀（Partial Branch Kill）：
    当并行跑多组实验、仅某一条分支触发止损时，保留其余并行实验与当前阶段进度，
    仅将该分支标为 KILLED_BRANCH（大屏自动置灰折叠保留探索轨迹），回收该组专属子会话并落盘尸检！
    """
    ensure_dirs()
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），请先解冻后再执行实验分支斩杀！")
    if state.get("research_stage") not in PER_EXPERIMENT_STAGES:
        raise RuntimeError(f"STAGE_GATE_BLOCKED: 当前处于 {state.get('research_stage')}，kill_experiment() 仅用于 {sorted(PER_EXPERIMENT_STAGES)} 局部止损！")
    if not (reason or "").strip():
        raise ValueError("KILL_REASON_REQUIRED: 局部斩杀实验分支必须提供实证原因！")
    clean_exp_id = str(exp_id or "").strip()
    if not clean_exp_id:
        raise ValueError("INVALID_EXPERIMENT_ID: exp_id 不能为空或纯空白！")
    exp_id = clean_exp_id
    exp = next((e for e in state.get("experiments", []) if isinstance(e, dict) and e.get("exp_id") == exp_id), None)
    if not exp:
        raise ValueError(f"EXPERIMENT_NOT_FOUND: {exp_id}")
    if exp.get("status") in KILLED_EXPERIMENT_STATUSES:
        raise RuntimeError(f"EXPERIMENT_ALREADY_KILLED: 实验组 {exp_id} 当前状态为 {exp.get('status')}，严禁重复斩杀覆盖原始尸检记录！")

    if postmortem is not None and not isinstance(postmortem, dict):
        raise ValueError("POSTMORTEM_INVALID: postmortem 必须是结构化字典！")
    kill_id = str((postmortem or {}).get("kill_id") or mk_id("KILL")).strip() or mk_id("KILL")
    pm_file_str = ""
    if postmortem:
        if any(isinstance(existing_pm, dict) and str(existing_pm.get("kill_id") or "") == kill_id for existing_pm in state.get("killed_ideas", [])):
            raise ValueError(f"DUPLICATE_KILL_ID: 尸检编号 {kill_id} 已存在，严禁覆盖历史斩杀档案！")
        idea_id = str(postmortem.get("idea_id") or exp.get("idea_id") or exp_id)
        pm = {
            "kill_id": kill_id,
            "rewind_id": f"BRANCH-{exp_id}",
            "idea_id": idea_id,
            "codename": str(postmortem.get("codename") or exp.get("name") or exp_id),
            "killed_from_stage": state.get("research_stage", "EXP_EXECUTION"),
            "rewound_to_stage": state.get("research_stage", "EXP_EXECUTION"),
            "triggered_kill_criteria": _as_str_list(postmortem.get("triggered_kill_criteria")),
            "empirical_metrics_summary": str(postmortem.get("empirical_metrics_summary") or reason),
            "root_cause_analysis": str(postmortem.get("root_cause_analysis") or reason),
            "do_not_repeat_lessons": _as_str_list(postmortem.get("do_not_repeat_lessons")) or [reason],
            "reusable_assets": _as_str_list(postmortem.get("reusable_assets")),
            "evidence_refs": _as_str_list(postmortem.get("evidence_refs")) or [exp_id],
            "authorized_by": triggered_by,
            "killed_at": now_ts(),
        }
        safe_pm_name = re.sub(r"[^A-Za-z0-9_-]", "_", f"POSTMORTEM_{idea_id}_{kill_id}")
        pm_file = VAULT_DIR / f"{safe_pm_name}.json"
        pm["vault_file"] = str(pm_file)
        _atomic_write_text(pm_file, json.dumps(pm, ensure_ascii=False, indent=2))
        pm_file_str = str(pm_file)
        state.setdefault("killed_ideas", []).insert(0, pm)

    exp["status"] = "KILLED_BRANCH"
    exp["kill_id"] = kill_id
    exp["kill_reason"] = reason
    exp["killed_at"] = now_ts()

    protected_cids = {
        str(state.get("router_conversation_id") or ""),
        str(state.get("active_chief_conversation_id") or ""),
    }
    kept: list[dict[str, Any]] = []
    archived_ids: list[str] = []
    cids_to_kill: list[str] = []
    for ag in state.get("agents", []):
        if not isinstance(ag, dict):
            continue
        if ag.get("experiment_id") == exp_id and ag.get("role_id") not in GOVERNANCE_ROLES:
            cid = _archive_agent_to_vault(
                state,
                ag,
                reason=f"实验分支 {exp_id} 局部斩杀止损（{kill_id}）：{reason}",
                handoff_id=kill_id,
            )
            archived_ids.append(ag["agent_id"])
            if cid and cid not in protected_cids:
                cids_to_kill.append(cid)
        else:
            kept.append(ag)
    state["agents"] = kept

    append_log(
        state,
        category="IDEA_KILL",
        severity="MAJOR",
        actor_label=triggered_by,
        target_label=f"{exp_id} ({exp.get('name', '')})",
        action="EXPERIMENT_BRANCH_KILLED",
        detail=f"阶段 {state.get('research_stage')} 局部斩杀实验分支 {exp_id}（其余并行分支不受影响）：{reason}；封存该分支专属子会话 {len(archived_ids)} 位。",
        verdict="KILLED_BRANCH",
        evidence_refs=[x for x in [exp_id, kill_id, pm_file_str, *archived_ids] if x],
    )
    create_checkpoint(state, label=f"阶段 {state.get('research_stage')} 局部斩杀实验分支：{exp_id} ({kill_id})", trigger="EXPERIMENT_BRANCH_KILL")
    save_state(state)
    return state, sorted(set(cids_to_kill))


def register_audit(
    state: dict[str, Any],
    *,
    audit_id: str,
    auditor_agent_id: str,
    target_subject: str,
    audit_type: str,
    verdict: str,
    summary: str,
    target_agent_id: str = "",
    target_label: str = "",
    findings: Optional[list[dict[str, Any]]] = None,
    audit_track: str = "",
    supersedes_audit_id: str = "",
    cited_paper_ids: Optional[list[str]] = None,
    experiment_id: str = "",
) -> dict[str, Any]:
    """
    注册结构化阶段严审单（硬核防伪造五重锁）：
    1. 全局未冻结 + 严禁自审（含同 conversation_id） + 严禁重复 audit_id；
    2. 强制要求 verdict 属于 VALID_AUDIT_VERDICTS (PASS / VETO_BLOCKER / REJECT；SUPREME_OVERRIDE 仅限最高权限用户经 advance_stage/conclude_research 特批！)；
    3. 强制要求审核员必须为本阶段专职一票否决审稿官（STAGE_AUDITOR_ROLES[curr_stage]），且阶段 4 绑定实验组的审核员严禁跨实验组越权签单；
    4. supersedes_audit_id 仅允许 verdict=='PASS' 在同阶段/同迭代/同实验组/同审核角色下闭环旧否决单，杜绝跨角色/跨组/VETO 互消；
    5. 严格校验 findings 为结构化字典列表。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁签发新审计单！")
    if verdict not in VALID_AUDIT_VERDICTS:
        raise ValueError(f"INVALID_AUDIT_VERDICT: 非法裁定 {verdict!r}，子审稿官仅允许 {sorted(VALID_AUDIT_VERDICTS)}（最高特批请走用户显式 supreme_override_reason）！")
    aud_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == auditor_agent_id), None)
    if not aud_ag:
        raise ValueError(f"AUDITOR_AGENT_NOT_FOUND: {auditor_agent_id}")
    if aud_ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or aud_ag.get("live_state") in ("killed", "archived"):
        raise RuntimeError(f"AGENT_INACTIVE_OR_KILLED: 审核员 {auditor_agent_id} 已停止/归档，严禁签发审计单！")
    if target_agent_id:
        if target_agent_id == auditor_agent_id:
            raise ValueError("ZERO_SELF_AUDIT_VIOLATION: 严禁同一智能体自审！")
        tgt_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == target_agent_id), None)
        aud_cid = str(aud_ag.get("conversation_id") or "").strip()
        tgt_cid = str(tgt_ag.get("conversation_id") or "").strip() if tgt_ag else ""
        if tgt_ag and aud_cid and tgt_cid == aud_cid:
            raise ValueError("ZERO_SELF_AUDIT_VIOLATION: 严禁同一会话自审！")
    curr_stage = state.get("research_stage", "IDLE")
    required_auditors = STAGE_AUDITOR_ROLES.get(curr_stage, ())
    if aud_ag["role_id"] not in required_auditors:
        raise PermissionError(
            f"AUDITOR_ROLE_REQUIRED_FOR_STAGE: 阶段 {curr_stage} 的官方严审单仅允许由专职审稿官 {list(required_auditors)} 签发，严禁 {aud_ag['role_id']} 越权伪造审计单！"
        )

    clean_audit_id = str(audit_id or "").strip()
    if not clean_audit_id:
        raise ValueError("INVALID_AUDIT_ID: audit_id 不能为空或纯空白！")
    if any(isinstance(a, dict) and a.get("audit_id") == clean_audit_id for a in state.get("audits", [])):
        raise ValueError(f"DUPLICATE_AUDIT_ID: 严审单编号 {clean_audit_id} 已存在！")

    curr_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    bound_exp_id = str(aud_ag.get("experiment_id") or "").strip()
    req_exp_id = str(experiment_id or "").strip()
    if bound_exp_id and req_exp_id and req_exp_id != bound_exp_id:
        raise PermissionError(
            f"AUDITOR_EXPERIMENT_MISMATCH: 审核员 {auditor_agent_id} 专属于实验组 {bound_exp_id}，严禁越权代签实验组 {req_exp_id} 的审计单！"
        )
    eff_exp_id = bound_exp_id or req_exp_id
    if curr_stage in PER_EXPERIMENT_STAGES and eff_exp_id:
        reg_exps = [e for e in state.get("experiments", []) if isinstance(e, dict) and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == curr_iter]
        if reg_exps and not any(e.get("exp_id") == eff_exp_id for e in reg_exps):
            raise ValueError(f"EXPERIMENT_NOT_REGISTERED: 实验组 {eff_exp_id} 未在当前阶段 {curr_stage} 迭代 #{curr_iter} 注册！")
        matched_exp = next((e for e in reg_exps if e.get("exp_id") == eff_exp_id), None)
        if matched_exp and matched_exp.get("status") in KILLED_EXPERIMENT_STATUSES:
            raise RuntimeError(
                f"EXPERIMENT_ALREADY_KILLED: 实验组 {eff_exp_id} 状态为 {matched_exp.get('status')}，严禁对已斩杀分支补签新审计单！"
            )
    audit_id = clean_audit_id

    if findings is not None:
        if not isinstance(findings, list) or not all(isinstance(f, dict) for f in findings):
            raise ValueError("INVALID_AUDIT_FINDINGS: findings 必须为字典对象列表！")

    clean_audit_type = str(audit_type or "").strip()
    track = str(audit_track or "").strip() or clean_audit_type or aud_ag["role_id"]
    if supersedes_audit_id:
        if verdict != "PASS":
            raise ValueError(f"INVALID_SUPERSEDE_VERDICT: 仅 PASS 终审单可覆写闭环旧否决单（当前 {verdict!r}）！")
        old_target = next((o for o in state.get("audits", []) if isinstance(o, dict) and o.get("audit_id") == supersedes_audit_id), None)
        if not old_target:
            raise ValueError(f"SUPERSEDED_AUDIT_NOT_FOUND: {supersedes_audit_id}")
        if (
            _infer_audit_stage(old_target) != curr_stage
            or (max(1, _safe_nonneg_int(old_target.get("iteration"), 1) or 1)) != curr_iter
            or str(old_target.get("experiment_id") or "").strip() != eff_exp_id
            or (_infer_auditor_role_id(old_target) and _infer_auditor_role_id(old_target) != aud_ag["role_id"])
        ):
            raise PermissionError(
                f"INVALID_SUPERSEDE_SCOPE: {audit_id} ({curr_stage}/iter#{curr_iter}/{eff_exp_id}/{aud_ag['role_id']}) 严禁跨阶段、跨迭代、跨实验组或跨审稿角色覆写 {supersedes_audit_id}！"
            )

    rec = {
        "audit_id": audit_id,
        "stage": curr_stage,
        "iteration": curr_iter,
        "experiment_id": eff_exp_id,
        "audit_track": track,
        "auditor_id": aud_ag["agent_id"],
        "auditor_role": display_name(aud_ag),
        "auditor_role_id": aud_ag["role_id"],
        "target_agent_id": target_agent_id,
        "target_label": target_label or target_agent_id or target_subject,
        "target_subject": target_subject,
        "audit_type": clean_audit_type,
        "verdict": verdict,
        "summary": summary,
        "findings": list(findings or []),
        "cited_paper_ids": _as_str_list(cited_paper_ids),
        "supersedes_audit_id": supersedes_audit_id or None,
        "created_at": now_ts(),
    }

    # 多轮严审覆写链：仅 PASS 可闭环同阶段/同迭代/同实验组/同轨道旧 VETO_BLOCKER/REJECT
    for old in state.get("audits", []):
        if not isinstance(old, dict):
            continue
        if supersedes_audit_id and old.get("audit_id") == supersedes_audit_id:
            old["superseded_by"] = audit_id
        elif (
            verdict == "PASS"
            and old.get("verdict") in ("VETO_BLOCKER", "REJECT")
            and _infer_audit_stage(old) == curr_stage
            and (max(1, _safe_nonneg_int(old.get("iteration"), 1) or 1)) == curr_iter
            and (old.get("audit_track") or "") == track
            and str(old.get("experiment_id") or "").strip() == eff_exp_id
            and (not _infer_auditor_role_id(old) or _infer_auditor_role_id(old) == aud_ag["role_id"])
            and not old.get("superseded_by")
        ):
            old["superseded_by"] = audit_id

    state.setdefault("audits", []).insert(0, rec)
    append_log(
        state,
        category="AUDIT",
        severity="BLOCKER" if verdict in ("VETO_BLOCKER", "REJECT") else "INFO",
        actor_label=display_name(aud_ag),
        target_label=rec["target_label"],
        action=f"AUDIT_{verdict}",
        actor_context_pct=_safe_float(aud_ag.get("context_pct"), 0.0),
        detail=f"[{audit_id}] ({curr_stage}/{audit_type}) 裁定 {verdict}：{summary[:180]}",
        verdict=verdict,
        evidence_refs=[audit_id, *([supersedes_audit_id] if supersedes_audit_id else [])],
    )
    return rec


def _normalize_external_slot(expert_slot: Any, *, allow_none: bool = False) -> Optional[int]:
    if expert_slot is None:
        if allow_none:
            return None
        raise ValueError(f"INVALID_EXTERNAL_EXPERT_SLOT: expert_slot 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE} 的整数（当前 None）！")
    if isinstance(expert_slot, bool) or not isinstance(expert_slot, int) or not (1 <= expert_slot <= EXTERNAL_EXPERT_POOL_SIZE):
        raise ValueError(f"INVALID_EXTERNAL_EXPERT_SLOT: expert_slot 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE} 的整数（当前 {expert_slot!r}）！")
    return expert_slot


def _normalize_required_slots(required_slots: Any) -> tuple[int, ...]:
    if required_slots is None:
        return EXTERNAL_GATE_REQUIRED_SLOTS
    if isinstance(required_slots, (str, bytes)) or not isinstance(required_slots, (list, tuple, set)):
        raise ValueError(f"INVALID_REQUIRED_SLOTS: required_slots 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE} 的整数序列（当前 {required_slots!r}）！")
    norm = sorted({_normalize_external_slot(s) for s in required_slots})
    if not norm:
        raise ValueError("INVALID_REQUIRED_SLOTS: required_slots 不能为空！")
    return tuple(int(s) for s in norm if s is not None)


def _record_effective_external_slot(rec: dict[str, Any]) -> int:
    """历史未标注 expert_slot 的旧记录默认严格归属 1 号槽位，绝不假均摊到 2/3 号槽位。"""
    raw_s = rec.get("expert_slot")
    if isinstance(raw_s, int) and not isinstance(raw_s, bool) and 1 <= raw_s <= EXTERNAL_EXPERT_POOL_SIZE:
        return raw_s
    return 1


def _external_target_key(
    stage: str,
    iteration: int,
    experiment_id: str = "",
    expert_slot: Optional[int] = None,
) -> str:
    eid = str(experiment_id or "").strip()
    it = max(1, _safe_nonneg_int(iteration, 1) or 1)
    base = f"{str(stage or 'IDLE').strip()}#iter{it}#{eid or 'STAGE'}"
    if expert_slot is None:
        return base
    slot = _normalize_external_slot(expert_slot)
    return f"{base}#slot{slot}"


def _lookup_external_slot_thread(
    state: dict[str, Any],
    stage: str,
    iteration: int,
    experiment_id: str,
    slot: int,
) -> tuple[str, dict[str, Any]]:
    threads = state.get("external_expert_threads") if isinstance(state.get("external_expert_threads"), dict) else {}
    slot_key = _external_target_key(stage, iteration, experiment_id, slot)
    th = threads.get(slot_key)
    if isinstance(th, dict):
        return slot_key, th
    # 兼容旧版未分槽线程键：仅回退给 1 号槽位读取（不覆盖、不传染 2/3 号槽位）
    if slot == 1:
        legacy_key = _external_target_key(stage, iteration, experiment_id)
        legacy_th = threads.get(legacy_key)
        if isinstance(legacy_th, dict):
            return slot_key, legacy_th
    return slot_key, {}


def _resolve_live_log_path(rec: dict[str, Any]) -> str:
    existing = str(rec.get("live_log_path") or "").strip()
    if existing:
        return existing
    cid = str(rec.get("consult_id") or "").strip()
    if not cid or ".." in cid or "/" in cid or "\\" in cid or ":" in cid:
        return ""
    for ref_key in ("report_md_path", "report_json_path"):
        rp = str(rec.get(ref_key) or "").strip()
        if rp:
            cand = Path(rp).parent / f"{cid}_live.log"
            if cand.is_file():
                return str(cand)
    cand2 = DELIVERABLES_DIR / "external_consults" / f"{cid}_live.log"
    return str(cand2) if cand2.is_file() else ""


def mark_external_expert_slot_running(
    state: dict[str, Any],
    *,
    expert_slot: int,
    stage: Optional[str] = None,
    iteration: Optional[int] = None,
    experiment_id: str = "",
    mode: str = "GATE_REVIEW",
    kind: str = "",
    shard_scope: str = "",
    title: str = "",
    model: str = "",
    effort: str = "",
    run_token: str = "",
    persist: bool = True,
) -> dict[str, Any]:
    """标记指定外援槽位进入 RUNNING 态（供大屏只流动当前正在工作的蓝线）。"""
    slot = _normalize_external_slot(expert_slot)
    if slot is None:
        raise ValueError(f"INVALID_EXTERNAL_SLOT: expert_slot 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE}（当前 {expert_slot!r}）！")
    if not isinstance(state.get("external_expert_running"), dict):
        state["external_expert_running"] = {}
    eff_stage = str(stage or state.get("research_stage") or "IDLE").strip()
    eff_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1) if iteration is None else max(1, _safe_nonneg_int(iteration, 1) or 1)
    clean_eid = str(experiment_id or "").strip()
    eff_mode = str(mode or "GATE_REVIEW").strip().upper()
    entry = {
        "slot": slot,
        "stage": eff_stage,
        "iteration": eff_iter,
        "experiment_id": clean_eid,
        "mode": eff_mode if eff_mode in ("GATE_REVIEW", "DISCUSSION") else "GATE_REVIEW",
        "kind": str(kind or "").strip().upper(),
        "shard_scope": str(shard_scope or "").strip(),
        "title": str(title or "").strip(),
        "model": str(model or "").strip(),
        "effort": str(effort or "").strip().lower(),
        "run_token": str(run_token or "").strip(),
        "started_at": now_ts(),
    }
    state["external_expert_running"][str(slot)] = entry
    if persist:
        with state_file_lock():
            _merge_disk_external_state(state, active_run_slot=str(slot))
            save_state(state)
    return entry


@contextmanager
def _noop_ctx() -> Iterator[None]:
    yield


def clear_external_expert_slot_running(
    state: dict[str, Any],
    *,
    expert_slot: int,
    run_token: str = "",
    persist: bool = True,
) -> None:
    """清除指定外援槽位的 RUNNING 态标记（若指定 run_token 仅清除匹配运行）。"""
    slot = _normalize_external_slot(expert_slot)
    if slot is None:
        raise ValueError(f"INVALID_EXTERNAL_SLOT: expert_slot 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE}（当前 {expert_slot!r}）！")
    with (state_file_lock() if persist else _noop_ctx()):
        running_map = state.get("external_expert_running")
        if not isinstance(running_map, dict):
            return
        curr = running_map.get(str(slot))
        if curr is None:
            return
        if run_token and isinstance(curr, dict) and str(curr.get("run_token") or "") not in ("", run_token):
            return
        running_map.pop(str(slot), None)
        if persist:
            _merge_disk_external_state(state, skip_running_slot=str(slot), active_run_token=str(run_token or ""))
            save_state(state)


def _format_external_slot_breakdown(gate: dict[str, Any]) -> str:
    ps = gate.get("per_slot_status") if isinstance(gate.get("per_slot_status"), dict) else {}
    if not ps:
        return ""
    parts = [f"票数={ps.get('approved_count', 0)}/{ps.get('required_count', len(EXTERNAL_GATE_REQUIRED_SLOTS))}"]
    for label, key in (
        ("approved", "approved_slots"),
        ("pending", "pending_slots"),
        ("running", "running_slots"),
        ("revise", "revise_slots"),
        ("stale", "stale_slots"),
        ("fatal", "fatal_slots"),
        ("error", "error_slots"),
    ):
        vals = ps.get(key) or []
        if vals:
            parts.append(f"{label}={vals}")
    return ", ".join(parts)


def _canonical_external_verdict(verdict: str) -> str:
    raw = str(verdict or "").strip().upper()
    mapping = {
        "APPROVE": "APPROVE",
        "ADVISORY_PASS": "APPROVE",
        "PASS": "APPROVE",
        "REVISE": "REVISE",
        "ADVISORY_CONCERNS": "REVISE",
        "CONCERNS": "REVISE",
        "REJECT_FATAL": "REJECT_FATAL",
        "ADVISORY_BLOCKER": "REJECT_FATAL",
        "BLOCKER": "REJECT_FATAL",
        "ARBITRATION_APPROVED": "ARBITRATION_APPROVED",
        "DISCUSSION_NOTE": "DISCUSSION_NOTE",
        "ERROR": "ERROR",
    }
    return mapping.get(raw, raw or "ERROR")


def _is_external_gate_record(rec: dict[str, Any]) -> bool:
    mode = str(rec.get("mode") or "").strip().upper()
    if mode:
        return mode == "GATE_REVIEW"
    # Legacy v12.18/v12.19 record without explicit mode
    cv = _canonical_external_verdict(str(rec.get("verdict") or ""))
    return cv in ("APPROVE", "REVISE", "REJECT_FATAL", "ARBITRATION_APPROVED") or (
        str(rec.get("kind") or "").strip().upper() in EXTERNAL_GATE_REVIEW_KINDS
    )


def _internal_audit_snapshot(state: dict[str, Any], stage: str, iteration: int, experiment_id: str = "") -> str:
    eid = str(experiment_id or "").strip()
    vetoes = [
        v for v in get_unresolved_stage_vetoes(state, stage, iteration=iteration)
        if (not eid) or str(v.get("experiment_id") or "").strip() in ("", eid)
    ]
    if vetoes:
        return "VETO_BLOCKER"
    expected = STAGE_AUDITOR_ROLES.get(stage, ())
    if not expected:
        return "PENDING"
    passes = [
        a for a in state.get("audits", [])
        if isinstance(a, dict)
        and _infer_audit_stage(a) == stage
        and (max(1, _safe_nonneg_int(a.get("iteration"), 1) or 1)) == iteration
        and a.get("verdict") == "PASS"
        and ((not eid) or str(a.get("experiment_id") or "").strip() == eid)
    ]
    passed_roles = {_infer_auditor_role_id(a) for a in passes if _infer_auditor_role_id(a)}
    if all(r in passed_roles for r in expected):
        return "PASS"
    return "PENDING"


def _check_perf_lock_stale(
    state: dict[str, Any],
    target_stage: str,
    target_iter: int,
    exp_id: str,
    *,
    seen_paths: Optional[set[str]] = None,
) -> list[dict[str, str]]:
    if target_stage != "EXP_EXECUTION" or not exp_id:
        return []
    import sys

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from external_expert import detect_stale_files

    locked_map = state.get("perf_locked_hashes") if isinstance(state.get("perf_locked_hashes"), dict) else {}
    lock_entry = locked_map.get(f"iter{target_iter}#{exp_id}")
    if not isinstance(lock_entry, dict):
        return []
    seen = seen_paths if seen_paths is not None else set()
    out: list[dict[str, str]] = []
    # 支持多槽不同 workdir 的分槽锁（slot_locks），并保留顶层 file_hashes 向后兼容
    slot_locks = lock_entry.get("slot_locks") if isinstance(lock_entry.get("slot_locks"), dict) else {}
    checked_any = False
    if slot_locks:
        for s_entry in slot_locks.values():
            if not (isinstance(s_entry, dict) and isinstance(s_entry.get("file_hashes"), dict) and s_entry["file_hashes"]):
                continue
            checked_any = True
            s_base = Path(s_entry["workdir"]) if str(s_entry.get("workdir") or "").strip() else BASE_DIR
            for sf in detect_stale_files(s_entry["file_hashes"], base_dir=s_base):
                sp = str(sf.get("path") or "")
                if sp not in seen:
                    out.append({"path": sp, "reason": f"PERF_LOCK_{sf.get('reason', 'MODIFIED')}"})
                    seen.add(sp)
    if (not checked_any) and isinstance(lock_entry.get("file_hashes"), dict) and lock_entry["file_hashes"]:
        lock_base = Path(lock_entry["workdir"]) if str(lock_entry.get("workdir") or "").strip() else BASE_DIR
        for sf in detect_stale_files(lock_entry["file_hashes"], base_dir=lock_base):
            sp = str(sf.get("path") or "")
            if sp not in seen:
                out.append({"path": sp, "reason": f"PERF_LOCK_{sf.get('reason', 'MODIFIED')}"})
                seen.add(sp)
    return out


def _evaluate_single_external_slot(
    state: dict[str, Any],
    target_stage: str,
    target_iter: int,
    exp_id: str,
    slot: int,
    *,
    check_disk_hashes: bool = True,
    internal_st: Optional[str] = None,
) -> dict[str, Any]:
    import sys

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from external_expert import detect_stale_files

    is_mandatory = target_stage in EXTERNAL_MANDATORY_STAGES
    slot_key, slot_th = _lookup_external_slot_thread(state, target_stage, target_iter, exp_id, slot)
    eff_internal_st = _internal_audit_snapshot(state, target_stage, target_iter, exp_id) if internal_st is None else internal_st

    running_map = state.get("external_expert_running") if isinstance(state.get("external_expert_running"), dict) else {}
    raw_run = running_map.get(str(slot))
    running_info = (
        raw_run
        if isinstance(raw_run, dict)
        and str(raw_run.get("stage") or "").strip() == target_stage
        and (max(1, _safe_nonneg_int(raw_run.get("iteration"), 1) or 1)) == target_iter
        and str(raw_run.get("experiment_id") or "").strip() == exp_id
        else None
    )
    is_running_any = running_info is not None
    running_mode = str(running_info.get("mode") or "").strip().upper() if running_info else ""
    running_title = str(running_info.get("title") or "").strip() if running_info else ""
    is_running_gate = is_running_any and running_mode == "GATE_REVIEW"

    slot_stage_recs = [
        c for c in state.get("external_consults", [])
        if isinstance(c, dict)
        and str(c.get("stage") or "").strip() == target_stage
        and (max(1, _safe_nonneg_int(c.get("iteration"), 1) or 1)) == target_iter
        and str(c.get("experiment_id") or "").strip() == exp_id
        and _record_effective_external_slot(c) == slot
    ]
    gate_recs = [c for c in slot_stage_recs if _is_external_gate_record(c)]

    if not gate_recs:
        early_stale = _check_perf_lock_stale(state, target_stage, target_iter, exp_id) if check_disk_hashes else []
        if is_running_gate:
            status = "RUNNING"
            approved = False
        elif early_stale:
            status = "STALE"
            approved = False
        else:
            status = "PENDING" if is_mandatory else "OPTIONAL"
            approved = not is_mandatory
        return {
            "slot": slot,
            "node_id": f"NODE_EXTERNAL_CODEX_{slot}",
            "target_key": slot_key,
            "shard_scope": str((running_info or {}).get("shard_scope") or slot_th.get("shard_scope") or "").strip(),
            "mandatory": is_mandatory,
            "status": status,
            "approved": approved,
            "running": is_running_any,
            "running_mode": running_mode,
            "running_title": running_title,
            "latest_consult_id": "",
            "latest_verdict": "",
            "latest_kind": str((running_info or {}).get("kind") or ""),
            "latest_title": running_title,
            "latest_created_at": "",
            "live_log_path": "",
            "report_md_path": "",
            "bound_file_count": 0,
            "bound_files": [],
            "review_round": 0,
            "reject_streak": 0,
            "open_blocker_count": 0,
            "open_blockers": [],
            "minor_note_count": 0,
            "stale_files": early_stale,
            "conflict_detected": False,
            "arbitration_needed": False,
            "internal_audit_status": eff_internal_st,
            "stage_consult_count": len(slot_stage_recs),
            "gate_consult_count": 0,
            "lifecycle_exempt": EXTERNAL_EXPERT_LIFECYCLE_EXEMPT,
        }

    latest = gate_recs[0]
    cv = _canonical_external_verdict(str(latest.get("verdict") or ""))
    lst = str(latest.get("status") or "").strip().upper()
    open_blockers = [
        b for b in (latest.get("blocking_issues") or [])
        if isinstance(b, dict) and str(b.get("status") or "OPEN").strip().upper() != "FIXED"
    ]
    minor_notes = [m for m in (latest.get("minor_notes") or []) if isinstance(m, dict)]
    latest_hashes = latest.get("file_hashes") if isinstance(latest.get("file_hashes"), dict) else {}
    shard_scope = str(
        latest.get("shard_scope")
        or (running_info or {}).get("shard_scope")
        or slot_th.get("shard_scope")
        or ""
    ).strip()

    reject_streak = 0
    for r in gate_recs:
        if str(r.get("provider") or "").strip() == "human_arbitration":
            break
        rv = _canonical_external_verdict(str(r.get("verdict") or ""))
        if rv in ("APPROVE", "ARBITRATION_APPROVED") and str(r.get("status") or "").strip().upper() == "COMPLETED":
            break
        if rv in ("REVISE", "REJECT_FATAL"):
            reject_streak += 1

    stale_files: list[dict[str, str]] = []
    seen_stale_paths: set[str] = set()
    if check_disk_hashes and latest_hashes:
        hash_base = Path(latest["workdir"]) if str(latest.get("workdir") or "").strip() else BASE_DIR
        for sf in detect_stale_files(latest_hashes, base_dir=hash_base):
            stale_files.append(sf)
            seen_stale_paths.add(str(sf.get("path") or ""))
    if check_disk_hashes and target_stage == "EXP_EXECUTION" and exp_id:
        stale_files.extend(_check_perf_lock_stale(state, target_stage, target_iter, exp_id, seen_paths=seen_stale_paths))

    conflict_detected = (
        (eff_internal_st == "PASS" and cv in ("REVISE", "REJECT_FATAL"))
        or (eff_internal_st == "VETO_BLOCKER" and cv == "APPROVE")
    )
    is_human_arb = (str(latest.get("provider") or "").strip() == "human_arbitration" and lst == "COMPLETED")
    arbitration_needed = False
    if not is_human_arb and cv in ("REVISE", "REJECT_FATAL"):
        if reject_streak >= EXTERNAL_MAX_REVISE_ROUNDS:
            arbitration_needed = True
        elif conflict_detected and cv == "REJECT_FATAL":
            arbitration_needed = True

    if is_running_gate:
        g_status = "RUNNING"
        approved = False
    elif cv in ("APPROVE", "ARBITRATION_APPROVED") and lst == "COMPLETED":
        if stale_files:
            g_status = "STALE"
            approved = False
        elif conflict_detected:
            g_status = "CONFLICT"
            approved = False
        else:
            g_status = "APPROVED"
            approved = True
    elif arbitration_needed:
        g_status = "ARBITRATION"
        approved = False
    elif cv == "REJECT_FATAL":
        g_status = "BLOCKED"
        approved = False
    elif cv == "REVISE":
        g_status = "NEEDS_REVISION"
        approved = False
    else:
        g_status = "ERROR"
        approved = False

    return {
        "slot": slot,
        "node_id": f"NODE_EXTERNAL_CODEX_{slot}",
        "target_key": slot_key,
        "shard_scope": shard_scope,
        "mandatory": is_mandatory,
        "status": g_status,
        "approved": approved,
        "running": is_running_any,
        "running_mode": running_mode,
        "running_title": running_title,
        "latest_consult_id": str(latest.get("consult_id") or ""),
        "latest_verdict": cv,
        "latest_kind": str(latest.get("kind") or ""),
        "latest_title": str(latest.get("title") or ""),
        "latest_created_at": str(latest.get("created_at") or ""),
        "live_log_path": _resolve_live_log_path(latest),
        "report_md_path": str(latest.get("report_md_path") or ""),
        "bound_file_count": len(latest_hashes),
        "bound_files": list(latest_hashes.keys()),
        "review_round": max(1, _safe_nonneg_int(latest.get("review_round"), 1) or 1),
        "reject_streak": reject_streak,
        "open_blocker_count": len(open_blockers),
        "open_blockers": open_blockers,
        "minor_note_count": len(minor_notes),
        "stale_files": stale_files,
        "conflict_detected": conflict_detected,
        "arbitration_needed": arbitration_needed,
        "internal_audit_status": eff_internal_st,
        "stage_consult_count": len(slot_stage_recs),
        "gate_consult_count": len(gate_recs),
        "lifecycle_exempt": EXTERNAL_EXPERT_LIFECYCLE_EXEMPT,
    }


def _evaluate_single_external_target(
    state: dict[str, Any],
    target_stage: str,
    target_iter: int,
    exp_id: str = "",
    *,
    check_disk_hashes: bool = True,
    required_slots: Optional[tuple[int, ...] | list[int]] = EXTERNAL_GATE_REQUIRED_SLOTS,
) -> dict[str, Any]:
    req_slots = _normalize_required_slots(required_slots)
    is_mandatory = target_stage in EXTERNAL_MANDATORY_STAGES
    target_key = _external_target_key(target_stage, target_iter, exp_id)
    internal_st = _internal_audit_snapshot(state, target_stage, target_iter, exp_id)
    stage_recs = [
        c for c in state.get("external_consults", [])
        if isinstance(c, dict)
        and str(c.get("stage") or "").strip() == target_stage
        and (max(1, _safe_nonneg_int(c.get("iteration"), 1) or 1)) == target_iter
        and str(c.get("experiment_id") or "").strip() == exp_id
    ]

    per_slot: dict[str, dict[str, Any]] = {}
    for s in range(1, EXTERNAL_EXPERT_POOL_SIZE + 1):
        per_slot[str(s)] = _evaluate_single_external_slot(
            state,
            target_stage,
            target_iter,
            exp_id,
            s,
            check_disk_hashes=check_disk_hashes,
            internal_st=internal_st,
        )

    req_items = [per_slot[str(s)] for s in req_slots]
    approved_slots = [s for s in req_slots if per_slot[str(s)]["approved"] and not per_slot[str(s)]["stale_files"] and not per_slot[str(s)]["conflict_detected"]]
    pending_slots = [s for s in req_slots if per_slot[str(s)]["status"] in ("PENDING", "OPTIONAL")]
    running_slots = [s for s in req_slots if per_slot[str(s)]["status"] == "RUNNING"]
    revise_slots = [s for s in req_slots if per_slot[str(s)]["status"] == "NEEDS_REVISION"]
    stale_slots = [s for s in req_slots if per_slot[str(s)]["status"] == "STALE"]
    fatal_slots = [s for s in req_slots if per_slot[str(s)]["status"] in ("BLOCKED", "ARBITRATION", "CONFLICT")]
    error_slots = [s for s in req_slots if per_slot[str(s)]["status"] == "ERROR"]

    per_slot_status = {
        "required_slots": list(req_slots),
        "approved_slots": approved_slots,
        "pending_slots": pending_slots,
        "running_slots": running_slots,
        "revise_slots": revise_slots,
        "stale_slots": stale_slots,
        "fatal_slots": fatal_slots,
        "error_slots": error_slots,
        "approved_count": len(approved_slots),
        "required_count": len(req_slots),
        "unanimous": len(approved_slots) == len(req_slots),
    }

    # 去重聚合全部必审槽位的 stale_files 与阻塞项（复制字典附带 expert_slot）
    stale_files: list[dict[str, str]] = []
    seen_stale_paths: set[str] = set()
    open_blockers: list[dict[str, Any]] = []
    for item in req_items:
        for sf in item["stale_files"]:
            sp = str(sf.get("path") or "")
            if sp not in seen_stale_paths:
                stale_files.append({**sf, "expert_slot": item["slot"]})
                seen_stale_paths.add(sp)
        for b in item["open_blockers"]:
            open_blockers.append({**b, "expert_slot": item["slot"]})

    conflict_detected = any(item["conflict_detected"] for item in req_items)
    arbitration_needed = any(item["arbitration_needed"] for item in req_items)
    minor_note_count = sum(item["minor_note_count"] for item in req_items)

    if not is_mandatory:
        if running_slots:
            g_status = "RUNNING"
            approved = False
        elif stale_files:
            g_status = "STALE"
            approved = False
        elif fatal_slots:
            g_status = next((per_slot[str(s)]["status"] for s in fatal_slots), "BLOCKED")
            approved = False
        else:
            g_status = "OPTIONAL"
            approved = True
        lead_item = next((i for i in req_items if i["latest_consult_id"]), req_items[0])
    else:
        priority = ("ARBITRATION", "BLOCKED", "CONFLICT", "STALE", "RUNNING", "NEEDS_REVISION", "ERROR", "PENDING", "APPROVED")
        g_status = "APPROVED"
        for st_name in priority:
            if any(item["status"] == st_name for item in req_items):
                g_status = st_name
                break
        lead_item = next((item for item in req_items if item["status"] == g_status), req_items[0])
        approved = (
            len(approved_slots) == len(req_slots)
            and not stale_files
            and not conflict_detected
        )

    return {
        "stage": target_stage,
        "iteration": target_iter,
        "experiment_id": exp_id,
        "target_key": target_key,
        "mandatory": is_mandatory,
        "status": g_status,
        "approved": approved,
        "latest_consult_id": lead_item["latest_consult_id"],
        "latest_verdict": lead_item["latest_verdict"],
        "latest_kind": lead_item["latest_kind"],
        "latest_title": lead_item["latest_title"],
        "latest_created_at": lead_item["latest_created_at"],
        "review_round": lead_item["review_round"],
        "reject_streak": max((item["reject_streak"] for item in req_items), default=0),
        "open_blocker_count": len(open_blockers),
        "open_blockers": open_blockers,
        "minor_note_count": minor_note_count,
        "stale_files": stale_files,
        "conflict_detected": conflict_detected,
        "arbitration_needed": arbitration_needed,
        "internal_audit_status": internal_st,
        "stage_consult_count": len(stage_recs),
        "required_slots": list(req_slots),
        "per_slot": per_slot,
        "per_slot_status": per_slot_status,
        "per_experiment": {},
        "lifecycle_exempt": EXTERNAL_EXPERT_LIFECYCLE_EXEMPT,
    }


def get_external_expert_gate_status(
    state: dict[str, Any],
    stage: Optional[str] = None,
    *,
    iteration: Optional[int] = None,
    experiment_id: str = "",
    check_disk_hashes: bool = True,
    required_slots: Optional[tuple[int, ...] | list[int]] = EXTERNAL_GATE_REQUIRED_SLOTS,
) -> dict[str, Any]:
    """
    v13.1 全阶段 + 3 槽位并行分片审查 + 3/3 全票通过硬锁 + PERF_OPT 算子锁 + SHA-256 防偷改 + 防死锁仲裁：
    1. 关口分级：仅 `IDLE` 为可选（`OPTIONAL`）；阶段 1–7（含 `SURVEY` 与 `PERF_OPT`）全部必过；
    2. 3 槽全票：默认 `required_slots=(1, 2, 3)`，任一必审槽位未审(`PENDING`)、审中(`RUNNING`)、返修(`NEEDS_REVISION`)、
       打回(`BLOCKED`/`ARBITRATION`)、冲突(`CONFLICT`)、报错(`ERROR`)或文件变更(`STALE`)一律 `approved=False`；
    3. 靶向隔离：阶段 4/5/6 (`CODE_IMPL` / `PERF_OPT` / `EXP_EXECUTION`) 逐个核验所有存活实验组（`experiment_id`），绝不“审 A 放 B”；
       已斩杀分支不死锁其余存活分支；
    4. 防偷改：逐槽比对送审时记录的 `file_hashes` 与当前磁盘 SHA-256，任意文件改动或删除即判该槽 `STALE` 失效待重审；
    5. 防死锁：同一槽位连续返修打回 `>= 10` 轮，或与内部审查官结论发生致命冲突（`REJECT_FATAL`）自动置 `ARBITRATION`；
    6. `DISCUSSION` 自由讨论模式永远不触碰闸门状态；历史无 `expert_slot` 记录默认归属 1 号槽位。
    """
    req_slots = _normalize_required_slots(required_slots)
    target_stage = str(stage or state.get("research_stage") or "IDLE").strip()
    target_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1) if iteration is None else max(1, _safe_nonneg_int(iteration, 1) or 1)
    clean_eid = str(experiment_id or "").strip()

    if target_stage in PER_EXPERIMENT_STAGES and not clean_eid:
        active_exps = [
            e for e in state.get("experiments", [])
            if isinstance(e, dict)
            and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == target_iter
            and e.get("status") not in KILLED_EXPERIMENT_STATUSES
            and str(e.get("exp_id") or "").strip()
        ]
        if active_exps:
            per_exp = {
                str(e["exp_id"]).strip(): _evaluate_single_external_target(
                    state,
                    target_stage,
                    target_iter,
                    str(e["exp_id"]).strip(),
                    check_disk_hashes=check_disk_hashes,
                    required_slots=req_slots,
                )
                for e in active_exps
            }
            priority = ("ARBITRATION", "BLOCKED", "CONFLICT", "STALE", "RUNNING", "NEEDS_REVISION", "ERROR", "PENDING", "APPROVED")
            worst_st = "APPROVED"
            for st_name in priority:
                if any(v["status"] == st_name for v in per_exp.values()):
                    worst_st = st_name
                    break
            worst_item = next(v for v in per_exp.values() if v["status"] == worst_st)
            agg = dict(worst_item)
            agg["experiment_id"] = ""
            agg["worst_experiment_id"] = worst_item["experiment_id"]
            agg["target_key"] = _external_target_key(target_stage, target_iter, "")
            agg["approved"] = all(v["approved"] for v in per_exp.values())
            agg["open_blocker_count"] = sum(v["open_blocker_count"] for v in per_exp.values())
            agg["open_blockers"] = [
                {**b, "experiment_id": b.get("experiment_id") or v["experiment_id"]}
                for v in per_exp.values()
                for b in v["open_blockers"]
            ]
            agg["stale_files"] = [
                {**sf, "experiment_id": sf.get("experiment_id") or v["experiment_id"]}
                for v in per_exp.values()
                for sf in v["stale_files"]
            ]
            agg["conflict_detected"] = any(v["conflict_detected"] for v in per_exp.values())
            agg["arbitration_needed"] = any(v["arbitration_needed"] for v in per_exp.values())
            agg["stage_consult_count"] = sum(
                1 for c in state.get("external_consults", [])
                if isinstance(c, dict)
                and str(c.get("stage") or "").strip() == target_stage
                and (max(1, _safe_nonneg_int(c.get("iteration"), 1) or 1)) == target_iter
            )
            agg["per_experiment"] = per_exp
            return agg

    return _evaluate_single_external_target(
        state,
        target_stage,
        target_iter,
        clean_eid,
        check_disk_hashes=check_disk_hashes,
        required_slots=req_slots,
    )


def build_stage_evidence_pack(
    state: dict[str, Any],
    stage: str,
    workdir: Path,
    *,
    experiment_id: str = "",
) -> tuple[str, list[str]]:
    """自动打包当前阶段必读证据摘要与安全磁盘附件（尸检报告 / 论文接收表 / 内部裁定 / git diff）。"""
    import subprocess

    curr_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    lines = [f"- 当前阶段：`{stage}`（迭代 `#{curr_iter}`，目标：`{experiment_id or 'STAGE'}`）"]
    auto_files: list[str] = []

    papers = [p for p in state.get("papers", []) if isinstance(p, dict)]
    if stage in ("SURVEY", "IDEA_DESIGN", "VERIFY_CONCLUDE") and papers:
        lines.append(f"- 论文实证库（共 {len(papers)} 篇，节选前 12 篇）：")
        for p in papers[:12]:
            lines.append(f"  - `{p.get('paper_id', '')}` [{p.get('acceptance_status', 'UNVERIFIED')}] {str(p.get('title', ''))[:90]}")

    killed = [k for k in state.get("killed_ideas", []) if isinstance(k, dict)]
    if killed and stage in ("IDEA_DESIGN", "EXP_PLAN"):
        lines.append(f"- 历史已斩杀 Idea 避坑清单（{len(killed)} 项）：")
        for k in killed:
            lessons = "；".join(_as_str_list(k.get("do_not_repeat_lessons"))[:4])
            lines.append(f"  - `{k.get('kill_id', '')}` {k.get('idea_id', '')}: {lessons}")
            vf = str(k.get("vault_file") or "").strip()
            if vf:
                cand_vf = Path(vf)
                if not cand_vf.is_absolute():
                    cand_vf = (BASE_DIR / vf) if (BASE_DIR / vf).is_file() else (VAULT_DIR / cand_vf.name)
                if cand_vf.is_file():
                    auto_files.append(str(cand_vf.resolve()))

    if stage in PER_EXPERIMENT_STAGES and experiment_id:
        if stage == "EXP_EXECUTION":
            locked_map = state.get("perf_locked_hashes") if isinstance(state.get("perf_locked_hashes"), dict) else {}
            lock_entry = locked_map.get(f"iter{curr_iter}#{experiment_id}")
            if isinstance(lock_entry, dict) and isinstance(lock_entry.get("file_hashes"), dict) and lock_entry["file_hashes"]:
                lines.append(f"- 阶段 5 `PERF_OPT` 锁定指纹（{len(lock_entry['file_hashes'])} 份，源自 `{lock_entry.get('consult_id', '')}`）：禁止在阶段 6 篡改算子或关停加速！")
                lock_stale = _check_perf_lock_stale(state, stage, curr_iter, experiment_id)
                if lock_stale:
                    lines.append("  - ⚠️ **检测到锁定文件已被改动/删除**：" + ", ".join(f"{s['path']}({s['reason']})" for s in lock_stale))
        exp = next((e for e in state.get("experiments", []) if isinstance(e, dict) and e.get("exp_id") == experiment_id), None)
        if exp:
            lines.append(f"- 实验组：`{exp.get('exp_id')}` · {exp.get('name', '')} · milestone=`{exp.get('milestone', '')}` · status=`{exp.get('status', '')}`")
        if (workdir / ".git").exists():
            try:
                dstat = subprocess.run(["git", "diff", "--stat"], cwd=str(workdir), capture_output=True, text=True, timeout=5, shell=False)
                if dstat.returncode == 0 and dstat.stdout.strip():
                    lines.append("```diff\n" + dstat.stdout.strip()[:4000] + "\n```")
            except Exception:
                pass

    if stage == "VERIFY_CONCLUDE":
        exps = [e for e in state.get("experiments", []) if isinstance(e, dict) and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == curr_iter]
        if exps:
            lines.append("- 本轮实验分支：" + ", ".join(f"{e.get('exp_id')}({e.get('status')})" for e in exps))

    # Attach latest internal auditor verdicts for cross-model arbitration awareness
    int_audits = [
        a for a in state.get("audits", [])
        if isinstance(a, dict)
        and _infer_audit_stage(a) == stage
        and (max(1, _safe_nonneg_int(a.get("iteration"), 1) or 1)) == curr_iter
        and ((not experiment_id) or str(a.get("experiment_id") or "").strip() == experiment_id)
    ][:6]
    if int_audits:
        lines.append("- 内部审查官最新裁定（仅供参考对比，请保持完全独立判断）：")
        for a in int_audits:
            lines.append(f"  - `{a.get('audit_id', '')}` [{a.get('verdict', '')}] {a.get('auditor_role', '')}: {str(a.get('summary', ''))[:100]}")

    return "\n".join(lines), auto_files[:5]


def advance_stage(
    state: dict[str, Any],
    next_stage: str,
    *,
    approved_by: str = "最高权限用户（你）",
    summary: str = "",
    archive_previous_stage_agents: bool = True,
    require_stage_audit_pass: bool = True,
    require_external_expert_approval: bool = True,
    supreme_override_reason: str = "",
) -> tuple[dict[str, Any], list[str]]:
    """
    严格按序推进科研阶段（IDLE→SURVEY→IDEA_DESIGN→EXP_PLAN→CODE_IMPL→PERF_OPT→EXP_EXECUTION→VERIFY_CONCLUDE）：
    1. 全局冻结时严禁推进；禁止跳级跨阶段；
    2. 校验当前阶段出口严审闸门（同阶段未闭环 VETO_BLOCKER 必须先清零，须有本阶段独立审核 PASS，
       且默认须同时取得常驻联网外援专家 Codex 的 APPROVE 认可；未获认可须按意见整改重审，
       仅当最高权限用户显式填写 supreme_override_reason 时方可特批放行并记入审计日志）；
    3. 自动将上一阶段已完结的专职子会话无损封存入沉淀库，并返回待守护层 manage_subagents(kill) 回收的旧会话列表
       （100% 保护唯一科研主管、全局治理角色与免生命周期换代的蓝色外援节点！），从代码层杜绝跨阶段角色混用；
    4. 自动原子落盘检查点快照。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），请先解冻再推进阶段！")
    curr_stage = state.get("research_stage", "IDLE")
    if curr_stage not in STAGE_INDEX:
        raise ValueError(f"INVALID_CURRENT_STAGE: 当前状态阶段 {curr_stage!r} 非法，拒绝推进！")
    if next_stage not in STAGE_ORDER:
        raise ValueError(f"INVALID_NEXT_STAGE: {next_stage} 不在合法七阶段 {STAGE_ORDER} 中")
    curr_idx = STAGE_INDEX[curr_stage]
    next_idx = STAGE_INDEX[next_stage]
    if next_idx != curr_idx + 1:
        raise RuntimeError(
            f"STAGE_ORDER_VIOLATION: 当前处于 {curr_stage} (idx={curr_idx})，仅允许顺序推进至下一阶段，严禁跳级进入 {next_stage}！"
        )

    # 当前阶段出口严审闸门（按当前 research_iteration 隔离；阶段 4 硬核要求每个活跃实验组都齐备 code_auditor + experiment_auditor 双审 PASS！）
    curr_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    if curr_stage in STAGE_ORDER:
        unresolved_vetoes = get_unresolved_stage_vetoes(state, curr_stage, iteration=curr_iter)
        if unresolved_vetoes and not (supreme_override_reason or "").strip():
            ids = [a.get("audit_id", "UNKNOWN") for a in unresolved_vetoes]
            raise RuntimeError(
                f"STAGE_AUDIT_VETO_UNRESOLVED: 阶段 {curr_stage}（迭代 #{curr_iter}）仍存在未闭环的 VETO_BLOCKER 严审单 {ids}，未整改重审 PASS 前严禁推进至 {next_stage}！"
            )
        if require_stage_audit_pass and not (supreme_override_reason or "").strip():
            stage_passes = [
                a for a in state.get("audits", [])
                if isinstance(a, dict)
                and _infer_audit_stage(a) == curr_stage
                and (max(1, _safe_nonneg_int(a.get("iteration"), 1) or 1)) == curr_iter
                and a.get("verdict") == "PASS"
            ]
            expected_auditors = STAGE_AUDITOR_ROLES.get(curr_stage, ())
            if not stage_passes:
                raise RuntimeError(
                    f"STAGE_EXIT_AUDIT_PASS_REQUIRED: 阶段 {curr_stage}（迭代 #{curr_iter}）尚未取得本轮独立审核官 {list(expected_auditors)} 的 PASS 放行单，严禁推进至 {next_stage}！"
                )
            # 对要求双审的阶段（如阶段 4 必须同时具备 code_auditor + experiment_auditor）逐角色核验，杜绝单审或篡改 JSON 漏网！
            passed_roles = {_infer_auditor_role_id(a) for a in stage_passes if _infer_auditor_role_id(a)}
            missing_roles = [r for r in expected_auditors if r not in passed_roles]
            if missing_roles:
                raise RuntimeError(
                    f"STAGE_EXIT_DUAL_AUDIT_INCOMPLETE: 阶段 {curr_stage}（迭代 #{curr_iter}）缺少必审角色 {missing_roles} 的 PASS 放行单（严禁单审蒙混进入 {next_stage}）！"
                )
            if curr_stage in PER_EXPERIMENT_STAGES:
                iter_exps = [
                    e for e in state.get("experiments", [])
                    if isinstance(e, dict) and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == curr_iter
                ]
                active_exps = [e for e in iter_exps if e.get("status") not in KILLED_EXPERIMENT_STATUSES]
                if iter_exps and not active_exps:
                    raise RuntimeError(
                        f"STAGE4_NO_SURVIVING_EXPERIMENTS: 阶段 {curr_stage}（迭代 #{curr_iter}）全部 {len(iter_exps)} 个实验组均已斩杀，无存活实证分支，请调用 rewind_stage() 科学回退，严禁空手推进至 {next_stage}！"
                    )
                for exp in active_exps:
                    eid = str(exp.get("exp_id") or "").strip()
                    exp_pass_roles = {
                        _infer_auditor_role_id(a)
                        for a in stage_passes
                        if str(a.get("experiment_id") or "").strip() == eid and _infer_auditor_role_id(a)
                    }
                    missing_exp_roles = [r for r in expected_auditors if r not in exp_pass_roles]
                    if missing_exp_roles:
                        raise RuntimeError(
                            f"STAGE4_EXPERIMENT_AUDIT_INCOMPLETE: 阶段 {curr_stage} 活跃实验组 {eid} 缺少 {missing_exp_roles} 的 PASS 放行单，严禁带未审实验进入 {next_stage}！"
                        )
        if require_external_expert_approval and not (supreme_override_reason or "").strip():
            ext_gate = get_external_expert_gate_status(state, curr_stage, iteration=curr_iter)
            if not ext_gate["approved"]:
                cid_note = f" · {ext_gate['latest_consult_id']}" if ext_gate["latest_consult_id"] else ""
                blocked_exps = [eid for eid, v in (ext_gate.get("per_experiment") or {}).items() if isinstance(v, dict) and not v.get("approved")]
                exp_note = f" · exp={','.join(blocked_exps)}" if blocked_exps else (f" · exp={ext_gate['experiment_id']}" if ext_gate.get("experiment_id") else "")
                slot_note = _format_external_slot_breakdown(ext_gate)
                slot_suffix = f" · {slot_note}" if slot_note else ""
                stale_note = f"（已改动文件: {[f['path'] for f in ext_gate['stale_files']]}）" if ext_gate.get("stale_files") else ""
                arb_note = f"（已触发致命冲突/{EXTERNAL_MAX_REVISE_ROUNDS}轮返修熔断，请调用 resolve_external_arbitration() 由最高权限用户裁决！）" if ext_gate.get("arbitration_needed") else ""
                raise RuntimeError(
                    f"STAGE_EXTERNAL_EXPERT_GATE_BLOCKED[{ext_gate['status']}]: 阶段 {curr_stage}（迭代 #{curr_iter}{exp_note}{slot_suffix}）"
                    f"尚未取得外援专家 Codex ({state.get('external_expert_model') or 'gpt-6.3-astra'} / {state.get('external_expert_effort') or 'high'}) 3/3 全票有效认可（当前={ext_gate['status']}{cid_note}）{stale_note}{arb_note}，"
                    f"未获全票 APPROVE 且指纹最新前严禁推进至 {next_stage}！"
                )
        if (supreme_override_reason or "").strip():
            append_log(
                state,
                category="STAGE_GATE",
                severity="BLOCKER",
                actor_label=approved_by,
                target_label=f"{curr_stage} → {next_stage}",
                action="SUPREME_OVERRIDE_STAGE_ADVANCE",
                detail=f"最高权限用户显式特批越闸推进 {curr_stage} → {next_stage}：{supreme_override_reason}",
                verdict="SUPREME_OVERRIDE",
                evidence_refs=[curr_stage, next_stage],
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
            if not isinstance(ag, dict):
                continue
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
    _sync_active_chief_pointers(state)

    # 阶段 5 (PERF_OPT) 过审进入阶段 6 (EXP_EXECUTION) 时，锁定各实验组过审算子/代码 SHA-256 指纹，防正式实验前偷改！
    if curr_stage == "PERF_OPT" and next_stage == "EXP_EXECUTION":
        if not isinstance(state.get("perf_locked_hashes"), dict):
            state["perf_locked_hashes"] = {}
        active_lock_exps = [
            str(e.get("exp_id") or "").strip()
            for e in state.get("experiments", [])
            if isinstance(e, dict)
            and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == curr_iter
            and e.get("status") not in KILLED_EXPERIMENT_STATUSES
            and str(e.get("exp_id") or "").strip()
        ]
        for eid in active_lock_exps:
            union_hashes: dict[str, str] = {}
            slot_locks: dict[str, dict[str, Any]] = {}
            lock_cids: list[str] = []
            primary_wd = str(BASE_DIR)
            for s in EXTERNAL_GATE_REQUIRED_SLOTS:
                _, th = _lookup_external_slot_thread(state, "PERF_OPT", curr_iter, eid, s)
                th_approved = isinstance(th, dict) and _canonical_external_verdict(str(th.get("last_verdict") or "")) in ("APPROVE", "ARBITRATION_APPROVED")
                # 若该槽线程存在但最新裁定并非 APPROVE（如已被 FORCE_REVISE / REVISE 撤回），绝不回捞历史旧 APPROVE 锁哈希！
                if th and not th_approved:
                    continue
                s_hashes = dict(th["file_hashes"]) if (th_approved and isinstance(th.get("file_hashes"), dict) and th["file_hashes"]) else {}
                s_cid = str(th.get("last_consult_id") or "") if th_approved else ""
                latest_slot_g = next(
                    (
                        c for c in state.get("external_consults", [])
                        if isinstance(c, dict)
                        and _is_external_gate_record(c)
                        and str(c.get("stage") or "").strip() == "PERF_OPT"
                        and (max(1, _safe_nonneg_int(c.get("iteration"), 1) or 1)) == curr_iter
                        and str(c.get("experiment_id") or "").strip() == eid
                        and _record_effective_external_slot(c) == s
                    ),
                    None,
                )
                prev_g = next(
                    (
                        c for c in state.get("external_consults", [])
                        if isinstance(c, dict) and s_cid and c.get("consult_id") == s_cid
                    ),
                    latest_slot_g if (
                        not th
                        and isinstance(latest_slot_g, dict)
                        and _canonical_external_verdict(str(latest_slot_g.get("verdict") or "")) in ("APPROVE", "ARBITRATION_APPROVED")
                        and str(latest_slot_g.get("status") or "").strip().upper() == "COMPLETED"
                        and isinstance(latest_slot_g.get("file_hashes"), dict) and latest_slot_g["file_hashes"]
                    ) else None,
                )
                if not s_hashes and isinstance(prev_g, dict) and isinstance(prev_g.get("file_hashes"), dict):
                    s_hashes = dict(prev_g["file_hashes"])
                    s_cid = str(prev_g.get("consult_id") or s_cid)
                if s_hashes:
                    s_wd = str((prev_g or {}).get("workdir") or BASE_DIR)
                    if not lock_cids:
                        primary_wd = s_wd
                    if s_cid and s_cid not in lock_cids:
                        lock_cids.append(s_cid)
                    slot_locks[str(s)] = {
                        "consult_id": s_cid,
                        "workdir": s_wd,
                        "file_hashes": s_hashes,
                    }
                    union_hashes.update(s_hashes)
            if union_hashes:
                state["perf_locked_hashes"][f"iter{curr_iter}#{eid}"] = {
                    "consult_id": ",".join(lock_cids),
                    "workdir": primary_wd,
                    "file_hashes": union_hashes,
                    "slot_locks": slot_locks,
                    "locked_at": now_ts(),
                }

    if isinstance(state.get("external_expert_running"), dict):
        state["external_expert_running"] = {
            k: v for k, v in state["external_expert_running"].items()
            if isinstance(v, dict) and str(v.get("stage") or "").strip() != curr_stage
        }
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


def conclude_research(
    state: dict[str, Any],
    *,
    approved_by: str = "最高权限用户（你）",
    summary: str = "",
    final_deliverables: Optional[list[str]] = None,
    require_external_expert_approval: bool = True,
    supreme_override_reason: str = "",
) -> dict[str, Any]:
    """
    阶段 7 终审结题闸门（严格落实 xq_result_verifier 前后双闸 + 常驻联网外援专家 Codex 认可）：
    1. 必须处于阶段 7 (VERIFY_CONCLUDE) 且全局未冻结；
    2. 本迭代阶段 7 未闭环 VETO_BLOCKER 必须清零；
    3. 必须同时具备 xq_result_verifier 签发的第一闸（RESULT_VERIFICATION PASS）、第二闸（FINAL_MANUSCRIPT_AUDIT PASS）
       以及外援专家 Codex 在本轮迭代阶段 7 的最新 APPROVE 认可，除非最高权限用户显式填写 supreme_override_reason 特批；
    4. 标记 stage_gate.status='CONCLUDED'、记日志并原子落盘最终检查点。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁结题！")
    if state.get("research_stage") != "VERIFY_CONCLUDE":
        raise RuntimeError(f"STAGE_GATE_BLOCKED: 当前处于 {state.get('research_stage')}，仅允许在阶段 7 (VERIFY_CONCLUDE) 结题！")

    curr_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    if not (supreme_override_reason or "").strip():
        vetoes = get_unresolved_stage_vetoes(state, "VERIFY_CONCLUDE", iteration=curr_iter)
        if vetoes:
            raise RuntimeError(
                f"STAGE5_VETO_UNRESOLVED: 阶段 7 (VERIFY_CONCLUDE) 存在未闭环 VETO_BLOCKER {[a.get('audit_id') for a in vetoes]}，严禁结题！"
            )
        s5_iter_audits = [
            (idx, a)
            for idx, a in enumerate(state.get("audits", []))
            if isinstance(a, dict)
            and _infer_audit_stage(a) == "VERIFY_CONCLUDE"
            and (max(1, _safe_nonneg_int(a.get("iteration"), 1) or 1)) == curr_iter
            and a.get("verdict") == "PASS"
            and _infer_auditor_role_id(a) == "result_verifier"
        ]
        pass_types = {str(a.get("audit_type") or "").strip().upper() for _, a in s5_iter_audits}
        missing_gates = [g for g in ("RESULT_VERIFICATION", "FINAL_MANUSCRIPT_AUDIT") if g not in pass_types]
        if missing_gates:
            raise RuntimeError(
                f"STAGE5_DUAL_GATE_INCOMPLETE: 阶段 7 结题必须同时取得统计与结果验真员 (xq_result_verifier) 的前后双闸 PASS，当前缺少 {missing_gates}！"
            )
        # state["audits"] 按最新在前 (index 0) 存储：终稿二审 FINAL_MANUSCRIPT_AUDIT PASS 必须不早于最新 RESULT_VERIFICATION PASS！
        latest_g1_idx = min(idx for idx, a in s5_iter_audits if str(a.get("audit_type") or "").strip().upper() == "RESULT_VERIFICATION")
        latest_g2_idx = min(idx for idx, a in s5_iter_audits if str(a.get("audit_type") or "").strip().upper() == "FINAL_MANUSCRIPT_AUDIT")
        if latest_g2_idx > latest_g1_idx:
            raise RuntimeError(
                "STAGE5_STALE_MANUSCRIPT_AUDIT: 检测到最新的第一闸 RESULT_VERIFICATION PASS 晚于第二闸 FINAL_MANUSCRIPT_AUDIT PASS，原始验真数据更新后必须重新完成终稿一致性二审方可结题！"
            )
        if require_external_expert_approval:
            ext_gate = get_external_expert_gate_status(state, "VERIFY_CONCLUDE", iteration=curr_iter)
            if not ext_gate["approved"]:
                cid_note = f" · {ext_gate['latest_consult_id']}" if ext_gate["latest_consult_id"] else ""
                slot_note = _format_external_slot_breakdown(ext_gate)
                slot_suffix = f" · {slot_note}" if slot_note else ""
                stale_note = f"（已改动文件: {[f['path'] for f in ext_gate['stale_files']]}）" if ext_gate.get("stale_files") else ""
                arb_note = f"（已触发致命冲突/{EXTERNAL_MAX_REVISE_ROUNDS}轮返修熔断，请调用 resolve_external_arbitration() 裁决！）" if ext_gate.get("arbitration_needed") else ""
                raise RuntimeError(
                    f"STAGE5_EXTERNAL_EXPERT_GATE_BLOCKED[{ext_gate['status']}]: 阶段 7 结题尚未取得外援专家 Codex "
                    f"({state.get('external_expert_model') or 'gpt-6.3-astra'} / {state.get('external_expert_effort') or 'high'}) 3/3 全票有效认可（当前={ext_gate['status']}{cid_note}{slot_suffix}）{stale_note}{arb_note}，未获全票 APPROVE 前严禁结题！"
                )
    else:
        append_log(
            state,
            category="STAGE_GATE",
            severity="BLOCKER",
            actor_label=approved_by,
            target_label="VERIFY_CONCLUDE",
            action="SUPREME_OVERRIDE_CONCLUDE",
            detail=f"最高权限用户特批结题：{supreme_override_reason}",
            verdict="SUPREME_OVERRIDE",
            evidence_refs=["VERIFY_CONCLUDE"],
        )

    state["stage_gate"] = {
        "stage": "VERIFY_CONCLUDE",
        "next_stage": None,
        "status": "CONCLUDED",
        "title": f"阶段 7 (VERIFY_CONCLUDE) 双闸终审通过 · 科研结题（迭代 #{curr_iter}）",
        "summary": summary or "已完成原始数据独立验真（RESULT_VERIFICATION）与终稿一致性复核（FINAL_MANUSCRIPT_AUDIT）双闸 PASS，正式结题。",
        "final_deliverables": list(final_deliverables or []),
        "requested_at": now_ts(),
        "requested_by": approved_by,
    }
    append_log(
        state,
        category="STAGE_GATE",
        severity="MAJOR",
        actor_label=approved_by,
        target_label="VERIFY_CONCLUDE",
        action="RESEARCH_CONCLUDED_DUAL_VERIFIED",
        detail=f"项目经阶段 7 前后双闸 PASS 正式结题：{summary or '双闸零缺陷通过'}。",
        verdict="CONCLUDED",
        evidence_refs=list(final_deliverables or []),
    )
    create_checkpoint(state, label=f"阶段 7 双闸结题（迭代 #{curr_iter}）", trigger="RESEARCH_CONCLUDED")
    save_state(state)
    return state


def rewind_stage(
    state: dict[str, Any],
    target_stage: str,
    *,
    reason: str,
    triggered_by: str = "唯一科研主管 + 最高权限用户",
    killed_idea: Optional[dict[str, Any]] = None,
    rewind_kind: str = "",
    archive_rewound_agents: bool = True,
    unfreeze: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """
    非破坏性「失败斩杀与科学阶段回退」（Idea Kill & Stage Rewind）：
    当阶段 3 预审/阶段 4 代码/阶段 5 提速/阶段 6 实验/阶段 7 验真触发 Kill Criteria 证实 Idea 不可行或效果太差时，
    绝不丢失任何已拉取论文、失败实验证据与审计教训，而是：
    1. 强制尸检闸门：凡从阶段 3/4/5 回退至 IDEA_DESIGN 或 SURVEY（除非显式声明 rewind_kind='SCOPE_RESET'），
       必须提供结构化 killed_idea（含 idea_id、失败指标/Kill 判据、root_cause_analysis、do_not_repeat_lessons），
       永久原子落盘《斩杀尸检报告》（runtime_state/vault/POSTMORTEM_*.json + state['killed_ideas']），杜绝无尸检静默弃坑；
    2. 防死循环熔断预警：若累计连续斩杀/回退达到 >= 2 次，自动拉响 circuit_breaker_alert 建议升级回退至 SURVEY 或人工战略复盘；
    3. 将处于回退目标阶段及之后阶段的专职子会话自动无损封存入沉淀库并返回 cids_to_kill，保护唯一科研主管存活主持转向；
    4. 若回退至 EXP_EXECUTION 之前，将活跃实验标记为 KILLED_BY_REWIND（大屏自动置灰折叠保留探索轨迹，而非抹除）；
    5. 先写 stage_rewinds 再原子落盘检查点 CP-XXX，确保快照与账本 100% 一致！
    """
    ensure_dirs()
    if state.get("global_frozen") and not unfreeze:
        raise RuntimeError(
            f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），请先解冻或显式传入 unfreeze=True 再执行科学阶段回退！"
        )
    curr_stage = state.get("research_stage", "IDLE")
    if curr_stage not in STAGE_INDEX:
        raise ValueError(f"INVALID_CURRENT_STAGE: 当前状态阶段 {curr_stage!r} 非法，拒绝回退！")
    if target_stage not in STAGE_ORDER:
        raise ValueError(f"INVALID_REWIND_TARGET: {target_stage} 必须是 {STAGE_ORDER} 之一")
    curr_idx = STAGE_INDEX[curr_stage]
    target_idx = STAGE_INDEX[target_stage]
    if target_idx >= curr_idx:
        raise RuntimeError(
            f"INVALID_REWIND_DIRECTION: 当前处于 {curr_stage} (idx={curr_idx})，阶段回退目标 {target_stage} (idx={target_idx}) 必须严格早于当前阶段！"
        )
    if not (reason or "").strip():
        raise ValueError("REWIND_REASON_REQUIRED: 阶段回退必须提供明确的实证失败/斩杀原因！")

    inferred_kind = (rewind_kind or "").strip().upper()
    if not inferred_kind:
        if killed_idea or (curr_idx >= STAGE_INDEX["EXP_PLAN"] and target_idx <= STAGE_INDEX["IDEA_DESIGN"]):
            inferred_kind = "IDEA_KILL"
        elif target_stage == "EXP_PLAN":
            inferred_kind = "PLAN_REVISION"
        elif target_stage == "PERF_OPT":
            inferred_kind = "PERF_TUNING"
        elif target_stage == "CODE_IMPL":
            inferred_kind = "CODE_FIX"
        elif target_stage == "EXP_EXECUTION":
            inferred_kind = "VERIFY_SUPPLEMENT"
        else:
            inferred_kind = "SCOPE_RESET"

    # 强制尸检闸门：凡从阶段 3/4/5 跨阶段退回 IDEA_DESIGN / SURVEY（非 SCOPE_RESET），严禁无尸检静默弃坑！
    if curr_idx >= STAGE_INDEX["EXP_PLAN"] and target_idx <= STAGE_INDEX["IDEA_DESIGN"] and inferred_kind != "SCOPE_RESET":
        if not killed_idea or not isinstance(killed_idea, dict):
            raise ValueError(
                f"POSTMORTEM_REQUIRED_FOR_IDEA_REWIND: 从 {curr_stage} 跨阶段回退至 {target_stage} 必须提供完整的 killed_idea《斩杀尸检报告》（或明确声明 rewind_kind='SCOPE_RESET'）！"
            )
        missing_pm_fields = []
        if not str(killed_idea.get("idea_id") or "").strip():
            missing_pm_fields.append("idea_id")
        if not str(killed_idea.get("root_cause_analysis") or "").strip():
            missing_pm_fields.append("root_cause_analysis")
        if not _as_str_list(killed_idea.get("do_not_repeat_lessons")):
            missing_pm_fields.append("do_not_repeat_lessons")
        if not (_as_str_list(killed_idea.get("triggered_kill_criteria")) or str(killed_idea.get("empirical_metrics_summary") or "").strip()):
            missing_pm_fields.append("triggered_kill_criteria/empirical_metrics_summary")
        if missing_pm_fields:
            raise ValueError(
                f"POSTMORTEM_INCOMPLETE: 斩杀尸检缺少必填字段 {missing_pm_fields}，严禁无根因/无避坑清单草率回退！"
            )

    rewind_id = mk_id("REWIND")
    kill_id: Optional[str] = None
    postmortem_file_str = ""

    # 1. 若因实验效果太差斩杀 Idea，生成并永久原子落盘《斩杀尸检报告》
    if killed_idea is not None:
        if not isinstance(killed_idea, dict):
            raise ValueError("POSTMORTEM_INVALID: killed_idea 必须是结构化字典！")
        kill_id = str(killed_idea.get("kill_id") or mk_id("KILL")).strip() or mk_id("KILL")
        if any(isinstance(existing_pm, dict) and str(existing_pm.get("kill_id") or "") == kill_id for existing_pm in state.get("killed_ideas", [])):
            raise ValueError(f"DUPLICATE_KILL_ID: 尸检编号 {kill_id} 已存在，严禁覆盖历史斩杀档案！")
        idea_id = str(killed_idea.get("idea_id") or "IDEA-UNKNOWN")
        codename = str(killed_idea.get("codename") or idea_id)
        pm = {
            "kill_id": kill_id,
            "rewind_id": rewind_id,
            "idea_id": idea_id,
            "codename": codename,
            "killed_from_stage": curr_stage,
            "rewound_to_stage": target_stage,
            "triggered_kill_criteria": _as_str_list(killed_idea.get("triggered_kill_criteria")),
            "empirical_metrics_summary": str(killed_idea.get("empirical_metrics_summary") or reason),
            "root_cause_analysis": str(killed_idea.get("root_cause_analysis") or reason),
            "do_not_repeat_lessons": _as_str_list(killed_idea.get("do_not_repeat_lessons")) or [reason],
            "reusable_assets": _as_str_list(killed_idea.get("reusable_assets")),
            "evidence_refs": _as_str_list(killed_idea.get("evidence_refs")),
            "authorized_by": triggered_by,
            "killed_at": now_ts(),
        }
        safe_pm_name = re.sub(r"[^A-Za-z0-9_-]", "_", f"POSTMORTEM_{idea_id}_{kill_id}")
        pm_file = VAULT_DIR / f"{safe_pm_name}.json"
        pm["vault_file"] = str(pm_file)
        _atomic_write_text(pm_file, json.dumps(pm, ensure_ascii=False, indent=2))
        postmortem_file_str = str(pm_file)
        state.setdefault("killed_ideas", []).insert(0, pm)

    # 2. 若回退至阶段 4 (CODE_IMPL) 之前，将进行中实验标记为 KILLED_BY_REWIND（保留历史供大屏置灰折叠呈现探索脉络）
    if target_idx < STAGE_INDEX["CODE_IMPL"]:
        for exp in state.get("experiments", []):
            if isinstance(exp, dict) and exp.get("status") not in KILLED_EXPERIMENT_STATUSES:
                exp["status"] = "KILLED_BY_REWIND"
                exp["killed_by_rewind_id"] = rewind_id
                exp["kill_id"] = kill_id
                exp["kill_reason"] = reason
                exp["killed_at"] = now_ts()

    # 3. 封存并准备回收所有归属阶段 >= target_idx 的非治理专职子会话（保护科研主管存活！）
    state["external_expert_running"] = {}
    protected_cids = {
        str(state.get("router_conversation_id") or ""),
        str(state.get("active_chief_conversation_id") or ""),
    }
    cids_to_kill: list[str] = []
    archived_ids: list[str] = []
    if archive_rewound_agents:
        kept_agents: list[dict[str, Any]] = []
        for ag in state.get("agents", []):
            if not isinstance(ag, dict):
                continue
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
    _sync_active_chief_pointers(state)

    # 4. 切换回目标阶段并递增科研迭代轮次 + 防死循环熔断检测
    new_iter = (max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)) + 1
    state["research_stage"] = target_stage
    state["research_iteration"] = new_iter
    # 若回退目标仍在 CODE_IMPL/PERF_OPT/EXP_EXECUTION（保留活跃实验组而非斩杀），同步结转其 iteration，避免 split-brain 漏审！
    if target_idx >= STAGE_INDEX["CODE_IMPL"]:
        if not isinstance(state.get("perf_locked_hashes"), dict):
            state["perf_locked_hashes"] = {}
        for exp in state.get("experiments", []):
            if isinstance(exp, dict) and exp.get("status") not in KILLED_EXPERIMENT_STATUSES:
                prev_e_iter = max(1, _safe_nonneg_int(exp.get("iteration"), 1) or 1)
                exp.setdefault("first_iteration", prev_e_iter)
                exp["carried_from_iteration"] = prev_e_iter
                exp["iteration"] = new_iter
                eid = str(exp.get("exp_id") or "").strip()
                # 若回退目标仍停留在 EXP_EXECUTION（未重跑 PERF_OPT），必须一并结转阶段 5 算子指纹锁，严禁回退洗掉防偷改锁！
                if target_stage == "EXP_EXECUTION" and eid:
                    old_lock = state["perf_locked_hashes"].get(f"iter{prev_e_iter}#{eid}")
                    if isinstance(old_lock, dict) and isinstance(old_lock.get("file_hashes"), dict) and old_lock["file_hashes"]:
                        carried_lock = copy.deepcopy(old_lock)
                        carried_lock["carried_from_iteration"] = prev_e_iter
                        state["perf_locked_hashes"][f"iter{new_iter}#{eid}"] = carried_lock
    if unfreeze:
        state["global_frozen"] = False
        state["freeze_reason"] = ""

    total_rewinds_after = len(state.get("stage_rewinds", [])) + 1
    total_kills_after = len(state.get("killed_ideas", []))
    consecutive_warning = (total_kills_after >= 2) or (total_rewinds_after >= 3)

    next_idx = target_idx
    state["stage_gate"] = {
        "stage": target_stage,
        "next_stage": STAGE_ORDER[next_idx] if next_idx < len(STAGE_ORDER) else None,
        "status": "REWIND_PIVOT_ACTIVE",
        "circuit_breaker_alert": consecutive_warning,
        "title": f"已科学回退至阶段 {target_idx} ({target_stage}) · 第 {state['research_iteration']} 轮转向迭代（{rewind_id}）",
        "summary": (
            f"因「{reason}」从 {curr_stage} 回退至 {target_stage}（类型={inferred_kind}）"
            + (f"，已永久归档斩杀尸检 {kill_id}（{killed_idea.get('codename', '')}）" if killed_idea else "")
            + f"；全部 {len(state.get('papers', []))} 篇论文实证与历史审计 100% 保留，现开放本阶段专职角色：{', '.join(STAGE_DEDICATED_ROLES[target_stage])}。"
            + (" ⚠️ 已触发防死循环熔断预警（累计斩杀/回退多次），强烈建议升级至阶段 1 补调研或由用户主导方向级复盘！" if consecutive_warning else "")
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
            f"触发知识保留型科学回退 {curr_stage} → {target_stage}（{inferred_kind}，迭代轮次 #{state['research_iteration']}）：{reason}。"
            f"封存回收后续阶段专职节点 {len(archived_ids)} 位（待 kill {len(cids_to_kill)} 个）；"
            + (f"已沉淀斩杀尸检 {kill_id} -> {postmortem_file_str}。" if kill_id else "无 Idea 斩杀，仅重构当前目标阶段。")
        ),
        verdict="KILLED_REWOUND" if killed_idea else "REWOUND",
        evidence_refs=[x for x in [rewind_id, kill_id or "", postmortem_file_str, *archived_ids] if x],
    )
    if consecutive_warning:
        append_log(
            state,
            category="STAGE_REWIND",
            severity="BLOCKER",
            actor_label="极简守护层（防死循环熔断器）",
            target_label=f"迭代 #{state['research_iteration']} ({target_stage})",
            action="REWIND_CIRCUIT_BREAKER_ALERT",
            detail=f"检测到累计已斩杀 {total_kills_after} 项 Idea / 阶段回退 {total_rewinds_after} 次，触发防死循环熔断预警！请勿在同一死胡同内反复微调，建议由科研主管与最高权限用户战略复盘或回退阶段 1 (SURVEY) 拓宽方向。",
            verdict="CIRCUIT_BREAKER_ALERT",
            evidence_refs=[rewind_id, *(get_active_postmortem_refs(state)[:6])],
        )

    # 先写入 stage_rewinds 再落盘 checkpoint，确保 CP-XXX.json 快照完整包含本次回退记录！
    next_cp_seq = max((_safe_nonneg_int(c.get("seq"), 0) for c in state.get("checkpoints", []) if isinstance(c, dict)), default=0) + 1
    next_cp_id = f"CP-{next_cp_seq:03d}"
    rewind_rec = {
        "rewind_id": rewind_id,
        "rewind_kind": inferred_kind,
        "from_stage": curr_stage,
        "to_stage": target_stage,
        "iteration_after": state["research_iteration"],
        "reason": reason,
        "triggered_by": triggered_by,
        "kill_id": kill_id,
        "consecutive_rewind_warning": consecutive_warning,
        "archived_agent_ids": archived_ids,
        "killed_conversation_ids": sorted(set(cids_to_kill)),
        "checkpoint_id": next_cp_id,
        "timestamp": now_ts(),
    }
    state.setdefault("stage_rewinds", []).insert(0, rewind_rec)

    cp = create_checkpoint(
        state,
        label=f"科学阶段回退 ({rewind_id})：{curr_stage} ↩ {target_stage}" + (f" [斩杀 {killed_idea.get('idea_id', '')}]" if killed_idea else ""),
        trigger="IDEA_KILL_REWIND" if killed_idea else "STAGE_REWIND",
    )
    rewind_rec["checkpoint_id"] = cp["checkpoint_id"]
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
    module_target: str = "",
    experiment_id: str = "",
    model: str = "",
    spawned_by: str = "唯一科研主管",
    context_limit_tokens: Optional[int] = None,
    handoff_id: str = "",
    allow_legacy_update: bool = False,
    allow_frozen: bool = False,
) -> dict[str, Any]:
    with state_file_lock():
        return _upsert_agent_unlocked(
            state,
            agent_id=agent_id,
            role_id=role_id,
            generation=generation,
            conversation_id=conversation_id,
            transcript_uri=transcript_uri,
            live_state=live_state,
            scope_tag=scope_tag,
            module_target=module_target,
            experiment_id=experiment_id,
            model=model,
            spawned_by=spawned_by,
            context_limit_tokens=context_limit_tokens,
            handoff_id=handoff_id,
            allow_legacy_update=allow_legacy_update,
            allow_frozen=allow_frozen,
        )


def _upsert_agent_unlocked(
    state: dict[str, Any],
    *,
    agent_id: str,
    role_id: str,
    generation: int = 1,
    conversation_id: str = "",
    transcript_uri: str = "",
    live_state: str = "running",
    scope_tag: str = "",
    module_target: str = "",
    experiment_id: str = "",
    model: str = "",
    spawned_by: str = "唯一科研主管",
    context_limit_tokens: Optional[int] = None,
    handoff_id: str = "",
    allow_legacy_update: bool = False,
    allow_frozen: bool = False,
) -> dict[str, Any]:
    if role_id not in ROLE_META:
        raise ValueError(f"UNKNOWN_ROLE_ID: 未知角色 {role_id!r}，合法角色为 {sorted(ROLE_META.keys())}")
    clean_agent_id = str(agent_id or "").strip()
    if not clean_agent_id:
        raise ValueError("INVALID_AGENT_ID: agent_id 不能为空或纯空白！")
    agent_id = clean_agent_id
    if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
        raise ValueError(f"INVALID_GENERATION: generation 必须为 >= 1 的整数（当前 {generation!r}）！")
    if context_limit_tokens is not None and (isinstance(context_limit_tokens, bool) or not isinstance(context_limit_tokens, int) or context_limit_tokens <= 0):
        raise ValueError(f"INVALID_CONTEXT_LIMIT_TOKENS: context_limit_tokens 必须大于 0（当前 {context_limit_tokens!r}）！")
    experiment_id = str(experiment_id or "").strip()
    scope_tag = str(scope_tag or "").strip()
    if state.get("global_frozen") and not allow_frozen:
        raise RuntimeError(
            f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），请先调用 resume_ecosystem() 解冻后再创建或激活子会话！"
        )

    stage = state.get("research_stage", "IDLE")
    iter_no = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    meta = ROLE_META[role_id]
    existing = next((a for a in state["agents"] if isinstance(a, dict) and a.get("agent_id") == agent_id), None)
    if str(live_state or "").strip().lower() in ("killed", "archived") and not allow_frozen:
        raise ValueError(
            f"INVALID_LIVE_STATE: upsert_agent 严禁直接将节点 {agent_id} 置为 {live_state!r}（终止请走 emergency_stop()，归档请走 retire_completed_agent() / complete_agent_rotation()）！"
        )
    if existing is not None:
        if existing.get("role_id") != role_id:
            raise ValueError(
                f"AGENT_ROLE_IMMUTABLE: 节点 {agent_id} 已绑定角色 {existing.get('role_id')}，严禁篡改为 {role_id}！"
            )
        if not allow_frozen and (
            existing.get("status") in ("FROZEN_KILLED", "ARCHIVED")
            or existing.get("live_state") in ("killed", "archived")
        ):
            raise RuntimeError(
                f"AGENT_INACTIVE_OR_KILLED: 节点 {agent_id} 当前状态为 {existing.get('status')}/{existing.get('live_state')}，严禁通过 upsert_agent 复活！"
            )
        old_ex_cid = str(existing.get("conversation_id") or "").strip()
        if old_ex_cid and conversation_id and str(conversation_id).strip() != old_ex_cid:
            raise ValueError(
                f"CONVERSATION_ID_IMMUTABLE_USE_ROTATION: 节点 {agent_id} 已绑定会话 {old_ex_cid}，严禁直接篡改为 {conversation_id}（如需换新会话请经 10 闸交接审核走 complete_agent_rotation()）！"
            )

    # 强制会话身份隔离：严禁子 Agent 复用外层守护壳 router_conversation_id，也严禁两个不同活跃角色共享同一 conversation_id 假装独立双审！
    clean_cid = str(conversation_id or "").strip()
    if clean_cid:
        router_cid = str(state.get("router_conversation_id") or "").strip()
        if router_cid and clean_cid == router_cid:
            raise ValueError(
                f"ROUTER_CONVERSATION_ISOLATION_VIOLATION: 子 Agent {agent_id} ({role_id}) 严禁复用外层极简守护壳会话 ID ({router_cid})，必须通过 invoke_subagent 创建独立后台会话！"
            )
        dup_holder = next(
            (
                a for a in state.get("agents", [])
                if isinstance(a, dict)
                and a.get("agent_id") != agent_id
                and str(a.get("conversation_id") or "").strip() == clean_cid
                and a.get("status") not in ("ARCHIVED", "FROZEN_KILLED")
                and a.get("live_state") not in ("killed", "archived")
            ),
            None,
        )
        if dup_holder is not None:
            raise ValueError(
                f"DUPLICATE_CONVERSATION_ID_VIOLATION: 会话 ID {clean_cid} 已被活跃节点 {dup_holder['agent_id']} ({dup_holder['role_id']}) 占用，严禁两个角色复用同一真实子会话伪装独立审稿！"
            )
        arch_holder = next(
            (a for a in state.get("archived_agents", []) if isinstance(a, dict) and str(a.get("conversation_id") or "").strip() == clean_cid),
            None,
        )
        if arch_holder is not None:
            raise ValueError(
                f"RETIRED_CONVERSATION_ID_REUSE_VIOLATION: 会话 ID {clean_cid} 属于已退役归档节点 {arch_holder['agent_id']}，严禁复用已退役旧会话！"
            )

    # 严格单例锁（唯一独立科研主管绝不允许并存两个活跃实例，必须经 complete_agent_rotation 换代！）
    if existing is None and role_id in SINGLETON_ROLES:
        other_active = [
            a for a in state.get("agents", [])
            if isinstance(a, dict)
            and a.get("role_id") == role_id
            and a.get("status") not in ("ARCHIVED", "FROZEN_KILLED")
            and a.get("live_state") != "killed"
        ]
        if other_active:
            raise RuntimeError(
                f"SINGLETON_ROLE_VIOLATION: 角色 {role_id} ({meta['role_name']}) 全局唯一，已存在活跃实例 {[a['agent_id'] for a in other_active]}；换代必须走 complete_agent_rotation()！"
            )

    # 严格七阶段专职角色隔离闸门：每个阶段只能创建并启用归属本阶段的专属角色 + 跨阶段治理角色！
    allowed = STAGE_ALLOWED_ROLES.get(stage, GOVERNANCE_ROLES)
    if role_id not in allowed and not (existing is not None and allow_legacy_update):
        owner = ROLE_OWNER_STAGE.get(role_id, "UNKNOWN")
        if stage in PRE_EXECUTION_STAGES and role_id in EXECUTION_ONLY_ROLES:
            raise RuntimeError(
                f"STAGE_GATE_BLOCKED: 当前处于阶段 {stage}，未获最高权限用户批准进入阶段 {owner} 前严禁创建 {role_id} ({meta['role_name']})！"
            )
        raise RuntimeError(
            f"STAGE_ROLE_ISOLATION_VIOLATION: 当前处于阶段 {stage}，角色 {role_id} ({meta['role_name']}) 专属于阶段 {owner}，严禁跨阶段混用！当前阶段合法专职角色为：{list(STAGE_DEDICATED_ROLES.get(stage, ()))}"
        )

    if stage in PER_EXPERIMENT_STAGES and role_id in STAGE_DEDICATED_ROLES[stage] and not (experiment_id or (existing and existing.get("experiment_id"))):
        raise ValueError(
            f"STAGE4_EXPERIMENT_ID_REQUIRED: 阶段 {stage} 角色 {role_id} ({meta['role_name']}) 必须绑定具体 experiment_id（1 组里程碑实验配 1 套专属子网）！"
        )

    # 严防绕开【工作交接审核员】直接偷开 Gen-2、重放已消费交接单、或同阶段同岗超 70% 替代节点！
    consumed_direct_ho: Optional[dict[str, Any]] = None
    if existing is None:
        def _ho_matches_target(ho_rec: dict[str, Any]) -> bool:
            ho_exp = str(ho_rec.get("experiment_id") or "")
            ho_scope = str(ho_rec.get("scope_tag") or "")
            ho_mod = _norm_module_target(ho_rec.get("module_target"))
            if ho_mod and ho_mod != _norm_module_target(module_target):
                return False
            if ho_exp or ho_scope:
                return ho_exp == (experiment_id or "") and ho_scope == (scope_tag or "")
            out_id = ho_rec.get("outgoing_agent_id", "")
            out_ref = next(
                (a for a in (*state.get("agents", []), *state.get("archived_agents", [])) if isinstance(a, dict) and a.get("agent_id") == out_id),
                None,
            )
            if out_ref is not None:
                return str(out_ref.get("experiment_id") or "") == (experiment_id or "") and str(out_ref.get("scope_tag") or "") == (scope_tag or "")
            return True

        all_passed_handoffs = {
            h.get("handoff_id"): h
            for h in state.get("handoffs", [])
            if isinstance(h, dict)
            and h.get("role_id") == role_id
            and isinstance(h.get("audit_history"), list)
            and h["audit_history"]
            and isinstance(h["audit_history"][-1], dict)
            and h["audit_history"][-1].get("verdict") == "PASS"
        }
        unconsumed_handoffs = {
            hid: h for hid, h in all_passed_handoffs.items()
            if h.get("status") != "APPROVED_TRANSFERRED"
        }
        if int(generation) >= 2:
            if not handoff_id or handoff_id not in unconsumed_handoffs:
                if handoff_id and handoff_id in all_passed_handoffs:
                    raise PermissionError(
                        f"HANDOFF_ALREADY_CONSUMED: 交接单 {handoff_id} 已被换代消费，严禁重放用于创建新的 {role_id} Gen-{generation}！"
                    )
                raise PermissionError(
                    f"HANDOFF_AUDIT_REQUIRED_FOR_NEXT_GEN: 创建 {role_id} Gen-{generation} 必须先经专职「工作交接审核员」(xq_handoff_auditor) 执行 10 闸 6 红线严审 PASS 并走 complete_agent_rotation()（或传入未消费的 PASS handoff_id），严禁绕开交接审核直接换代！"
                )
            cand_ho = unconsumed_handoffs[handoff_id]
            if not _ho_matches_target(cand_ho):
                raise PermissionError(
                    f"HANDOFF_SCOPE_MISMATCH: 交接单 {handoff_id} 不属于当前实验组/赛道（experiment_id={experiment_id!r}, scope_tag={scope_tag!r}），严禁跨分支偷用交接单！"
                )
            consumed_direct_ho = cand_ho
        else:
            # 1) 封堵伪装 generation=1 替换同阶段同岗满 70% 退役前任的后门；若前任已退役则支持补审 retroactive handoff 解锁（绝不死锁！）
            prior_unreviewed_70 = [
                a for a in state.get("archived_agents", [])
                if isinstance(a, dict)
                and a.get("role_id") == role_id
                and a.get("archived_in_stage") == stage
                and (_safe_nonneg_int(a.get("archived_in_iteration"), -1)) == iter_no
                and (a.get("scope_tag") or "") == (scope_tag or "")
                and (a.get("experiment_id") or "") == (experiment_id or "")
                and _safe_float(a.get("context_pct"), 0.0) >= (_safe_float(a.get("handoff_threshold_pct"), 70.0) or 70.0)
                and (
                    str(a.get("handoff_id") or "") not in all_passed_handoffs
                    or all_passed_handoffs[str(a.get("handoff_id") or "")].get("outgoing_agent_id") != a.get("agent_id")
                )
                and not any(h.get("outgoing_agent_id") == a.get("agent_id") for h in all_passed_handoffs.values())
            ]
            if prior_unreviewed_70:
                if handoff_id and handoff_id in unconsumed_handoffs and _ho_matches_target(unconsumed_handoffs[handoff_id]):
                    consumed_direct_ho = unconsumed_handoffs[handoff_id]
                else:
                    prev_ids = [a.get("agent_id") for a in prior_unreviewed_70]
                    raise PermissionError(
                        f"HANDOFF_AUDIT_REQUIRED_FOR_REPLACEMENT: 当前阶段 {stage}（迭代 #{iter_no}）同岗前任 {prev_ids} 已达 >=70% 红线但未经「工作交接审核员」10 闸 PASS 审核，严禁伪装 Gen-1 直接拉起同岗替代会话！可调用 audit_runtime_handoff() 对已退役前任补审 10 闸 PASS 后携 handoff_id 接棒（任意非单例角色并行拆分新子任务时，显式传不同 scope_tag 即可自由多开）。"
                    )
            # 2) 同模块/同职责（module_target 或非空 scope_tag）血脉硬锁（即使前任 <70%，返修接棒也必须经 10 闸 PASS 交接单并升级代际！）
            clean_mod = _norm_module_target(module_target)
            consumed_handoffs = {
                hid: h for hid, h in all_passed_handoffs.items()
                if h.get("status") == "APPROVED_TRANSFERRED"
            }
            if consumed_direct_ho is None and clean_mod:
                prior_same_mod = [
                    a for a in state.get("archived_agents", [])
                    if isinstance(a, dict)
                    and a.get("role_id") == role_id
                    and a.get("archived_in_stage") == stage
                    and (_safe_nonneg_int(a.get("archived_in_iteration"), -1)) == iter_no
                    and (a.get("experiment_id") or "") == (experiment_id or "")
                    and _norm_module_target(a.get("module_target")) == clean_mod
                    and not any(h.get("outgoing_agent_id") == a.get("agent_id") for h in consumed_handoffs.values())
                ]
                if prior_same_mod:
                    if handoff_id and handoff_id in unconsumed_handoffs and _ho_matches_target(unconsumed_handoffs[handoff_id]):
                        consumed_direct_ho = unconsumed_handoffs[handoff_id]
                    else:
                        prev_ids = [a.get("agent_id") for a in prior_same_mod]
                        raise PermissionError(
                            f"MODULE_HANDOFF_AUDIT_REQUIRED: 模块/轨道 {clean_mod!r} 的前任工位 {prev_ids} 已退场/返修但尚未消费 10 闸 PASS 交接单，"
                            f"严禁跳过 audit_runtime_handoff() → complete_agent_rotation() 直接裸开继任者！"
                        )
            if consumed_direct_ho is None and scope_tag:
                prior_same_scope = [
                    a for a in state.get("archived_agents", [])
                    if isinstance(a, dict)
                    and a.get("role_id") == role_id
                    and a.get("archived_in_stage") == stage
                    and (_safe_nonneg_int(a.get("archived_in_iteration"), -1)) == iter_no
                    and (a.get("experiment_id") or "") == (experiment_id or "")
                    and (a.get("scope_tag") or "") == scope_tag
                    and (
                        _norm_module_target(a.get("module_target")) == clean_mod
                        or not clean_mod
                        or not _norm_module_target(a.get("module_target"))
                    )
                    and not any(h.get("outgoing_agent_id") == a.get("agent_id") for h in consumed_handoffs.values())
                ]
                if prior_same_scope:
                    if handoff_id and handoff_id in unconsumed_handoffs and _ho_matches_target(unconsumed_handoffs[handoff_id]):
                        consumed_direct_ho = unconsumed_handoffs[handoff_id]
                    else:
                        prev_ids = [a.get("agent_id") for a in prior_same_scope]
                        raise PermissionError(
                            f"MODULE_HANDOFF_AUDIT_REQUIRED: 同职责赛道 {scope_tag!r} 的前任工位 {prev_ids} 已退场/返修但尚未消费 10 闸 PASS 交接单，"
                            f"严禁换新 agent_id 跳过 audit_runtime_handoff() → complete_agent_rotation() 直接裸开继任者！"
                        )

            if consumed_direct_ho is None and str(handoff_id or "").strip():
                clean_ho_arg = str(handoff_id or "").strip()
                if clean_ho_arg in unconsumed_handoffs:
                    cand_ho1 = unconsumed_handoffs[clean_ho_arg]
                    if not _ho_matches_target(cand_ho1):
                        raise PermissionError(
                            f"HANDOFF_SCOPE_MISMATCH: 交接单 {clean_ho_arg} 不属于当前实验组/赛道（experiment_id={experiment_id!r}, scope_tag={scope_tag!r}），严禁跨分支偷用交接单！"
                        )
                    consumed_direct_ho = cand_ho1
                elif clean_ho_arg in all_passed_handoffs:
                    raise PermissionError(
                        f"HANDOFF_ALREADY_CONSUMED: 交接单 {clean_ho_arg} 已被换代消费，严禁重放！"
                    )
                else:
                    raise PermissionError(
                        f"HANDOFF_NOT_APPROVED: 交接单 {clean_ho_arg} 不存在、未通过 10 闸 PASS 或角色不匹配（role_id={role_id}），严禁伪造或偷用交接单！"
                    )

        if consumed_direct_ho is not None:
            out_ref_id = str(consumed_direct_ho.get("outgoing_agent_id") or "")
            prev_ag_ref = next(
                (a for a in (*state.get("archived_agents", []), *state.get("agents", [])) if isinstance(a, dict) and a.get("agent_id") == out_ref_id),
                None,
            )
            if prev_ag_ref is not None:
                prev_gen = max(1, _safe_nonneg_int(prev_ag_ref.get("generation"), 1) or 1)
                if int(generation) < prev_gen + 1:
                    raise ValueError(
                        f"GENERATION_MONOTONIC_VIOLATION: 继任者 {agent_id} 接棒前任 {out_ref_id} (Gen-{prev_gen}) "
                        f"必须满足 generation >= {prev_gen + 1}（推荐 {prev_gen + 1}），严禁以 Gen-{generation} 伪装新工位！"
                    )

    eff_cid = clean_cid or (str(existing.get("conversation_id") or "").strip() if existing else "")
    eff_transcript = transcript_uri or (existing.get("transcript_uri", "") if existing else "") or resolve_transcript_path(eff_cid)
    eff_model_hint = model or (existing.get("model", "") if existing else "") or state.get("default_model", "Gemini 4 Neon")
    harvest = harvest_transcript(eff_transcript, context_limit_tokens) if eff_transcript else None
    eff_limit = (
        int(context_limit_tokens)
        if context_limit_tokens is not None
        else (
            max(1, _safe_nonneg_int(harvest.get("context_limit_tokens"), 0) or resolve_context_limit_tokens(eff_model_hint))
            if (harvest and harvest.get("found") and harvest.get("model"))
            else resolve_context_limit_tokens(eff_model_hint)
        )
    )

    def _infer_effort_from_model(m_name: str, fallback_eff: str) -> str:
        low = str(m_name or "").strip().lower()
        if re.search(r"\b(?:xhigh|extra[\s_-]*high)\b", low):
            return "xhigh"
        if re.search(r"\b(?:medium|med)\b", low):
            return "medium"
        if re.search(r"\blow\b", low):
            return "low"
        if re.search(r"\bhigh\b", low):
            return "high"
        if re.search(r"\bmax\b", low):
            return "max"
        return str(fallback_eff or "high")

    if existing:
        if clean_cid:
            existing["conversation_id"] = clean_cid
        if _norm_module_target(module_target):
            existing["module_target"] = _norm_module_target(module_target)
        if eff_transcript:
            existing["transcript_uri"] = eff_transcript
        existing["live_state"] = live_state
        old_m = str(existing.get("model") or "").strip()
        if model:
            existing["model"] = model
            fb_eff = str(existing.get("thinking_effort") or meta["effort"]) if model.strip() == old_m else meta["effort"]
            existing["thinking_effort"] = _infer_effort_from_model(model, fb_eff)
        elif harvest and harvest.get("model"):
            hm = str(harvest["model"]).strip()
            existing["model"] = hm
            fb_eff = str(existing.get("thinking_effort") or meta["effort"]) if hm == old_m else meta["effort"]
            existing["thinking_effort"] = _infer_effort_from_model(hm, fb_eff)
        if context_limit_tokens is not None or _safe_nonneg_int(existing.get("context_limit_tokens"), 0) <= 0:
            existing["context_limit_tokens"] = eff_limit
        if harvest and harvest["found"]:
            existing["context_used_tokens"] = harvest["estimated_tokens"]
            ex_lim = _safe_nonneg_int(existing.get("context_limit_tokens"), eff_limit) or eff_limit
            existing["context_pct"] = round(min(100.0, (harvest["estimated_tokens"] / ex_lim) * 100.0), 1)
            existing["token_source"] = harvest.get("token_source", "exact_api")
            existing["compaction_detected"] = bool(harvest.get("compaction_detected", False))
            existing["tool_calls"] = harvest["tool_calls"]
            existing["transcript_excerpt"] = harvest["excerpt_lines"]
            existing["transcript_bytes"] = harvest["bytes"]
            if existing["context_pct"] >= (_safe_float(existing.get("handoff_threshold_pct"), 70.0) or 70.0) and existing.get("status") == "ACTIVE":
                existing["status"] = "HANDOFF_REQUIRED"
        if existing.get("role_id") == "chief_director":
            _sync_active_chief_pointers(state)
        return existing

    init_pct = harvest["context_pct"] if (harvest and harvest["found"]) else 0.9
    eff_model = model or (harvest.get("model") if (harvest and harvest.get("model")) else "") or state.get("default_model", "Gemini 4 Neon")
    eff_thinking = _infer_effort_from_model(eff_model, meta["effort"])
    ag = {
        "agent_id": agent_id,
        "role_id": role_id,
        "role_name": meta["role_name"],
        "subagent_type": meta["subagent_type"],
        "owner_stage": meta["owner_stage"],
        "generation": generation,
        "scope_tag": scope_tag,
        "module_target": _norm_module_target(module_target),
        "experiment_id": experiment_id,
        "model": eff_model,
        "thinking_effort": eff_thinking,
        "conversation_id": clean_cid,
        "transcript_uri": eff_transcript,
        "transcript_bytes": harvest["bytes"] if harvest else 0,
        "token_source": harvest.get("token_source", "init") if harvest else "init",
        "compaction_detected": bool(harvest.get("compaction_detected", False)) if harvest else False,
        "live_state": live_state,
        "state_detail": "",
        "status": "HANDOFF_REQUIRED" if init_pct >= 70.0 else "ACTIVE",
        "spawned_by": spawned_by,
        "created_at": now_ts(),
        "context_limit_tokens": eff_limit,
        "context_used_tokens": harvest["estimated_tokens"] if (harvest and harvest["found"]) else 1200,
        "context_pct": init_pct,
        "handoff_threshold_pct": 70,
        "tasks": [],
        "io_records": [],
        "tool_calls": harvest["tool_calls"] if harvest else [],
        "transcript_excerpt": harvest["excerpt_lines"] if harvest else [],
        "life_trajectory": [
            {
                "timestamp": now_ts(),
                "phase": "SESSION_SPAWNED",
                "summary": f"真实 Antigravity 会话上线（{meta['subagent_type']} · {meta['stage_label']}）",
                "detail": f"由 {spawned_by} 通过原生 invoke_subagent 启动真实后台会话，conversationId={conversation_id or 'MAIN_SESSION'}。",
                "context_pct": init_pct,
            }
        ],
    }
    state["agents"].append(ag)
    if consumed_direct_ho is not None:
        ag["handoff_id"] = handoff_id
        ag["predecessor_id"] = consumed_direct_ho.get("outgoing_agent_id", "")
        consumed_direct_ho["status"] = "APPROVED_TRANSFERRED"
        consumed_direct_ho["incoming_agent_id"] = ag["agent_id"]
        consumed_direct_ho["incoming_label"] = display_name(ag)
        consumed_direct_ho["completed_at"] = now_ts()
    if role_id == "chief_director":
        state["active_chief_agent_id"] = ag["agent_id"]
        state["active_chief_conversation_id"] = ag.get("conversation_id", "")
        state["chief_generation"] = max(1, _safe_nonneg_int(ag.get("generation"), 1) or 1)
    return ag


def record_dispatch_started(
    state: dict[str, Any],
    *,
    agent_id: str,
    title: str,
    input_from: str,
    input_prompt: str,
    state_detail: str = "后台子会话正在执行中…",
    context_refs: Optional[list[str]] = None,
    is_handoff_draft_task: bool = False,
    require_postmortem_ack: bool = True,
) -> dict[str, Any]:
    """
    派发子会话瞬间立刻在大屏点亮「正在干活 (running)」实况卡片，并硬核强制执行 4 道派活红线：
    1. 全局急停冻结硬拦截（ECOSYSTEM_FROZEN）；
    2. 当前阶段角色专职隔离硬拦截（杜绝残留旧阶段僵尸节点被继续派活）；
    3. 70% 上下文换代硬锁（CONTEXT_70PCT_HARD_LOCK，仅允许 is_handoff_draft_task=True 起草交接包）；
    4. 斩杀尸检防失忆硬校验（当 killed_ideas 非空且派发阶段 2/3 专职节点时，必须注入 POSTMORTEM 避坑引用）。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁向 {agent_id} 派发任务！")
    ag = next((a for a in state["agents"] if isinstance(a, dict) and a.get("agent_id") == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")
    if ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or ag.get("live_state") in ("killed", "archived"):
        raise RuntimeError(
            f"AGENT_INACTIVE_OR_KILLED: 节点 {agent_id} 状态为 {ag.get('status')}/{ag.get('live_state')}，已终止或归档，严禁向死节点派活！"
        )

    curr_stage = state.get("research_stage", "IDLE")
    curr_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    allowed = STAGE_ALLOWED_ROLES.get(curr_stage, GOVERNANCE_ROLES)
    if ag.get("role_id") not in allowed:
        raise RuntimeError(
            f"STAGE_ROLE_ISOLATION_VIOLATION: 节点 {agent_id} ({ag.get('role_id')}) 不属于当前阶段 {curr_stage}，严禁继续派活！请先调用 sanitize_stage_agents() 清理旧阶段残留节点。"
        )

    # 阶段 5 铁律硬锁：未获 xq_result_verifier 第一闸 (RESULT_VERIFICATION PASS 且无更新 VETO) 前，严禁派发 xq_paper_writer 撰写论文结论！
    if curr_stage == "VERIFY_CONCLUDE" and ag.get("role_id") == "paper_writer" and not is_handoff_draft_task:
        has_gate1_pass = any(
            _infer_audit_stage(a) == "VERIFY_CONCLUDE"
            and (max(1, _safe_nonneg_int(a.get("iteration"), 1) or 1)) == curr_iter
            and a.get("verdict") == "PASS"
            and _infer_auditor_role_id(a) == "result_verifier"
            and str(a.get("audit_type") or "").strip().upper() == "RESULT_VERIFICATION"
            for a in state.get("audits", [])
            if isinstance(a, dict)
        )
        gate1_revoked = any(
            str(v.get("audit_type") or "").strip().upper() == "RESULT_VERIFICATION"
            for v in get_unresolved_stage_vetoes(state, "VERIFY_CONCLUDE", iteration=curr_iter)
        )
        if not has_gate1_pass or gate1_revoked:
            raise RuntimeError(
                "STAGE5_VERIFIER_GATE1_REQUIRED: 阶段 7 (VERIFY_CONCLUDE) 尚未取得统计与结果验真员 (xq_result_verifier) 的有效第一闸 RESULT_VERIFICATION PASS（或后续被新 VETO 推翻），严禁提前派发顶会论文编纂员 (xq_paper_writer) 成文！"
            )

    threshold = _safe_float(ag.get("handoff_threshold_pct"), 70.0) or 70.0
    ctx_pct = _safe_float(ag.get("context_pct"), 0.0)
    ag_status = str(ag.get("status") or "ACTIVE")
    if ag_status == "PAUSED_BY_USER" and not is_handoff_draft_task:
        raise RuntimeError(
            f"AGENT_PAUSED_BY_USER: 节点 {display_name(ag)} 当前被最高权限用户挂起 (PAUSED_BY_USER)，未恢复前严禁派发任务！"
        )
    if (ag_status in ("HANDOFF_REQUIRED", "HANDOFF_PREPARING", "HANDOFF_AUDITING", "HANDOFF_REVISION") or ctx_pct >= threshold) and not is_handoff_draft_task:
        if ctx_pct >= threshold and ag_status == "ACTIVE":
            ag["status"] = "HANDOFF_REQUIRED"
        raise RuntimeError(
            f"CONTEXT_70PCT_HARD_LOCK: 节点 {display_name(ag)} 当前处于交接锁定态 ({ag['status']}, ctx={ctx_pct}% / {threshold}%)，严禁继续派发科研业务任务！仅允许传 is_handoff_draft_task=True 令其起草 10 闸交接包。"
        )

    refs_list = _as_str_list(context_refs)
    killed = [x for x in state.get("killed_ideas", []) if isinstance(x, dict)]
    if (
        require_postmortem_ack
        and not is_handoff_draft_task
        and killed
        and curr_stage in ("IDEA_DESIGN", "EXP_PLAN")
        and ag.get("role_id") in STAGE_DEDICATED_ROLES.get(curr_stage, ())
    ):
        latest_pm = killed[0]
        check_blob = f"{input_prompt}\n{' '.join(refs_list)}"
        tokens_to_match = [
            str(latest_pm.get("kill_id") or ""),
            str(latest_pm.get("idea_id") or ""),
            str(latest_pm.get("vault_file") or ""),
            "POSTMORTEM",
        ]
        if not any(tok and tok in check_blob for tok in tokens_to_match):
            raise RuntimeError(
                f"POSTMORTEM_INJECTION_REQUIRED: 存在历史《斩杀尸检报告》({latest_pm.get('kill_id')}: {latest_pm.get('idea_id')})，向阶段 {curr_stage} 专职节点 {agent_id} 派活时必须在 input_prompt 或 context_refs 中显式注入尸检避坑指引（可用 get_active_postmortem_refs(state)）！"
            )

    ag["live_state"] = "running"
    ag["state_detail"] = state_detail
    rec = {
        "io_id": mk_id("IO"),
        "timestamp": now_ts(),
        "stage": curr_stage,
        "title": title,
        "context_pct": ag.get("context_pct", 0.0),
        "conversation_id": ag.get("conversation_id", ""),
        "input": {"from": input_from, "prompt": input_prompt, "context_refs": refs_list},
        "output": {
            "to": input_from,
            "verdict": "IN_PROGRESS",
            "summary": state_detail,
            "deliverable_body": "⏳ 该真实后台子会话正在独立执行中，尚未返回终态交付物；可在主聊天框点击其 conversation:// 链接直看实时轨迹，或发送「查岗」获取此刻正在调用的工具。",
            "artifacts": [],
        },
        "tool_calls_snapshot": (ag.get("tool_calls") if isinstance(ag.get("tool_calls"), list) else [])[:25],
    }
    raw_ios = ag.get("io_records") if isinstance(ag.get("io_records"), list) else []
    ag["io_records"] = [
        r for r in raw_ios
        if isinstance(r, dict) and (r.get("output") if isinstance(r.get("output"), dict) else {}).get("verdict") != "IN_PROGRESS"
    ]
    ag["io_records"].insert(0, rec)
    return rec


def sync_live_states(
    state: dict[str, Any],
    live_list: list[dict[str, Any]],
    *,
    mark_missing_dead: bool = True,
    refresh_transcripts: bool = True,
) -> int:
    """
    将 manage_subagents(list) 返回的实时 state 与 stateDetail 同步到大屏状态：
    1. 活跃节点实时同步 state/stateDetail，并自动刷新 transcript.jsonl 精确 API Token 与工具轨迹（达 70% 自动标 HANDOFF_REQUIRED）；
    2. 对 conversation_id 已不在 live_list 中的失联/跨机遗留节点自动标为 stopped，杜绝永久挂着假绿灯「● 正在干活」。
    """
    by_cid = {
        str(x.get("conversationId") or "").strip(): x
        for x in (live_list if isinstance(live_list, (list, tuple)) else [])
        if isinstance(x, dict) and str(x.get("conversationId") or "").strip()
    }
    updated = 0
    for ag in state.get("agents", []):
        if not isinstance(ag, dict):
            continue
        if ag.get("status") in ("ARCHIVED", "FROZEN_KILLED") or ag.get("live_state") in ("killed", "archived"):
            continue
        cid = str(ag.get("conversation_id") or "").strip()
        if cid and cid in by_cid:
            item = by_cid[cid]
            ag["live_state"] = str(item.get("state") or ag.get("live_state") or "idle")
            if item.get("stateDetail"):
                ag["state_detail"] = str(item["stateDetail"])
            elif ag["live_state"] == "idle" and not ag.get("state_detail"):
                ag["state_detail"] = "已完成当前轮次，待命中"
            if refresh_transcripts:
                tpath = ag.get("transcript_uri") or resolve_transcript_path(cid)
                if tpath:
                    ag["transcript_uri"] = tpath
                    ag_lim = _safe_nonneg_int(ag.get("context_limit_tokens"), 0) or resolve_context_limit_tokens(ag.get("model", ""))
                    hv = harvest_transcript(tpath, ag_lim)
                    if hv["found"]:
                        ag["context_limit_tokens"] = hv.get("context_limit_tokens", ag_lim)
                        ag["context_used_tokens"] = hv["estimated_tokens"]
                        ag["context_pct"] = hv["context_pct"]
                        ag["token_source"] = hv.get("token_source", "exact_api")
                        ag["compaction_detected"] = bool(hv.get("compaction_detected", False))
                        ag["tool_calls"] = hv["tool_calls"]
                        ag["transcript_excerpt"] = hv["excerpt_lines"]
                        ag["transcript_bytes"] = hv["bytes"]
                        if hv["context_pct"] >= (_safe_float(ag.get("handoff_threshold_pct"), 70.0) or 70.0) and ag.get("status") == "ACTIVE":
                            ag["status"] = "HANDOFF_REQUIRED"
                        _maybe_log_compaction_alert(state, ag, hv, tpath)
            updated += 1
        elif cid and mark_missing_dead:
            if ag.get("live_state") not in ("stopped", "killed", "archived"):
                ag["live_state"] = "stopped"
                ag["state_detail"] = "未在当前活跃子会话池中检测到（可能已终止或来自跨机迁移快照）"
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
    ag = next((a for a in state["agents"] if isinstance(a, dict) and a.get("agent_id") == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")
    if ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or ag.get("live_state") in ("killed", "archived"):
        raise RuntimeError(
            f"AGENT_INACTIVE_OR_KILLED: 节点 {agent_id} 状态为 {ag.get('status')}/{ag.get('live_state')}，严禁向已终止或归档节点写回 I/O 复活状态！"
        )
    if transcript_uri:
        ag["transcript_uri"] = transcript_uri
    elif not ag.get("transcript_uri") and ag.get("conversation_id"):
        auto_tp = resolve_transcript_path(ag["conversation_id"])
        if auto_tp:
            ag["transcript_uri"] = auto_tp
    if ag.get("transcript_uri"):
        ag_lim = _safe_nonneg_int(ag.get("context_limit_tokens"), 0) or resolve_context_limit_tokens(ag.get("model", ""))
        hv = harvest_transcript(ag["transcript_uri"], ag_lim)
        if hv["found"]:
            ag["context_limit_tokens"] = hv.get("context_limit_tokens", ag_lim)
            ag["context_used_tokens"] = hv["estimated_tokens"]
            ag["context_pct"] = hv["context_pct"]
            ag["token_source"] = hv.get("token_source", "exact_api")
            ag["compaction_detected"] = bool(hv.get("compaction_detected", False))
            ag["tool_calls"] = hv["tool_calls"]
            ag["transcript_excerpt"] = hv["excerpt_lines"]
            ag["transcript_bytes"] = hv["bytes"]
            if hv["context_pct"] >= (_safe_float(ag.get("handoff_threshold_pct"), 70.0) or 70.0) and ag.get("status") == "ACTIVE":
                ag["status"] = "HANDOFF_REQUIRED"
            _maybe_log_compaction_alert(state, ag, hv, ag["transcript_uri"])
    raw_tools = ag.get("tool_calls") if isinstance(ag.get("tool_calls"), list) else []
    if tool_calls and isinstance(tool_calls, (list, tuple)):
        merged = list(raw_tools) + list(tool_calls)
        ag["tool_calls"] = merged[-25:]
    else:
        ag["tool_calls"] = raw_tools

    raw_ios = ag.get("io_records") if isinstance(ag.get("io_records"), list) else []
    if output_verdict != "IN_PROGRESS":
        ag["live_state"] = "idle"
        ag["state_detail"] = f"已交付：{title[:44]}"
        ag["io_records"] = [
            r for r in raw_ios
            if isinstance(r, dict) and (r.get("output") if isinstance(r.get("output"), dict) else {}).get("verdict") != "IN_PROGRESS"
        ]
    else:
        ag["io_records"] = raw_ios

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
            "context_refs": _as_str_list(context_refs),
        },
        "output": {
            "to": output_to,
            "verdict": output_verdict,
            "summary": output_summary,
            "deliverable_body": output_deliverable,
            "artifacts": _as_str_list(artifacts),
        },
        "tool_calls_snapshot": list(ag["tool_calls"])[-25:],
    }
    ag["io_records"].insert(0, rec)
    if not isinstance(ag.get("life_trajectory"), list):
        ag["life_trajectory"] = []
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
    base = str(ag.get("role_name") or ag.get("role_id") or "未命名")
    extra = f" [{ag['experiment_id']}]" if ag.get("experiment_id") else (f" [{ag['scope_tag']}]" if ag.get("scope_tag") else "")
    return f"{base}{extra} Gen-{ag.get('generation') or 1}"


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
    ag = next((a for a in state["agents"] if isinstance(a, dict) and a.get("agent_id") == agent_id), None)
    if not ag:
        raise ValueError(f"AGENT_NOT_FOUND: {agent_id}")
    if ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or ag.get("live_state") in ("killed", "archived"):
        raise RuntimeError(
            f"AGENT_INACTIVE_OR_KILLED: 节点 {agent_id} 状态为 {ag.get('status')}/{ag.get('live_state')}，严禁向已终止或归档节点写回 I/O 复活状态！"
        )

    limit = _safe_nonneg_int(ag.get("context_limit_tokens"), 0) or resolve_context_limit_tokens(ag.get("model", ""))
    ag["context_limit_tokens"] = limit
    # 优先采收真实 transcript.jsonl 精确 API Token，杜绝在 exact_api 基础上叠加字符估算造成双重计数！
    tpath = ag.get("transcript_uri") or resolve_transcript_path(str(ag.get("conversation_id") or ""))
    hv = harvest_transcript(tpath, limit) if tpath else None
    if hv and hv["found"] and hv.get("token_source") == "exact_api":
        ag["transcript_uri"] = tpath
        ag["context_used_tokens"] = hv["estimated_tokens"]
        ag["context_pct"] = hv["context_pct"]
        ag["token_source"] = "exact_api"
        ag["compaction_detected"] = bool(hv.get("compaction_detected", False))
        ag["tool_calls"] = hv["tool_calls"]
        _maybe_log_compaction_alert(state, ag, hv, tpath)
    else:
        file_chars = 0
        for fp in extra_file_paths or []:
            p = Path(fp)
            if p.is_file():
                file_chars += min(p.stat().st_size, 120000)

        delta_chars = len(input_text or "") + len(output_text or "") + file_chars
        delta_tokens = int(delta_chars / 2.6) + max(0, int(overhead_tokens))
        ag["context_used_tokens"] = min(limit, _safe_nonneg_int(ag.get("context_used_tokens"), 0) + delta_tokens)
        ag["context_pct"] = round((ag["context_used_tokens"] / limit) * 100.0, 1)
    threshold = _safe_float(ag.get("handoff_threshold_pct"), 70.0) or 70.0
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
    pkg_dict: dict[str, Any],
    auditor_agent_id: str = "",
    expected_blockers: Optional[list[str]] = None,
    review_round: int = 1,
    auto_inject_blockers: bool = True,
) -> dict[str, Any]:
    """
    调用真实 10 闸 6 红线规则引擎 (handoff_auditor.py) 严审任意智能体（含科研主管 Gen-N）的交接包：
    1. 严禁自审 + 强制要求审核员为专职 handoff_auditor（仅当交接审核员自身满 70% 换代时，允许对等新代 handoff_auditor 或 chief_director 代审以破除死锁）；
    2. 真实映射 outgoing.tasks 并自动注入当前未闭环 VETO_BLOCKER 与历史斩杀 kill_id 到 G6 红线校验，杜绝“零任务死代码”或漏交高危项蒙混过关！
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁执行 10 闸交接审计！")
    clean_hid = str(handoff_id or "").strip()
    if not clean_hid:
        raise ValueError("INVALID_HANDOFF_ID: handoff_id 不能为空或纯空白！")
    if isinstance(review_round, bool) or int(review_round or 0) < 1:
        raise ValueError(f"INVALID_REVIEW_ROUND: review_round 必须为 >= 1 的整数（当前 {review_round!r}）！")
    if not isinstance(pkg_dict, dict):
        raise ValueError("INVALID_HANDOFF_PACKAGE: pkg_dict 必须为结构化字典！")
    handoff_id = clean_hid
    existing_ho = next((h for h in state.get("handoffs", []) if isinstance(h, dict) and h.get("handoff_id") == handoff_id), None)
    if existing_ho and existing_ho.get("status") == "APPROVED_TRANSFERRED":
        raise PermissionError(
            f"HANDOFF_ALREADY_CONSUMED: 交接单 {handoff_id} 已完成换代消费，严禁重审覆盖状态后二次重放！"
        )
    if existing_ho and (existing_ho.get("outgoing_agent_id") != outgoing_agent_id):
        raise PermissionError(
            f"HANDOFF_TARGET_MISMATCH: 交接单 {handoff_id} 已绑定待交接对象 {existing_ho.get('outgoing_agent_id')}，严禁改写为 {outgoing_agent_id} 冒名过审！"
        )
    import sys

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from handoff_auditor import audit_handoff_package
    from models import AgentInstance, AgentStatus, AgentTask, HandoffPackage, LifeSummary, LifeTrajectoryEvent

    out_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == outgoing_agent_id), None)
    retroactive_from_vault = False
    if not out_ag:
        # 破除死锁：支持对已退役入沉淀库的前任补审 10 闸交接包，让后续合规接棒永远可解！
        out_ag = next((a for a in state.get("archived_agents", []) if isinstance(a, dict) and a.get("agent_id") == outgoing_agent_id), None)
        retroactive_from_vault = out_ag is not None
    out_cid_s = str(out_ag.get("conversation_id") or "").strip() if out_ag else ""
    if auditor_agent_id:
        aud_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == auditor_agent_id), None)
    elif out_ag:
        # 未显式指定时自动从 handoff_auditor 并行池选最闲、上下文最低的一席（严禁只盯着 1 号席）
        aud_ag = None
        try:
            aud_ag = pick_governance_agent(
                state,
                "handoff_auditor",
                exclude_ids={out_ag["agent_id"]},
                exclude_conversation_ids={out_cid_s} if out_cid_s else None,
            )
        except RuntimeError:
            if out_ag.get("role_id") == "handoff_auditor":
                aud_ag = next(
                    (
                        a for a in state.get("agents", [])
                        if isinstance(a, dict)
                        and a.get("role_id") == "chief_director"
                        and _is_agent_active(a)
                        and a.get("agent_id") != out_ag["agent_id"]
                        and (not out_cid_s or str(a.get("conversation_id") or "").strip() != out_cid_s)
                    ),
                    None,
                )
    else:
        aud_ag = None
    if not out_ag or not aud_ag:
        raise ValueError("OUTGOING_OR_AUDITOR_AGENT_NOT_FOUND")
    if not _is_agent_active(aud_ag):
        raise RuntimeError(f"AGENT_INACTIVE_OR_KILLED: 交接审核员 {aud_ag.get('agent_id')} 已停止/归档，严禁执行 10 闸审核！")
    aud_cid_s = str(aud_ag.get("conversation_id") or "").strip()
    if out_ag["agent_id"] == aud_ag["agent_id"] or (out_cid_s and out_cid_s == aud_cid_s):
        raise ValueError("ZERO_SELF_AUDIT_VIOLATION: 严禁同一会话自审交接文档！")

    # 强制审稿人角色校验（破除 handoff_auditor 自身换代死锁：仅此时允许另一位 handoff_auditor 或 chief_director 代审）
    allowed_auditor_roles = {"handoff_auditor", "chief_director"} if out_ag.get("role_id") == "handoff_auditor" else {"handoff_auditor"}
    if aud_ag.get("role_id") not in allowed_auditor_roles:
        raise PermissionError(
            f"HANDOFF_AUDITOR_ROLE_REQUIRED: 交接审核必须由专职 handoff_auditor 执行（当前传入 {aud_ag.get('role_id')}）！"
        )
    if aud_ag.get("role_id") == "handoff_auditor":
        _record_governance_assignment(state, aud_ag)

    ls_raw = pkg_dict.get("life_summary") if isinstance(pkg_dict.get("life_summary"), dict) else {}
    ls_obj = LifeSummary(
        core_contributions=_as_str_list(ls_raw.get("core_contributions")),
        defects_intercepted=_as_str_list(ls_raw.get("defects_intercepted")),
        mistakes_and_reflections=_as_str_list(ls_raw.get("mistakes_and_reflections")),
        advice_to_successor=_as_str_list(ls_raw.get("advice_to_successor")),
        final_context_pct=_safe_float(ls_raw.get("final_context_pct"), 0.0) or _safe_float(out_ag.get("context_pct"), 70.0) or 70.0,
        total_tasks_handled=_safe_nonneg_int(ls_raw.get("total_tasks_handled"), 0) or len(out_ag.get("io_records") if isinstance(out_ag.get("io_records"), list) else []),
        total_audits_or_vetoes=_safe_nonneg_int(ls_raw.get("total_audits_or_vetoes"), 0),
    )
    traj_raw = pkg_dict.get("life_trajectory_snapshot") or out_ag.get("life_trajectory") or []
    traj_objs = [
        LifeTrajectoryEvent(
            timestamp=str(t.get("timestamp") or now_ts()),
            phase=str(t.get("phase") or "WORK"),
            summary=str(t.get("summary") or ""),
            detail=str(t.get("detail") or ""),
            context_pct=_safe_float(t.get("context_pct"), 0.0),
            related_id=str(t.get("related_id") or ""),
        )
        for t in (traj_raw if isinstance(traj_raw, list) else [])
        if isinstance(t, dict)
    ]
    if isinstance(review_round, bool) or not isinstance(review_round, int) or review_round < 1:
        raise ValueError(f"INVALID_REVIEW_ROUND: review_round 必须为 >= 1 的整数（当前 {review_round!r}）！")
    pkg_obj = HandoffPackage(
        revision=review_round,
        verified_facts=list(pkg_dict.get("verified_facts") or []) if isinstance(pkg_dict.get("verified_facts"), list) else [],
        disputed_or_unverified=list(pkg_dict.get("disputed_or_unverified") or []) if isinstance(pkg_dict.get("disputed_or_unverified"), list) else [],
        open_hypotheses=list(pkg_dict.get("open_hypotheses") or []) if isinstance(pkg_dict.get("open_hypotheses"), list) else [],
        known_pitfalls_and_failures=list(pkg_dict.get("known_pitfalls_and_failures") or []) if isinstance(pkg_dict.get("known_pitfalls_and_failures"), list) else [],
        exact_resume_breakpoint=dict(pkg_dict.get("exact_resume_breakpoint")) if isinstance(pkg_dict.get("exact_resume_breakpoint"), dict) else {},
        redline_checklist=list(pkg_dict.get("redline_checklist") or []) if isinstance(pkg_dict.get("redline_checklist"), list) else [],
        inter_agent_commitments=list(pkg_dict.get("inter_agent_commitments") or []) if isinstance(pkg_dict.get("inter_agent_commitments"), list) else [],
        unresolved_blockers=_as_str_list(pkg_dict.get("unresolved_blockers")),
        life_trajectory_snapshot=traj_objs,
        life_summary=ls_obj,
    )
    task_objs = [
        AgentTask(
            task_id=str(t.get("task_id") or mk_id("TASK")),
            title=str(t.get("title") or ""),
            description=str(t.get("description") or ""),
            assigned_by=str(t.get("assigned_by") or "唯一科研主管"),
            assigned_to=out_ag["agent_id"],
            status=str(t.get("status") or "IN_PROGRESS"),
        )
        for t in (out_ag.get("tasks") or [])
        if isinstance(t, dict)
    ]
    out_model = AgentInstance(
        agent_id=out_ag["agent_id"],
        role_id=out_ag["role_id"],
        role_name=out_ag["role_name"],
        generation=max(1, _safe_nonneg_int(out_ag.get("generation"), 1) or 1),
        status=AgentStatus.HANDOFF_AUDITING,
        context_used_tokens=_safe_nonneg_int(out_ag.get("context_used_tokens"), 0),
        model=out_ag.get("model", "Gemini 4 Neon"),
        thinking_effort=out_ag.get("thinking_effort", "high"),
        tasks=task_objs,
    )
    aud_model = AgentInstance(
        agent_id=aud_ag["agent_id"],
        role_id=aud_ag["role_id"],
        role_name=aud_ag["role_name"],
        generation=max(1, _safe_nonneg_int(aud_ag.get("generation"), 1) or 1),
        status=AgentStatus.ACTIVE,
        context_used_tokens=_safe_nonneg_int(aud_ag.get("context_used_tokens"), 0),
        model=aud_ag.get("model", "Gemini 4 Neon"),
        thinking_effort="high",
    )

    eff_blockers = _as_str_list(expected_blockers)
    if auto_inject_blockers:
        curr_stage = state.get("research_stage", "IDLE")
        for v in get_unresolved_stage_vetoes(state, curr_stage):
            aid = str(v.get("audit_id") or "").strip()
            if aid and aid not in eff_blockers:
                eff_blockers.append(aid)
        if out_ag.get("role_id") == "chief_director" or curr_stage in ("IDEA_DESIGN", "EXP_PLAN", "CODE_IMPL", "PERF_OPT", "EXP_EXECUTION", "VERIFY_CONCLUDE"):
            for pm in state.get("killed_ideas", []):
                if not isinstance(pm, dict):
                    continue
                kid = str(pm.get("kill_id") or "").strip()
                if kid and kid not in eff_blockers:
                    eff_blockers.append(kid)

    res = audit_handoff_package(
        pkg_obj,
        outgoing=out_model,
        auditor=aud_model,
        expected_unresolved_blockers=eff_blockers,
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

    ho = next((h for h in state["handoffs"] if isinstance(h, dict) and h.get("handoff_id") == handoff_id), None)
    if not ho:
        ho = {
            "handoff_id": handoff_id,
            "role_id": out_ag["role_id"],
            "experiment_id": str(out_ag.get("experiment_id") or ""),
            "scope_tag": str(out_ag.get("scope_tag") or ""),
            "module_target": _norm_module_target(out_ag.get("module_target")),
            "outgoing_agent_id": out_ag["agent_id"],
            "outgoing_label": display_name(out_ag),
            "incoming_label": incoming_label,
            "auditor_agent_id": aud_ag["agent_id"],
            "auditor_label": display_name(aud_ag),
            "trigger_context_pct": out_ag.get("context_pct", 70.0),
            "retroactive_from_vault": retroactive_from_vault,
            "status": "AUDITING",
            "revisions": [],
            "audit_history": [],
            "created_at": now_ts(),
        }
        state["handoffs"].insert(0, ho)
    ho["revisions"].append({**pkg_dict, "revision": int(review_round)})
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
    archivist_agent_id: str = "",
) -> str:
    """
    原子完成同型代际换代（特别支持「科研主管 Gen-N → Gen-(N+1)」无感换代且绝不误杀在岗同级下属！）：
    1. 校验全局未冻结、交接单归属本 outgoing_agent_id & role_id、最新一轮 10 闸严审为 PASS、且严禁重放已消费的 APPROVED_TRANSFERRED 交接单；
    2. 校验真实非空 life_summary（支持可选 archivist_agent_id 核验署名），将旧代永久原子封存入 runtime_state/vault/ 与 state["archived_agents"]；
    3. 激活新代 Gen-(N+1) 接管路由（若是主管，更新 active_chief_* 且保持全部同级科研下属 100% 存活）；
    4. 全程受跨进程文件锁 `state.json.lock` 保护，原子落盘 state.json 并返回需由外层守护层 manage_subagents(kill) 回收的旧代 conversation_id。
    """
    with state_file_lock():
        return _complete_agent_rotation_unlocked(
            state,
            handoff_id=handoff_id,
            outgoing_agent_id=outgoing_agent_id,
            incoming_agent_id=incoming_agent_id,
            incoming_conversation_id=incoming_conversation_id,
            life_summary=life_summary,
            archivist_agent_id=archivist_agent_id,
        )


def _complete_agent_rotation_unlocked(
    state: dict[str, Any],
    *,
    handoff_id: str,
    outgoing_agent_id: str,
    incoming_agent_id: str,
    incoming_conversation_id: str,
    life_summary: dict[str, Any],
    archivist_agent_id: str = "",
) -> str:
    ensure_dirs()
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁执行换代！")
    ho = next((h for h in state["handoffs"] if isinstance(h, dict) and h.get("handoff_id") == handoff_id), None)
    if (
        not ho
        or not isinstance(ho.get("audit_history"), list)
        or not ho["audit_history"]
        or not isinstance(ho["audit_history"][-1], dict)
        or ho["audit_history"][-1].get("verdict") != "PASS"
    ):
        raise PermissionError(f"HANDOFF_NOT_APPROVED: 交接单 {handoff_id} 尚未通过工作交接审核员 10 闸 PASS 放行，严禁交接换代！")
    if ho.get("status") == "APPROVED_TRANSFERRED":
        raise PermissionError(f"HANDOFF_ALREADY_CONSUMED: 交接单 {handoff_id} 已完成换代消费，严禁重复重放！")

    out_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == outgoing_agent_id), None)
    if not out_ag:
        raise ValueError(f"OUTGOING_AGENT_NOT_FOUND: {outgoing_agent_id}")
    if out_ag.get("status") in ("FROZEN_KILLED", "ARCHIVED") or out_ag.get("live_state") in ("killed", "archived"):
        raise RuntimeError(f"AGENT_INACTIVE_OR_KILLED: 待换代旧节点 {outgoing_agent_id} 已终止或归档，严禁重复换代！")
    if ho.get("outgoing_agent_id") != outgoing_agent_id or ho.get("role_id") != out_ag.get("role_id"):
        raise PermissionError(
            f"HANDOFF_TARGET_MISMATCH: 交接单 {handoff_id} 归属 {ho.get('outgoing_agent_id')}/{ho.get('role_id')}，与待换代对象 {outgoing_agent_id}/{out_ag.get('role_id')} 不匹配！"
        )
    ho_exp = str(ho.get("experiment_id") or "")
    ho_scope = str(ho.get("scope_tag") or "")
    ho_mod = _norm_module_target(ho.get("module_target"))
    if ho_mod and ho_mod != _norm_module_target(out_ag.get("module_target")):
        raise PermissionError(
            f"HANDOFF_SCOPE_MISMATCH: 交接单 {handoff_id} 模块 {ho_mod!r} 与待换代对象 {out_ag.get('module_target')!r} 不匹配！"
        )
    if (ho_exp or ho_scope) and (ho_exp != str(out_ag.get("experiment_id") or "") or ho_scope != str(out_ag.get("scope_tag") or "")):
        raise PermissionError(
            f"HANDOFF_SCOPE_MISMATCH: 交接单 {handoff_id} 范围 ({ho_exp!r}, {ho_scope!r}) 与待换代对象 ({out_ag.get('experiment_id')!r}, {out_ag.get('scope_tag')!r}) 不匹配！"
        )

    clean_ls = _validate_real_life_summary(life_summary)
    clean_ls["final_context_pct"] = _safe_float(clean_ls.get("final_context_pct"), 0.0) or _safe_float(out_ag.get("context_pct"), 70.0) or 70.0
    clean_ls["total_tasks_handled"] = _safe_nonneg_int(clean_ls.get("total_tasks_handled"), 0) or len(out_ag.get("io_records") if isinstance(out_ag.get("io_records"), list) else [])

    arch_label = "学术档案与沉淀编纂员 + 极简守护层"
    out_cid_arch = str(out_ag.get("conversation_id") or "").strip()
    if archivist_agent_id:
        arch_ag = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == archivist_agent_id), None)
        if not arch_ag or arch_ag.get("role_id") != "archivist_scribe" or not _is_agent_active(arch_ag):
            raise PermissionError(f"ARCHIVIST_SCRIBE_REQUIRED: archivist_agent_id={archivist_agent_id!r} 不是在岗活跃的 xq_archivist_scribe！")
        if arch_ag["agent_id"] == out_ag["agent_id"]:
            raise ValueError("ZERO_SELF_ARCHIVE_VIOLATION: 学术档案与沉淀编纂员换代时严禁自签归档！")
        _record_governance_assignment(state, arch_ag)
        arch_label = display_name(arch_ag)
    else:
        # 池内若有活跃且未满 70% 的沉淀编纂员，自动按负载均衡选席署名并计数（零破坏无编纂员单测场景）
        try:
            auto_arch = pick_governance_agent(
                state,
                "archivist_scribe",
                exclude_ids={out_ag["agent_id"]},
                exclude_conversation_ids={out_cid_arch} if out_cid_arch else None,
            )
            _record_governance_assignment(state, auto_arch)
            arch_label = display_name(auto_arch)
        except RuntimeError:
            pass

    old_cid = str(out_ag.get("conversation_id") or "").strip()
    inc_cid_clean = str(incoming_conversation_id or "").strip()
    if not inc_cid_clean:
        raise ValueError("INVALID_INCOMING_CONVERSATION_ID: 换代接棒必须提供真实非空的新代 conversation_id！")
    router_cid = str(state.get("router_conversation_id") or "").strip()
    clean_inc_id = str(incoming_agent_id or "").strip()
    if not clean_inc_id:
        raise ValueError("INVALID_AGENT_ID: incoming_agent_id 不能为空或纯空白！")
    incoming_agent_id = clean_inc_id
    curr_stage = state.get("research_stage", "IDLE")
    allowed = STAGE_ALLOWED_ROLES.get(curr_stage, GOVERNANCE_ROLES)
    if out_ag["role_id"] not in allowed:
        raise RuntimeError(
            f"STAGE_ROLE_ISOLATION_VIOLATION: 当前处于阶段 {curr_stage}，待换代角色 {out_ag['role_id']} 已不属于本阶段，严禁在旧节点被归档前强行换代（请先推进/回退清理）！"
        )
    if curr_stage in PER_EXPERIMENT_STAGES and out_ag["role_id"] in STAGE_DEDICATED_ROLES[curr_stage] and not str(out_ag.get("experiment_id") or "").strip():
        raise ValueError(
            f"STAGE4_EXPERIMENT_ID_REQUIRED: 阶段 {curr_stage} 角色 {out_ag['role_id']} 缺少 experiment_id，严禁半提交换代！"
        )
    # 原子性预校验（严禁在修改 state 或落盘 vault 后才报错，并彻底堵死复用旧代 conversation_id 或撞车其他活跃节点 ID；允许原地复用 outgoing_agent_id 槽位升级 Gen-(N+1)！）
    if incoming_agent_id != outgoing_agent_id and any(isinstance(a, dict) and a.get("agent_id") == incoming_agent_id for a in state.get("agents", [])):
        raise ValueError(
            f"DUPLICATE_AGENT_ID_VIOLATION: 新代节点 ID {incoming_agent_id} 已被其他活跃节点占用，严禁覆盖现有节点！"
        )
    if inc_cid_clean:
        if old_cid and inc_cid_clean == old_cid:
            raise ValueError(
                f"ROTATION_REUSED_OLD_CONVERSATION_ID: 新代 {incoming_agent_id} 严禁复用旧代即将退役的 conversation_id ({old_cid})，必须通过 invoke_subagent 启动全新独立后台会话！"
            )
        if router_cid and inc_cid_clean == router_cid:
            raise ValueError(
                f"ROUTER_CONVERSATION_ISOLATION_VIOLATION: 新代 {incoming_agent_id} 严禁复用外层守护壳会话 ID ({router_cid})！"
            )
        dup_holder = next(
            (
                a for a in state.get("agents", [])
                if isinstance(a, dict) and str(a.get("conversation_id") or "").strip() == inc_cid_clean
                and a.get("status") not in ("ARCHIVED", "FROZEN_KILLED")
                and a.get("live_state") not in ("killed", "archived")
            ),
            None,
        )
        if dup_holder is not None:
            raise ValueError(
                f"DUPLICATE_CONVERSATION_ID_VIOLATION: 会话 ID {inc_cid_clean} 已被活跃节点 {dup_holder['agent_id']} ({dup_holder['role_id']}) 占用，严禁复用！"
            )
        arch_holder = next(
            (a for a in state.get("archived_agents", []) if isinstance(a, dict) and str(a.get("conversation_id") or "").strip() == inc_cid_clean),
            None,
        )
        if arch_holder is not None:
            raise ValueError(
                f"RETIRED_CONVERSATION_ID_REUSE_VIOLATION: 会话 ID {inc_cid_clean} 属于已退役归档节点 {arch_holder['agent_id']}，严禁换代复用旧会话！"
            )

    out_gen = max(1, _safe_nonneg_int(out_ag.get("generation"), 1) or 1)
    next_gen = out_gen + 1
    iter_no = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)

    # 封存旧代入沉淀库（含 iter 与 handoff_id，彻底杜绝回退后迭代 #2 覆盖迭代 #1 档案！）
    archived = copy.deepcopy(out_ag)
    archived["status"] = "ARCHIVED"
    archived["live_state"] = "archived"
    archived["archived_at"] = now_ts()
    archived["archived_by"] = arch_label
    archived["archived_in_stage"] = state.get("research_stage", "IDLE")
    archived["archived_in_iteration"] = iter_no
    archived["successor_id"] = incoming_agent_id
    archived["handoff_id"] = handoff_id
    archived["life_summary"] = clean_ls
    safe_tag = re.sub(r"[^A-Za-z0-9_-]", "_", f"{out_ag['agent_id']}_iter{iter_no}_gen{out_gen}_{handoff_id}")
    vault_file = VAULT_DIR / f"{safe_tag}.json"
    _atomic_write_text(vault_file, json.dumps(archived, ensure_ascii=False, indent=2))
    archived["vault_file"] = str(vault_file)
    state["archived_agents"].insert(0, archived)

    # 移除旧代、同级激活新代（所有其他同级下属节点原封不动存活！）
    out_ctx_limit = _safe_nonneg_int(out_ag.get("context_limit_tokens"), 0) or resolve_context_limit_tokens(out_ag.get("model", ""))
    state["agents"] = [a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") != outgoing_agent_id]
    inc_ag = upsert_agent(
        state,
        agent_id=incoming_agent_id,
        role_id=out_ag["role_id"],
        generation=next_gen,
        scope_tag=out_ag.get("scope_tag", ""),
        module_target=out_ag.get("module_target", ""),
        experiment_id=out_ag.get("experiment_id", ""),
        conversation_id=inc_cid_clean,
        live_state="idle",
        model=out_ag.get("model", state.get("default_model", "Gemini 4 Neon")),
        context_limit_tokens=out_ctx_limit,
        spawned_by="极简守护层（70% 10闸过审换代）",
        handoff_id=handoff_id,
    )
    if out_ag.get("handoff_threshold_pct") is not None:
        inc_ag["handoff_threshold_pct"] = out_ag["handoff_threshold_pct"]
    inc_ag["predecessor_id"] = outgoing_agent_id
    inc_ag["handoff_id"] = handoff_id
    ho["status"] = "APPROVED_TRANSFERRED"
    ho["incoming_agent_id"] = incoming_agent_id
    ho["incoming_label"] = display_name(inc_ag)
    ho["completed_at"] = now_ts()

    siblings_alive = [display_name(a) for a in state["agents"] if isinstance(a, dict) and a.get("agent_id") != incoming_agent_id]
    append_log(
        state,
        category="ARCHIVE",
        severity="MAJOR",
        actor_label=arch_label,
        target_label=f"{display_name(out_ag)} → {display_name(inc_ag)}",
        action="ROTATION_TRANSFERRED_AND_ARCHIVED",
        actor_context_pct=out_ag.get("context_pct", 70.0),
        detail=(
            f"交接单 {handoff_id} 经 10 闸严审放行，{display_name(out_ag)} 已封存入沉淀库（{vault_file.name}），"
            f"由全新会话 {display_name(inc_ag)} ({inc_cid_clean[:12]}…) 无缝接棒；同级在岗节点存活 {len(siblings_alive)} 位（零误杀）。"
        ),
        verdict="ARCHIVED",
        evidence_refs=[handoff_id, str(vault_file), old_cid, inc_cid_clean],
    )
    save_state(state)
    return old_cid


def build_successor_bootstrap_prompt(
    state: dict[str, Any],
    *,
    handoff_id: str,
    new_task_brief: str,
) -> str:
    """
    强制冷启动交接注包器：自动从 state['handoffs'] 与沉淀库提取前任血脉交接包，拼装到继任者首条 Prompt 头部：
    1. 前任 10 闸 PASS 交接单精确文件路径、评分、断点与已知坑/禁止项；
    2. 前任交付/审计文件的精确字节数与 SHA-256[:12] 指纹；
    3. 前任在沉淀库（vault）中的真实 mistakes_and_reflections 与 advice_to_successor。
    """
    clean_hid = str(handoff_id or "").strip()
    if not clean_hid:
        raise ValueError("INVALID_HANDOFF_ID: handoff_id 不能为空！")
    ho = next((h for h in state.get("handoffs", []) if isinstance(h, dict) and h.get("handoff_id") == clean_hid), None)
    if not ho:
        raise ValueError(f"HANDOFF_NOT_FOUND: 未在 state['handoffs'] 找到交接单 {clean_hid}！")
    aud_hist = ho.get("audit_history") if isinstance(ho.get("audit_history"), list) else []
    last_aud = aud_hist[-1] if (aud_hist and isinstance(aud_hist[-1], dict)) else None
    if not last_aud or last_aud.get("verdict") != "PASS":
        raise PermissionError(f"HANDOFF_NOT_APPROVED: 交接单 {clean_hid} 最新裁定不是 PASS，严禁用于继任冷启动注包！")

    out_id = str(ho.get("outgoing_agent_id") or "")
    out_arch = next((a for a in state.get("archived_agents", []) if isinstance(a, dict) and a.get("agent_id") == out_id), None)
    out_live = next((a for a in state.get("agents", []) if isinstance(a, dict) and a.get("agent_id") == out_id), None)
    out_rec = out_arch or out_live or {}

    vault_data: dict[str, Any] = {}
    vf_str = str(out_rec.get("vault_file") or "").strip()
    if vf_str:
        vp = Path(vf_str)
        if not vp.is_absolute():
            vp = (VAULT_DIR / vp.name) if not (BASE_DIR / vp).is_file() else (BASE_DIR / vp)
        if vp.is_file():
            try:
                loaded_v = json.loads(vp.read_text(encoding="utf-8"))
                if isinstance(loaded_v, dict):
                    vault_data = loaded_v
            except (OSError, json.JSONDecodeError):
                pass

    revs = ho.get("revisions") if isinstance(ho.get("revisions"), list) else []
    pkg = revs[-1] if (revs and isinstance(revs[-1], dict)) else {}

    ho_paths: list[Path] = []
    for raw_p in (ho.get("package_path"), ho.get("handoff_file")):
        rp = str(raw_p or "").strip()
        if rp:
            ho_paths.append(Path(rp) if Path(rp).is_absolute() else (BASE_DIR / rp))
    safe_hid = re.sub(r"[^A-Za-z0-9_-]", "_", clean_hid)
    ho_paths.append(RUNTIME_DIR / "handoffs" / f"{clean_hid}.json")
    if safe_hid != clean_hid:
        ho_paths.append(RUNTIME_DIR / "handoffs" / f"{safe_hid}.json")
    found_ho_file = next((p for p in ho_paths if p.is_file()), None)
    if found_ho_file is not None:
        ho_sz, ho_sha12 = _sha256_file_prefix(found_ho_file)
        ho_file_line = f"`{found_ho_file}` ({ho_sz} B, sha256=`{ho_sha12}`)"
    else:
        ho_file_line = f"state['handoffs'] 内记录 `{clean_hid}`（磁盘 JSON 尚未单独落盘）"

    cand_files: list[str] = []
    for source_rec in (vault_data, out_rec):
        for io_r in (source_rec.get("io_records") if isinstance(source_rec.get("io_records"), list) else []):
            if isinstance(io_r, dict) and isinstance(io_r.get("output"), dict):
                cand_files.extend(_as_str_list(io_r["output"].get("artifacts")))
    cand_files.extend(_as_str_list(ho.get("artifact_files")))
    cand_files.extend(_as_str_list(ho.get("deliverable_files")))
    cand_files.extend(_as_str_list(pkg.get("artifact_files")))
    seen_fp: set[str] = set()
    fp_lines: list[str] = []
    for raw_f in cand_files:
        rf = str(raw_f or "").strip()
        if not rf or rf.startswith(("http://", "https://", "conversation://")):
            continue
        p = Path(rf)
        p = (BASE_DIR / p).resolve() if not p.is_absolute() else p.resolve()
        key = str(p)
        if key in seen_fp:
            continue
        seen_fp.add(key)
        if p.is_file():
            f_sz, f_sha12 = _sha256_file_prefix(p)
            fp_lines.append(f"  - `{rf}`: {f_sz} B, sha256=`{f_sha12}`")
        else:
            fp_lines.append(f"  - `{rf}`: (磁盘未找到)")

    ls = (
        vault_data.get("life_summary")
        if isinstance(vault_data.get("life_summary"), dict)
        else (
            out_rec.get("life_summary")
            if isinstance(out_rec.get("life_summary"), dict)
            else (pkg.get("life_summary") if isinstance(pkg.get("life_summary"), dict) else {})
        )
    )
    reflections = _as_str_list(ls.get("mistakes_and_reflections"))
    advices = _as_str_list(ls.get("advice_to_successor"))
    bp = pkg.get("exact_resume_breakpoint") if isinstance(pkg.get("exact_resume_breakpoint"), dict) else {}
    pitfalls = pkg.get("known_pitfalls_and_failures") if isinstance(pkg.get("known_pitfalls_and_failures"), list) else []
    raw_unresolved = pkg.get("unresolved_blockers") if pkg.get("unresolved_blockers") else ho.get("unresolved_blockers")
    unresolved: list[str] = []
    if isinstance(raw_unresolved, list):
        for u_item in raw_unresolved:
            if isinstance(u_item, dict):
                uid = str(u_item.get("id") or "").strip()
                udesc = str(u_item.get("description") or u_item.get("item") or "").strip()
                txt_u = f"{uid}: {udesc}".strip(": ").strip() if (uid or udesc) else json.dumps(u_item, ensure_ascii=False)
                if txt_u:
                    unresolved.append(txt_u)
            elif u_item is not None and str(u_item).strip():
                unresolved.append(str(u_item).strip())
    elif raw_unresolved is not None and str(raw_unresolved).strip():
        unresolved.append(str(raw_unresolved).strip())

    mod_tag = str(ho.get("module_target") or "")
    lines = [
        "【前任血脉交接包 · 强制冷启动注包（开工前必逐条核验，严禁跳过！）】",
        f"- 交接单：`{clean_hid}` · 得分：`{last_aud.get('total_score', 0)}/100 PASS` · 审核员：`{last_aud.get('auditor_label', ho.get('auditor_label', ''))}`",
        f"- 前任工位：`{ho.get('outgoing_label', out_id)}`" + (f" · 模块/轨道：`{mod_tag}`" if mod_tag else ""),
        f"- 交接单文件：{ho_file_line}",
    ]
    if vf_str:
        lines.append(f"- 沉淀库档案：`{vf_str}`")
    if bp:
        lines.append(f"- 冷启动断点：当前态={bp.get('current_state', '')} | 首步动作={bp.get('first_atomic_action', '')} | 阻塞={bp.get('blockers', '')}")
    if unresolved:
        lines.append("- 未闭环阻塞项（unresolved_blockers）：")
        for ub in unresolved[:10]:
            lines.append(f"  - {ub}")
    if fp_lines:
        lines.append("- 前任交付/审计文件指纹：")
        lines.extend(fp_lines[:20])
    if pitfalls:
        lines.append("- 已知坑与禁止项：")
        for pf in pitfalls[:8]:
            if isinstance(pf, dict):
                lines.append(f"  - {pf.get('pitfall', '')}（禁止：{pf.get('prohibition', '')}）")
            elif isinstance(pf, str) and pf.strip():
                lines.append(f"  - {pf.strip()}")
    if reflections:
        lines.append("- 前任踩坑反思（mistakes_and_reflections）：")
        for r in reflections[:8]:
            lines.append(f"  - {r}")
    if advices:
        lines.append("- 给继任者的忠告（advice_to_successor）：")
        for a in advices[:8]:
            lines.append(f"  - {a}")
    lines.append("---")
    lines.append(str(new_task_brief or "").strip())
    return "\n".join(lines)


def get_external_consults(state: dict[str, Any], *, kind: str = "") -> list[dict[str, Any]]:
    """返回已记录的 Codex 外援专家会诊单（可选按 PLAN_REVIEW / CODE_REVIEW / CONFIG_REVIEW / IDEA_DISCUSSION 筛选）。"""
    clean_k = str(kind or "").strip().upper()
    items = [x for x in state.get("external_consults", []) if isinstance(x, dict)]
    if not clean_k:
        return items
    return [x for x in items if str(x.get("kind") or "").upper() == clean_k]


def get_external_expert_pool_status(state: dict[str, Any]) -> list[dict[str, Any]]:
    """返回 3 个并发蓝色常驻联网外援槽位（Codex #1/#2/#3）的统计、运行态、分片范围与最新闸门状态。"""
    consults = [c for c in state.get("external_consults", []) if isinstance(c, dict)]
    running_map = state.get("external_expert_running") if isinstance(state.get("external_expert_running"), dict) else {}
    gate = get_external_expert_gate_status(state, check_disk_hashes=False)
    per_slot = gate.get("per_slot") if isinstance(gate.get("per_slot"), dict) else {}
    out: list[dict[str, Any]] = []
    for slot in range(1, EXTERNAL_EXPERT_POOL_SIZE + 1):
        slot_recs = [c for c in consults if _record_effective_external_slot(c) == slot]
        latest = slot_recs[0] if slot_recs else None
        sg = per_slot.get(str(slot)) if isinstance(per_slot.get(str(slot)), dict) else {}
        run_info = running_map.get(str(slot)) if isinstance(running_map.get(str(slot)), dict) else {}
        out.append({
            "slot": slot,
            "node_id": f"NODE_EXTERNAL_CODEX_{slot}",
            "consult_count": len(slot_recs),
            "running": bool(run_info) or bool(sg.get("running")),
            "running_mode": str(run_info.get("mode") or sg.get("running_mode") or ""),
            "shard_scope": str(sg.get("shard_scope") or run_info.get("shard_scope") or ""),
            "gate_status": str(sg.get("status") or ""),
            "approved": bool(sg.get("approved")),
            "open_blocker_count": _safe_nonneg_int(sg.get("open_blocker_count"), 0),
            "stale_file_count": len(sg.get("stale_files") or []),
            "bound_file_count": _safe_nonneg_int(sg.get("bound_file_count"), 0),
            "review_round": _safe_nonneg_int(sg.get("review_round"), 0),
            "live_log_path": str(sg.get("live_log_path") or (_resolve_live_log_path(latest) if latest else "")),
            "report_md_path": str(sg.get("report_md_path") or (str(latest.get("report_md_path") or "") if latest else "")),
            "latest_consult_id": str(latest.get("consult_id") or "") if latest else "",
            "latest_verdict": str(latest.get("verdict") or "") if latest else "",
            "latest_mode": str(latest.get("mode") or "") if latest else "",
            "latest_kind": str(latest.get("kind") or "") if latest else "",
            "latest_title": str(latest.get("title") or "") if latest else "",
        })
    return out


def _prepare_external_consult_request(
    state: dict[str, Any],
    *,
    kind: str,
    title: str,
    question: str,
    mode: str = "",
    experiment_id: str = "",
    expert_slot: Optional[int] = None,
    shard_scope: str = "",
    requested_by: str = "唯一科研主管",
    workdir: str | Path = "",
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    auto_pack_evidence: bool = True,
    allow_shard_narrowing: bool = False,
    fresh_session: bool = False,
    model: str = "",
    effort: str = "",
    resume_session_id: str = "",
    enable_web_search: bool = True,
    timeout_sec: int = 600,
    codex_bin: str = "",
    runner: Any = None,
    reserved_slots: Optional[set[int]] = None,
) -> dict[str, Any]:
    """在主线程只读校验并装配单槽 Codex 会诊请求（绝不修改 state，供单槽与并发调用共用）。"""
    import sys

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from external_expert import (
        compute_file_hashes,
        diff_file_hashes,
        resolve_consult_mode,
    )

    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁发起外援专家会诊！")
    if not isinstance(enable_web_search, bool):
        raise ValueError(f"INVALID_WEB_SEARCH_FLAG: enable_web_search 必须为布尔值（当前 {enable_web_search!r}）！")
    if isinstance(attached_files, (str, bytes)):
        raise ValueError("INVALID_ATTACHED_FILES: attached_files 必须为路径列表而非裸字符串！")

    eff_mode = resolve_consult_mode(kind, mode)
    curr_stage = str(state.get("research_stage") or "IDLE").strip()
    curr_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    clean_eid = str(experiment_id or "").strip()
    clean_scope = str(shard_scope or "").strip()
    eff_wd = Path(workdir).resolve() if str(workdir or "").strip() else BASE_DIR

    all_files = [str(f).strip() for f in (attached_files or []) if str(f or "").strip()]
    eff_extra = str(extra_context or "").strip()
    review_round = 1
    prev_open_issues: list[dict[str, Any]] = []
    changed_files: list[str] = []
    dropped_files: list[str] = []
    eff_resume = str(resume_session_id or "").strip()

    if expert_slot is not None:
        resolved_slot = _normalize_external_slot(expert_slot)
        assert resolved_slot is not None
    else:
        taken = reserved_slots or set()
        if eff_mode == "GATE_REVIEW":
            avail = [s for s in EXTERNAL_GATE_REQUIRED_SLOTS if s not in taken]
            if avail:
                resolved_slot = avail[0]
            else:
                threads = state.get("external_expert_threads") if isinstance(state.get("external_expert_threads"), dict) else {}
                resolved_slot = 1 + (len(threads) % EXTERNAL_EXPERT_POOL_SIZE)
        else:
            existing_cnt = len(state.get("external_consults") or []) if isinstance(state.get("external_consults"), list) else 0
            cand = 1 + (existing_cnt % EXTERNAL_EXPERT_POOL_SIZE)
            if cand in taken:
                alt = [s for s in range(1, EXTERNAL_EXPERT_POOL_SIZE + 1) if s not in taken]
                cand = alt[0] if alt else cand
            resolved_slot = cand

    target_key = _external_target_key(curr_stage, curr_iter, clean_eid, resolved_slot)

    if eff_mode == "GATE_REVIEW":
        if curr_stage in PER_EXPERIMENT_STAGES:
            iter_exps = [
                e for e in state.get("experiments", [])
                if isinstance(e, dict)
                and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == curr_iter
                and str(e.get("exp_id") or "").strip()
            ]
            if not clean_eid:
                active_exps = [str(e["exp_id"]).strip() for e in iter_exps if e.get("status") not in KILLED_EXPERIMENT_STATUSES]
                if active_exps:
                    raise ValueError(
                        f"EXTERNAL_EXPERIMENT_ID_REQUIRED: 阶段 {curr_stage} 存在活跃实验组 {active_exps}，正式送审必须显式指定 experiment_id（避免误审 STAGE 浪费外援轮次）！"
                    )
            else:
                if iter_exps and not any(str(e.get("exp_id") or "").strip() == clean_eid for e in iter_exps):
                    raise ValueError(f"EXPERIMENT_NOT_REGISTERED: 实验组 {clean_eid} 未在当前阶段 {curr_stage} 迭代 #{curr_iter} 注册！")
                matched_exp = next((e for e in iter_exps if str(e.get("exp_id") or "").strip() == clean_eid), None)
                if matched_exp and matched_exp.get("status") in KILLED_EXPERIMENT_STATUSES:
                    raise RuntimeError(
                        f"EXPERIMENT_ALREADY_KILLED: 实验组 {clean_eid} 状态为 {matched_exp.get('status')}，严禁对已斩杀分支发起正式外援放行审核（自由复盘请传 mode='DISCUSSION'）！"
                    )
        if auto_pack_evidence:
            pack_ctx, auto_files = build_stage_evidence_pack(state, curr_stage, eff_wd, experiment_id=clean_eid)
            if pack_ctx:
                eff_extra = f"{eff_extra}\n\n{pack_ctx}".strip() if eff_extra else pack_ctx
            seen_norm = {
                str((eff_wd / f).resolve() if not Path(f).is_absolute() else Path(f).resolve())
                for f in all_files
            }
            for af in auto_files:
                norm_af = str((eff_wd / af).resolve() if not Path(af).is_absolute() else Path(af).resolve())
                if norm_af not in seen_norm:
                    all_files.append(af)
                    seen_norm.add(norm_af)
        _, prev_thread = _lookup_external_slot_thread(state, curr_stage, curr_iter, clean_eid, resolved_slot)
        if prev_thread and not clean_scope:
            clean_scope = str(prev_thread.get("shard_scope") or "").strip()
        if clean_scope:
            scope_header = f"【本槽位分片审查范围（外援·Codex #{resolved_slot}）】{clean_scope}\n请重点针对本分片范围逐项严审，并在 JSON `blocking_issues` / `summary` 中保持精确文件行号溯源。"
            eff_extra = f"{scope_header}\n\n{eff_extra}".strip() if eff_extra else scope_header

        if prev_thread:
            if not fresh_session and not eff_resume and prev_thread.get("session_id"):
                eff_resume = str(prev_thread["session_id"]).strip()
            review_round = _safe_nonneg_int(prev_thread.get("round"), 0) + 1
            prev_open_issues = [x for x in (prev_thread.get("open_issues") or []) if isinstance(x, dict)]
            curr_hashes = compute_file_hashes(all_files, base_dir=eff_wd)
            raw_changed = diff_file_hashes(prev_thread.get("file_hashes") or {}, curr_hashes)
            if allow_shard_narrowing:
                # 分片互斥收窄模式：未纳入本槽当前 attached_files 的其他模块不误报为 dropped_files（本槽已声明文件仍严格 SHA-256 校验！）
                changed_files = [cf for cf in raw_changed if not cf.endswith(" (REMOVED)")]
                dropped_files = []
                # 精确剥离“已明确归属其他活跃并发槽位且不涉及本槽文件”的跨分片旧 blocker，
                # 防止单槽→3槽拆片后槽#1 误背槽#2/#3 旧缺陷（严禁丢弃未归属任何其他槽位的无主 blocker！）
                def _is_shared_config(p_txt: str) -> bool:
                    return Path(_norm_module_target(p_txt)).name.lower() == "config.py"

                def _add_norm_variants(target_set: set[str], basename_set: set[str], raw_path: str) -> None:
                    nf = _norm_module_target(raw_path)
                    if not nf or _is_shared_config(nf):
                        return
                    target_set.add(nf)
                    basename_set.add(Path(nf).name)
                    try:
                        rp = Path(raw_path)
                        rp = (eff_wd / rp).resolve() if not rp.is_absolute() else rp.resolve()
                        target_set.add(_norm_module_target(str(rp)))
                        try:
                            rel_p = rp.relative_to(eff_wd)
                            target_set.add(_norm_module_target(str(rel_p)))
                        except ValueError:
                            pass
                    except OSError:
                        pass

                def _path_in_set(cand_m: str, path_set: set[str], basename_set: set[str]) -> bool:
                    return (
                        (cand_m in path_set)
                        or any(sf.endswith("/" + cand_m) for sf in path_set)
                        or ("/" not in cand_m and Path(cand_m).name in basename_set)
                    )

                curr_slot_files: set[str] = set()
                curr_slot_basenames: set[str] = set()
                for f in all_files:
                    if str(f or "").strip():
                        _add_norm_variants(curr_slot_files, curr_slot_basenames, str(f))
                other_slot_files: set[str] = set()
                other_slot_basenames: set[str] = set()
                other_slot_issue_ids: set[str] = set()
                other_slot_issue_families: set[str] = set()
                for s_other in EXTERNAL_GATE_REQUIRED_SLOTS:
                    if s_other == resolved_slot:
                        continue
                    _, oth_th = _lookup_external_slot_thread(state, curr_stage, curr_iter, clean_eid, s_other)
                    if not isinstance(oth_th, dict):
                        continue
                    oth_sources = list(oth_th.get("attached_files") or []) + list((oth_th.get("file_hashes") or {}).keys())
                    for f_oth in oth_sources:
                        _add_norm_variants(other_slot_files, other_slot_basenames, str(f_oth or ""))
                    for oiss in (oth_th.get("open_issues") or []):
                        if isinstance(oiss, dict):
                            oid = str(oiss.get("id") or "").strip().upper()
                            if oid:
                                other_slot_issue_ids.add(oid)
                                fam = oid.split("-", 1)[0]
                                if len(fam) >= 2:
                                    other_slot_issue_families.add(fam)

                if (other_slot_files or other_slot_issue_ids or other_slot_issue_families) and prev_open_issues:
                    kept_issues: list[dict[str, Any]] = []
                    for iss in prev_open_issues:
                        if not isinstance(iss, dict):
                            continue
                        iss_id = str(iss.get("id") or "").strip().upper()
                        iss_fam = iss_id.split("-", 1)[0] if iss_id else ""
                        loc_txt = str(iss.get("location") or "").replace("\\", "/")
                        mentioned_py = [
                            _norm_module_target(m)
                            for m in re.findall(r"[A-Za-z0-9_./-]+\.py", loc_txt)
                            if not _is_shared_config(m)
                        ]
                        touches_curr = any(
                            _path_in_set(m, curr_slot_files, curr_slot_basenames)
                            for m in mentioned_py
                        )
                        all_owned_other_files = bool(mentioned_py) and not touches_curr and all(
                            _path_in_set(m, other_slot_files, other_slot_basenames)
                            for m in mentioned_py
                        )
                        owned_by_other_id = bool(iss_id) and (iss_id in other_slot_issue_ids) and not touches_curr
                        owned_by_other_fam = (
                            bool(iss_fam)
                            and len(iss_fam) >= 2
                            and (iss_fam in other_slot_issue_families)
                            and not touches_curr
                        )
                        if all_owned_other_files or owned_by_other_id or owned_by_other_fam:
                            continue
                        kept_issues.append(iss)
                    prev_open_issues = kept_issues
            else:
                changed_files = raw_changed
                dropped_files = [cf for cf in changed_files if cf.endswith(" (REMOVED)")]
            if dropped_files:
                warn_txt = "⚠️ 警告：以下本槽上轮受审文件本轮未被附上（若非被新文件替代，请重点核实是否遗漏）：" + ", ".join(dropped_files)
                eff_extra = f"{eff_extra}\n\n{warn_txt}".strip() if eff_extra else warn_txt

    resolved_model = str(model or state.get("external_expert_model") or "gpt-6.3-astra").strip()
    resolved_effort = str(effort or state.get("external_expert_effort") or "high").strip().lower()
    if resolved_effort not in ("low", "medium", "high", "xhigh", "max", "ultra", "persistent"):
        raise ValueError(f"INVALID_EXTERNAL_EFFORT: 非法思考强度 {resolved_effort!r}！")

    return {
        "kind": kind,
        "mode": eff_mode,
        "stage": curr_stage,
        "iteration": curr_iter,
        "experiment_id": clean_eid,
        "expert_slot": resolved_slot,
        "target_key": target_key,
        "shard_scope": clean_scope,
        "review_round": review_round,
        "prev_open_issues": prev_open_issues,
        "changed_files": changed_files,
        "dropped_files": dropped_files,
        "allow_shard_narrowing": bool(allow_shard_narrowing),
        "title": title,
        "question": question,
        "workdir": eff_wd,
        "attached_files": all_files,
        "extra_context": eff_extra,
        "requested_by": requested_by,
        "model": resolved_model,
        "effort": resolved_effort,
        "resume_session_id": eff_resume,
        "enable_web_search": enable_web_search,
        "timeout_sec": timeout_sec,
        "codex_bin": codex_bin,
        "save_dir": DELIVERABLES_DIR / "external_consults",
        "runner": runner,
    }


def _execute_prepared_external_consult(req: dict[str, Any]) -> dict[str, Any]:
    """在独立线程中执行单次只读 Codex 会诊（零共享 state 读写，并发绝对安全）。"""
    import sys

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    from external_expert import run_codex_consultation

    rec = run_codex_consultation(
        kind=req["kind"],
        mode=req["mode"],
        experiment_id=req["experiment_id"],
        review_round=req["review_round"],
        previous_open_issues=req["prev_open_issues"],
        changed_files=req["changed_files"],
        title=req["title"],
        question=req["question"],
        workdir=req["workdir"],
        attached_files=req["attached_files"],
        extra_context=req["extra_context"],
        requested_by=req["requested_by"],
        model=req["model"],
        effort=req["effort"],
        resume_session_id=req["resume_session_id"],
        enable_web_search=req["enable_web_search"],
        timeout_sec=req["timeout_sec"],
        codex_bin=req["codex_bin"],
        save_dir=req["save_dir"],
        runner=req["runner"],
    )
    rec["stage"] = req["stage"]
    rec["iteration"] = req["iteration"]
    rec["target_key"] = req["target_key"]
    rec["expert_slot"] = req["expert_slot"]
    rec["shard_scope"] = req["shard_scope"]
    rec["lifecycle_exempt"] = EXTERNAL_EXPERT_LIFECYCLE_EXEMPT
    rec["dropped_files"] = list(req["dropped_files"])
    rec["allow_shard_narrowing"] = bool(req.get("allow_shard_narrowing", False))
    rec["live_log_path"] = _resolve_live_log_path(rec)
    rec["_prev_open_issues"] = [dict(x) for x in req["prev_open_issues"] if isinstance(x, dict)]
    return rec


def record_external_consult_result(
    state: dict[str, Any],
    rec: dict[str, Any],
    *,
    persist: bool = True,
    log_action: bool = True,
    run_token: str = "",
) -> dict[str, Any]:
    """
    原子将单条外援会诊结果合并写入 state['external_consults'] 与对应分槽线程 state['external_expert_threads'][slot_key]：
    - 绝不覆盖其他槽位线程与记录；
    - 并发调用 `consult_external_expert(..., record_to_state=False)` 后统一在主线程串行调用本函数即可 100% 杜绝竞态丢失。
    """
    if not isinstance(rec, dict):
        raise ValueError("INVALID_EXTERNAL_RESULT: rec 必须为字典！")
    _normalize_state_containers(state)

    eff_mode = str(rec.get("mode") or "GATE_REVIEW").strip().upper()
    curr_stage = str(rec.get("stage") or state.get("research_stage") or "IDLE").strip()
    curr_iter = max(1, _safe_nonneg_int(rec.get("iteration"), state.get("research_iteration", 1)) or 1)
    clean_eid = str(rec.get("experiment_id") or "").strip()
    raw_slot = rec.get("expert_slot")
    resolved_slot = 1 if raw_slot is None else _normalize_external_slot(raw_slot)
    if resolved_slot is None:
        raise ValueError(f"INVALID_EXTERNAL_SLOT: expert_slot 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE}（当前 {raw_slot!r}）！")
    clean_scope = str(rec.get("shard_scope") or "").strip()
    dropped_files = [str(x) for x in (rec.get("dropped_files") or []) if str(x or "").strip()]
    prev_open_issues_arg = rec.pop("_prev_open_issues", None)

    target_key = _external_target_key(curr_stage, curr_iter, clean_eid, resolved_slot)
    rec["stage"] = curr_stage
    rec["iteration"] = curr_iter
    rec["experiment_id"] = clean_eid
    rec["expert_slot"] = resolved_slot
    rec["target_key"] = target_key
    rec["shard_scope"] = clean_scope
    rec["lifecycle_exempt"] = EXTERNAL_EXPERT_LIFECYCLE_EXEMPT
    rec["dropped_files"] = dropped_files
    rec["live_log_path"] = _resolve_live_log_path(rec)

    _, prev_t = _lookup_external_slot_thread(state, curr_stage, curr_iter, clean_eid, resolved_slot)
    prev_open_issues = (
        [x for x in prev_open_issues_arg if isinstance(x, dict)]
        if isinstance(prev_open_issues_arg, list)
        else [x for x in (prev_t.get("open_issues") or []) if isinstance(x, dict)]
    )

    # 先清理该槽位 RUNNING 态标记再计算最新闸门状态（避免把自己判成仍在 RUNNING）
    clear_external_expert_slot_running(state, expert_slot=resolved_slot, run_token=run_token, persist=False)

    rec_round_pre = max(1, _safe_nonneg_int(rec.get("review_round"), 1) or 1)
    prev_round_pre = max(0, _safe_nonneg_int(prev_t.get("round"), 0))
    is_stale_ooo = (
        eff_mode == "GATE_REVIEW"
        and rec.get("status") == "COMPLETED"
        and prev_round_pre > 0
        and rec_round_pre < prev_round_pre
    )
    if is_stale_ooo:
        rec["out_of_order_stale"] = True
        insert_pos = len(state["external_consults"])
        for idx, existing_c in enumerate(state["external_consults"]):
            if (
                isinstance(existing_c, dict)
                and str(existing_c.get("target_key") or "") == target_key
                and _safe_nonneg_int(existing_c.get("review_round"), 0) >= prev_round_pre
            ):
                insert_pos = idx + 1
                break
        state["external_consults"].insert(insert_pos, rec)
    else:
        state["external_consults"].insert(0, rec)

    if eff_mode == "GATE_REVIEW":
        if rec.get("status") != "COMPLETED":
            # 工具超时/失败绝不能抹除上一轮未闭环 open_issues / file_hashes，也不虚增有效审稿轮次
            state["external_expert_threads"][target_key] = {
                "session_id": rec.get("session_id") or prev_t.get("session_id", ""),
                "expert_slot": resolved_slot,
                "shard_scope": clean_scope or str(prev_t.get("shard_scope") or ""),
                "round": max(0, _safe_nonneg_int(prev_t.get("round"), 0)),
                "open_issues": list(prev_t.get("open_issues") or []),
                "file_hashes": dict(prev_t.get("file_hashes") or {}),
                "last_verdict": rec["verdict"],
                "last_consult_id": rec["consult_id"],
                "updated_at": now_ts(),
            }
        else:
            open_issues = [
                b for b in (rec.get("blocking_issues") or [])
                if isinstance(b, dict) and str(b.get("status") or "OPEN").upper() != "FIXED"
            ]
            # 若 R2 issue_resolutions 标记某旧项 STILL_OPEN 而未重复写入 blocking_issues，强制延续追踪！
            seen_bids = {str(b.get("id") or "").strip() for b in open_issues if str(b.get("id") or "").strip()}
            still_open_ids = {
                str(r.get("id") or "").strip()
                for r in (rec.get("issue_resolutions") or [])
                if isinstance(r, dict) and str(r.get("status") or "").upper() != "FIXED"
            }
            for old_bi in prev_open_issues:
                oid = str(old_bi.get("id") or "").strip()
                if oid and oid in still_open_ids and oid not in seen_bids:
                    carried = dict(old_bi)
                    carried["status"] = "STILL_OPEN"
                    open_issues.append(carried)
                    seen_bids.add(oid)
            # 若该槽线程已有更高有效轮次，拒绝乱序滞后完成的旧轮次覆盖新轮次线程状态
            if not is_stale_ooo:
                state["external_expert_threads"][target_key] = {
                    "session_id": rec.get("session_id") or prev_t.get("session_id", ""),
                    "expert_slot": resolved_slot,
                    "shard_scope": clean_scope or str(prev_t.get("shard_scope") or ""),
                    "round": rec_round_pre,
                    "open_issues": [] if rec.get("approved") else open_issues,
                    "file_hashes": dict(rec.get("file_hashes") or {}),
                    "last_verdict": rec["verdict"],
                    "last_consult_id": rec["consult_id"],
                    "updated_at": now_ts(),
                }
        slot_after = _evaluate_single_external_slot(
            state, curr_stage, curr_iter, clean_eid, resolved_slot, check_disk_hashes=False
        )
        gate_after = get_external_expert_gate_status(
            state, curr_stage, iteration=curr_iter, experiment_id=clean_eid, check_disk_hashes=False
        )
        ps = gate_after.get("per_slot_status") or {}
        vote_tag = f"全票进度 {ps.get('approved_count', 0)}/{ps.get('required_count', len(EXTERNAL_GATE_REQUIRED_SLOTS))}"
        rec["arbitration_needed"] = slot_after["arbitration_needed"]
        rec["conflict_detected"] = slot_after["conflict_detected"]
        conflict_tag = "（⚠ 与内部审查官存在分歧）" if slot_after["conflict_detected"] else ""
        if gate_after["approved"]:
            gate_note = f"【外援 3/3 全票闸门已解锁·{vote_tag}】{conflict_tag}"
        elif slot_after["approved"]:
            gate_note = f"【本槽 #{resolved_slot} 已认可·等待其余槽位 {vote_tag}】{conflict_tag}"
        elif slot_after["arbitration_needed"]:
            gate_note = f"【触发双审仲裁熔断·等待用户拍板（{vote_tag}）】{conflict_tag}"
        else:
            gate_note = f"【阻断推进·本槽须修复重审（{vote_tag}）】{conflict_tag}"
    else:
        rec["arbitration_needed"] = False
        rec["conflict_detected"] = False
        gate_note = "【自由讨论沙箱·不触碰闸门】"

    if rec.get("report_json_path"):
        try:
            _atomic_write_text(Path(rec["report_json_path"]), json.dumps(rec, ensure_ascii=False, indent=2))
        except OSError:
            pass

    if log_action:
        scope_tag = f" scope='{clean_scope}'" if clean_scope else ""
        append_log(
            state,
            category="EXTERNAL_EXPERT",
            severity="BLOCKER" if rec.get("verdict") == "REJECT_FATAL" or rec.get("arbitration_needed") else ("MAJOR" if rec.get("verdict") in ("REVISE", "ERROR") else "INFO"),
            actor_label=str(rec.get("expert_label") or f"外援专家 Codex #{resolved_slot}"),
            target_label=f"[{eff_mode}/{rec.get('kind', '')}{(':' + clean_eid) if clean_eid else ''}] {rec.get('title', '')}",
            action=f"EXTERNAL_CODEX_{rec.get('verdict', 'ERROR')}",
            detail=(
                f"{gate_note} [{rec.get('consult_id', '')}] slot=#{resolved_slot}{scope_tag} R{rec.get('review_round', 1)} "
                f"({rec.get('model', 'gpt-6.3-astra')}/{rec.get('effort', 'high')}, web={rec.get('web_search_enabled', True)}, {rec.get('duration_sec', 0)}s, stage={curr_stage}, iter=#{curr_iter}, "
                f"files={len(rec.get('file_hashes') or {})}{(' · 移除了上轮文件:' + ','.join(dropped_files)) if dropped_files else ''}, session={str(rec.get('session_id') or '')[:12] or 'N/A'}) {rec.get('summary', '')}"
            ),
            verdict="ARBITRATION_NEEDED" if rec.get("arbitration_needed") else str(rec.get("verdict") or "ERROR"),
            evidence_refs=[x for x in [str(rec.get("consult_id") or ""), str(rec.get("report_md_path") or ""), str(rec.get("session_id") or "")] if x],
        )
    if persist:
        with state_file_lock():
            _merge_disk_external_state(state, skip_running_slot=str(resolved_slot), active_run_token=str(run_token or ""))
            save_state(state)
    return rec


def prepare_and_mark_slot_async(
    state: dict[str, Any],
    *,
    expert_slot: int,
    kind: str,
    title: str,
    question: str,
    shard_scope: str = "",
    mode: str = "",
    experiment_id: str = "",
    requested_by: str = "唯一科研主管",
    workdir: str | Path = "",
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    auto_pack_evidence: bool = False,
    allow_shard_narrowing: bool = True,
    fresh_session: bool = False,
    model: str = "",
    effort: str = "",
    resume_session_id: str = "",
    enable_web_search: bool = True,
    timeout_sec: int = 600,
    codex_bin: str = "",
    artifact_html_path: str | Path = "",
    render_now: bool = True,
) -> tuple[str, Path, Path]:
    """
    第一等单槽流式异步准备接口（Stream-on-RedTeam-PASS）：
    1. 默认 `auto_pack_evidence=False`，配合互斥 `attached_files` 杜绝跨分片 STALE；
    2. 在跨进程文件锁 `state.json.lock` 下立即将该单个槽位标为 RUNNING（保留其他槽位运行态），按需刷新右侧大屏；
    3. 将只读任务 spec 落盘到 `runtime_state/external_jobs/<run_token>.req.json` 并立刻返回 `(run_token, req_path, out_path)`，
       供主控通过后台 `run_command(..., WaitMsBeforeAsync=1500)` 拉起 `scripts/run_external_slot_async.py`。
    """
    ensure_dirs()
    slot = _normalize_external_slot(expert_slot)
    if slot is None:
        raise ValueError(f"INVALID_EXTERNAL_SLOT: expert_slot 必须为 1..{EXTERNAL_EXPERT_POOL_SIZE}（当前 {expert_slot!r}）！")
    req = _prepare_external_consult_request(
        state,
        kind=kind,
        title=title,
        question=question,
        mode=mode,
        experiment_id=experiment_id,
        expert_slot=slot,
        shard_scope=shard_scope,
        requested_by=requested_by,
        workdir=workdir,
        attached_files=attached_files,
        extra_context=extra_context,
        auto_pack_evidence=auto_pack_evidence,
        allow_shard_narrowing=allow_shard_narrowing,
        fresh_session=fresh_session,
        model=model,
        effort=effort,
        resume_session_id=resume_session_id,
        enable_web_search=enable_web_search,
        timeout_sec=timeout_sec,
        codex_bin=codex_bin,
    )
    run_token = mk_id("ASYNC")
    eff_art_html = str(artifact_html_path).strip() if artifact_html_path else ""
    serial_req = {k: v for k, v in req.items() if k != "runner"}
    serial_req["workdir"] = str(req["workdir"])
    serial_req["save_dir"] = str(req["save_dir"])
    req_path = EXTERNAL_JOBS_DIR / f"{run_token}.req.json"
    out_path = EXTERNAL_JOBS_DIR / f"{run_token}.out.json"
    spec = {
        "run_token": run_token,
        "base_dir": str(BASE_DIR),
        "artifact_html_path": eff_art_html,
        "req": serial_req,
    }
    _atomic_write_text(req_path, json.dumps(spec, ensure_ascii=False, indent=2))
    try:
        with state_file_lock():
            mark_external_expert_slot_running(
                state,
                expert_slot=slot,
                stage=req["stage"],
                iteration=req["iteration"],
                experiment_id=req["experiment_id"],
                mode=req["mode"],
                kind=req["kind"],
                shard_scope=req["shard_scope"],
                title=req["title"],
                model=req["model"],
                effort=req["effort"],
                run_token=run_token,
                persist=True,
            )
            if render_now:
                try:
                    render_dashboard(state, artifact_html_path=eff_art_html or None)
                except Exception:
                    pass
    except Exception:
        if req_path.exists():
            try:
                req_path.unlink()
            except OSError:
                pass
        raise
    return run_token, req_path, out_path


def consult_external_expert(
    state: dict[str, Any],
    *,
    kind: str,
    title: str,
    question: str,
    mode: str = "",
    experiment_id: str = "",
    expert_slot: Optional[int] = None,
    shard_scope: str = "",
    record_to_state: bool = True,
    requested_by: str = "唯一科研主管",
    workdir: str | Path = "",
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    auto_pack_evidence: bool = True,
    allow_shard_narrowing: bool = False,
    fresh_session: bool = False,
    model: str = "",
    effort: str = "",
    resume_session_id: str = "",
    enable_web_search: bool = True,
    timeout_sec: int = 600,
    codex_bin: str = "",
    runner: Any = None,
) -> dict[str, Any]:
    """
    调用本机 Codex CLI 蓝色常驻联网外援专家（v13.6：默认 gpt-6.3-astra / 全局默认 high 可切回 max，--search 只读沙箱，3 槽分片并行 + 3/3 全票硬锁）：
    1. 双模式彻底解耦：
       - `GATE_REVIEW`：按 `expert_slot`（1/2/3）生成独立线程键 `{stage}#iter{it}#{eid or 'STAGE'}#slot{slot}`，
         自动打包阶段证据包、注入 `shard_scope`、计算附件 SHA-256 指纹、同槽 Round>=2 自动 `resume` 续聊；
       - `DISCUSSION`：纯自由头脑风暴沙箱，永远不触碰/解锁/锁定闸门或线程状态；
    2. `record_to_state=False` 时仅只读构造请求并执行 Codex，不写 `state` / `state.json`，
       供外部并发调度器完成后再调用 `record_external_consult_result(state, rec)` 原子合入；
    3. 全局急停冻结态硬拦截（ECOSYSTEM_FROZEN）；
    4. 自动检测致命冲突（REJECT_FATAL）及连续 >=10 轮返修打回仲裁预警（ARBITRATION）。
    """
    ensure_dirs()
    req = _prepare_external_consult_request(
        state,
        kind=kind,
        title=title,
        question=question,
        mode=mode,
        experiment_id=experiment_id,
        expert_slot=expert_slot,
        shard_scope=shard_scope,
        requested_by=requested_by,
        workdir=workdir,
        attached_files=attached_files,
        extra_context=extra_context,
        auto_pack_evidence=auto_pack_evidence,
        allow_shard_narrowing=allow_shard_narrowing,
        fresh_session=fresh_session,
        model=model,
        effort=effort,
        resume_session_id=resume_session_id,
        enable_web_search=enable_web_search,
        timeout_sec=timeout_sec,
        codex_bin=codex_bin,
        runner=runner,
    )
    if not record_to_state:
        return _execute_prepared_external_consult(req)

    run_tok = mk_id("RUN")
    mark_external_expert_slot_running(
        state,
        expert_slot=req["expert_slot"],
        stage=req["stage"],
        iteration=req["iteration"],
        experiment_id=req["experiment_id"],
        mode=req["mode"],
        kind=req["kind"],
        shard_scope=req["shard_scope"],
        title=req["title"],
        model=req["model"],
        effort=req["effort"],
        run_token=run_tok,
        persist=True,
    )
    try:
        rec = _execute_prepared_external_consult(req)
    except Exception:
        clear_external_expert_slot_running(state, expert_slot=req["expert_slot"], run_token=run_tok, persist=True)
        raise
    return record_external_consult_result(state, rec, persist=True, run_token=run_tok)


def consult_external_expert_parallel(
    state: dict[str, Any],
    tasks: list[dict[str, Any]],
    *,
    max_workers: int = EXTERNAL_EXPERT_POOL_SIZE,
    mark_running: bool = True,
    render_on_start: bool = False,
) -> list[dict[str, Any]]:
    """
    真正线程安全的 3 槽并发 Codex 分片审查封装：
    1. 主线程一次性校验并装配全部 task（零共享 state 并发写，自动分配空闲槽位且禁止同批同目标同槽冲突）；
    2. 并发启动 ThreadPoolExecutor 调用 `external_expert.run_codex_consultation(...)`（期间不互覆 `state.json`）；
    3. 全部完成后按原序串行调用 `record_external_consult_result(state, rec, persist=False)` 原子合入并单次 `save_state(state)`；
    4. 即使某单槽抛出未捕获异常也降级为 ERROR 记录，绝不丢失其他槽位的审稿结果！
    """
    ensure_dirs()
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("INVALID_PARALLEL_TASKS: tasks 必须为非空任务字典列表！")
    if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
        raise ValueError(f"INVALID_MAX_WORKERS: max_workers 必须为 >=1 的整数（当前 {max_workers!r}）！")

    # 两遍分配：先锁定显式指定 expert_slot 的任务，再给未指定槽位的任务自动分配空闲槽（杜绝 [None, 1] 误碰撞！）
    reserved_slots: set[int] = set()
    for idx, raw_task in enumerate(tasks):
        if not isinstance(raw_task, dict):
            raise ValueError(f"INVALID_PARALLEL_TASK: tasks[{idx}] 必须为字典！")
        exp_s = raw_task.get("expert_slot")
        if exp_s is not None:
            reserved_slots.add(_normalize_external_slot(exp_s))  # type: ignore[arg-type]

    prepared: list[dict[str, Any]] = []
    auto_reserved: set[int] = set(reserved_slots)
    seen_gate_keys: set[str] = set()
    for idx, raw_task in enumerate(tasks):
        t = dict(raw_task)
        t.pop("record_to_state", None)
        t.pop("reserved_slots", None)
        req = _prepare_external_consult_request(state, reserved_slots=auto_reserved, **t)
        slot = req["expert_slot"]
        if req["mode"] == "GATE_REVIEW":
            if req["target_key"] in seen_gate_keys:
                raise ValueError(
                    f"DUPLICATE_PARALLEL_EXTERNAL_SLOT: 并发批次中存在重复门控目标 {req['target_key']}，请为每个分片指定不同 expert_slot (1/2/3)！"
                )
            seen_gate_keys.add(req["target_key"])
        auto_reserved.add(slot)
        prepared.append(req)

    run_tok = mk_id("PAR")
    if mark_running:
        marked_slots: set[int] = set()
        for req in prepared:
            s = req["expert_slot"]
            # 同槽混跑 GATE_REVIEW 与 DISCUSSION 时优先展示 GATE_REVIEW 运行态
            if s in marked_slots and req["mode"] != "GATE_REVIEW":
                continue
            mark_external_expert_slot_running(
                state,
                expert_slot=s,
                stage=req["stage"],
                iteration=req["iteration"],
                experiment_id=req["experiment_id"],
                mode=req["mode"],
                kind=req["kind"],
                shard_scope=req["shard_scope"],
                title=req["title"],
                model=req["model"],
                effort=req["effort"],
                run_token=run_tok,
                persist=False,
            )
            marked_slots.add(s)
        save_state(state)
        if render_on_start:
            try:
                render_dashboard(state)
            except Exception:
                pass

    results: list[dict[str, Any]] = [{} for _ in prepared]
    merge_done = False
    try:
        workers = min(max_workers, len(prepared))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            fut_map = {idx: pool.submit(_execute_prepared_external_consult, req) for idx, req in enumerate(prepared)}
            for idx, fut in fut_map.items():
                req = prepared[idx]
                try:
                    results[idx] = fut.result()
                except Exception as exc:
                    results[idx] = {
                        "consult_id": mk_id("CODEX"),
                        "provider": "codex_cli",
                        "expert_label": f"外援专家·Codex #{req['expert_slot']}",
                        "model": req["model"],
                        "effort": req["effort"],
                        "sandbox": "read-only",
                        "web_search_enabled": req["enable_web_search"],
                        "mode": req["mode"],
                        "advisory_only": req["mode"] == "DISCUSSION",
                        "gate_enforced": req["mode"] == "GATE_REVIEW",
                        "approved": False,
                        "kind": str(req["kind"] or "").strip().upper(),
                        "stage": req["stage"],
                        "iteration": req["iteration"],
                        "experiment_id": req["experiment_id"],
                        "expert_slot": req["expert_slot"],
                        "target_key": req["target_key"],
                        "shard_scope": req["shard_scope"],
                        "review_round": req["review_round"],
                        "title": req["title"],
                        "requested_by": req["requested_by"],
                        "workdir": str(req["workdir"]),
                        "attached_files": list(req["attached_files"]),
                        "file_hashes": {},
                        "skipped_files": [],
                        "changed_files": list(req["changed_files"]),
                        "dropped_files": list(req["dropped_files"]),
                        "prompt": req["question"],
                        "session_id": req["resume_session_id"],
                        "status": "ERROR",
                        "verdict": "ERROR",
                        "raw_verdict": "ERROR",
                        "structured_json": False,
                        "downgraded_reason": f"并发调用异常：{exc}",
                        "blocking_issues": [],
                        "minor_notes": [],
                        "issue_resolutions": [],
                        "summary": f"并发外援槽 #{req['expert_slot']} 调用失败：{exc}",
                        "response_body": "",
                        "error": str(exc),
                        "usage": {},
                        "duration_sec": 0.0,
                        "created_at": now_ts(),
                        "report_md_path": "",
                        "report_json_path": "",
                        "live_log_path": "",
                        "_prev_open_issues": list(req["prev_open_issues"]),
                    }
    finally:
        if mark_running:
            for req in prepared:
                clear_external_expert_slot_running(state, expert_slot=req["expert_slot"], run_token=run_tok, persist=False)
            if not merge_done:
                try:
                    save_state(state)
                except OSError:
                    pass

    merged: list[dict[str, Any]] = []
    for rec in results:
        merged.append(record_external_consult_result(state, rec, persist=False, run_token=run_tok))
    merge_done = True
    save_state(state)
    return merged


def resolve_external_arbitration(
    state: dict[str, Any],
    *,
    decision: str,
    reason: str,
    stage: Optional[str] = None,
    experiment_id: str = "",
    expert_slot: Optional[int] = None,
    resolved_by: str = "最高权限用户（你）",
) -> dict[str, Any]:
    """
    最高权限用户致命冲突 / 10 轮返修熔断仲裁裁决（严禁 AI 自裁）：
    - 支持 `expert_slot=1/2/3` 单槽仲裁，也支持 `expert_slot=None` 全槽仲裁（仅作用于已有正式送审记录的槽位，绝不空手跳过未审槽！）；
    - `ACCEPT_APPROVE`：采纳放行（仍绑定最新审查文件 SHA-256，若文件后续又修改则自动 STALE！）；
    - `FORCE_REVISE`：保持闸门锁定，附加用户整改指令；
    - `RECOMMEND_REWIND`：标记建议斩杀分支或调用 rewind_stage() 回退。
    """
    if state.get("global_frozen"):
        raise RuntimeError(f"ECOSYSTEM_FROZEN: 全局已冻结（{state.get('freeze_reason', '')}），严禁执行仲裁裁决！")
    clean_dec = str(decision or "").strip().upper()
    if clean_dec not in ("ACCEPT_APPROVE", "FORCE_REVISE", "RECOMMEND_REWIND"):
        raise ValueError(f"INVALID_ARBITRATION_DECISION: 非法裁决 {decision!r}，允许 ACCEPT_APPROVE / FORCE_REVISE / RECOMMEND_REWIND")
    clean_reason = str(reason or "").strip()
    if not clean_reason:
        raise ValueError("INVALID_ARBITRATION_REASON: 仲裁裁决必须填写明确理由！")

    explicit_slot = _normalize_external_slot(expert_slot, allow_none=True)
    target_stage = str(stage or state.get("research_stage") or "IDLE").strip()
    if target_stage not in ("IDLE", *STAGE_ORDER):
        raise ValueError(f"INVALID_ARBITRATION_STAGE: 非法仲裁阶段 {target_stage!r}，允许 ('IDLE', *STAGE_ORDER)")
    target_iter = max(1, _safe_nonneg_int(state.get("research_iteration"), 1) or 1)
    clean_eid = str(experiment_id or "").strip()
    if target_stage in PER_EXPERIMENT_STAGES:
        iter_exps = [
            e for e in state.get("experiments", [])
            if isinstance(e, dict)
            and (max(1, _safe_nonneg_int(e.get("iteration"), 1) or 1)) == target_iter
            and str(e.get("exp_id") or "").strip()
        ]
        if not clean_eid:
            active_exps = [str(e["exp_id"]).strip() for e in iter_exps if e.get("status") not in KILLED_EXPERIMENT_STATUSES]
            if active_exps:
                raise ValueError(
                    f"ARBITRATION_EXPERIMENT_ID_REQUIRED: 阶段 {target_stage} 存在活跃实验组 {active_exps}，仲裁必须显式指定 experiment_id，严禁空目标误写！"
                )
        else:
            if iter_exps and not any(str(e.get("exp_id") or "").strip() == clean_eid for e in iter_exps):
                raise ValueError(f"EXPERIMENT_NOT_REGISTERED: 实验组 {clean_eid} 未在当前阶段 {target_stage} 迭代 #{target_iter} 注册！")
            matched_exp = next((e for e in iter_exps if str(e.get("exp_id") or "").strip() == clean_eid), None)
            if matched_exp and matched_exp.get("status") in KILLED_EXPERIMENT_STATUSES:
                raise RuntimeError(
                    f"EXPERIMENT_ALREADY_KILLED: 实验组 {clean_eid} 状态为 {matched_exp.get('status')}，严禁对已斩杀分支执行仲裁！"
                )

    if not isinstance(state.get("external_expert_threads"), dict):
        state["external_expert_threads"] = {}
    if not isinstance(state.get("external_consults"), list):
        state["external_consults"] = []

    def _find_prev_gate(s: int) -> Optional[dict[str, Any]]:
        return next(
            (
                c for c in state["external_consults"]
                if isinstance(c, dict)
                and _is_external_gate_record(c)
                and str(c.get("stage") or "").strip() == target_stage
                and (max(1, _safe_nonneg_int(c.get("iteration"), 1) or 1)) == target_iter
                and str(c.get("experiment_id") or "").strip() == clean_eid
                and _record_effective_external_slot(c) == s
            ),
            None,
        )

    if explicit_slot is not None:
        prev_check = _find_prev_gate(explicit_slot)
        if prev_check is None:
            tkey = _external_target_key(target_stage, target_iter, clean_eid, explicit_slot)
            raise ValueError(
                f"ARBITRATION_NO_PRIOR_GATE_REVIEW: 目标 {tkey} 尚未有过任何 Codex 正式送审记录，严禁空手仲裁绕过！请先送审或使用 supreme_override_reason 特批。"
            )
        target_slots = [explicit_slot]
    else:
        slots_with_prior = [s for s in EXTERNAL_GATE_REQUIRED_SLOTS if _find_prev_gate(s) is not None]
        if not slots_with_prior:
            base_k = _external_target_key(target_stage, target_iter, clean_eid)
            raise ValueError(
                f"ARBITRATION_NO_PRIOR_GATE_REVIEW: 目标 {base_k} 尚未有过任何 Codex 正式送审记录，严禁空手仲裁绕过！请先送审或使用 supreme_override_reason 特批。"
            )
        if clean_dec == "ACCEPT_APPROVE":
            unapproved = [
                s for s in slots_with_prior
                if not _evaluate_single_external_slot(state, target_stage, target_iter, clean_eid, s, check_disk_hashes=False)["approved"]
            ]
            target_slots = unapproved or slots_with_prior
        else:
            target_slots = slots_with_prior

    verdict_map = {
        "ACCEPT_APPROVE": "ARBITRATION_APPROVED",
        "FORCE_REVISE": "REVISE",
        "RECOMMEND_REWIND": "REJECT_FATAL",
    }
    verdict = verdict_map[clean_dec]
    created_recs: list[dict[str, Any]] = []
    for s in target_slots:
        target_key, prev_t = _lookup_external_slot_thread(state, target_stage, target_iter, clean_eid, s)
        prev_gate = _find_prev_gate(s)
        assert prev_gate is not None
        bound_hashes = dict(prev_t.get("file_hashes") or {})
        bound_wd = str(prev_gate.get("workdir") or BASE_DIR)
        if not bound_hashes and isinstance(prev_gate.get("file_hashes"), dict):
            bound_hashes = dict(prev_gate["file_hashes"])
        carried_blockers: list[dict[str, Any]] = []
        if clean_dec == "FORCE_REVISE":
            raw_open = prev_t.get("open_issues") if isinstance(prev_t.get("open_issues"), list) and prev_t.get("open_issues") else (prev_gate.get("blocking_issues") or [])
            carried_blockers = [
                dict(b) for b in raw_open
                if isinstance(b, dict) and str(b.get("status") or "OPEN").strip().upper() != "FIXED"
            ]
        scope = str(prev_gate.get("shard_scope") or prev_t.get("shard_scope") or "").strip()
        rec = {
            "consult_id": mk_id("ARB"),
            "provider": "human_arbitration",
            "expert_label": f"最高权限仲裁（{resolved_by}）",
            "model": "human-override",
            "effort": "supreme",
            "sandbox": "governance",
            "mode": "GATE_REVIEW",
            "advisory_only": False,
            "gate_enforced": True,
            "lifecycle_exempt": EXTERNAL_EXPERT_LIFECYCLE_EXEMPT,
            "approved": clean_dec == "ACCEPT_APPROVE",
            "kind": "CUSTOM",
            "stage": target_stage,
            "iteration": target_iter,
            "experiment_id": clean_eid,
            "expert_slot": s,
            "shard_scope": scope,
            "target_key": target_key,
            "review_round": max(1, _safe_nonneg_int(prev_t.get("round"), 1) or 1),
            "title": f"双审仲裁裁决：{clean_dec}（槽#{s}）",
            "requested_by": resolved_by,
            "workdir": bound_wd,
            "attached_files": list(bound_hashes.keys()),
            "file_hashes": bound_hashes,
            "skipped_files": [],
            "changed_files": [],
            "prompt": f"针对 {target_key} 触发的双审冲突/熔断执行仲裁：{clean_dec}",
            "session_id": str(prev_t.get("session_id") or ""),
            "status": "COMPLETED",
            "verdict": verdict,
            "raw_verdict": clean_dec,
            "structured_json": True,
            "downgraded_reason": "",
            "blocking_issues": carried_blockers,
            "minor_notes": [],
            "issue_resolutions": [],
            "summary": clean_reason,
            "response_body": f"仲裁结论：`{clean_dec}`（槽 #{s}）\n\n裁决理由：{clean_reason}",
            "error": "",
            "usage": {},
            "duration_sec": 0.0,
            "created_at": now_ts(),
            "report_md_path": "",
            "report_json_path": "",
            "live_log_path": "",
            "arbitration_needed": False,
            "conflict_detected": False,
        }
        state["external_consults"].insert(0, rec)
        clear_external_expert_slot_running(state, expert_slot=s, persist=False)
        state["external_expert_threads"][target_key] = {
            "session_id": rec["session_id"],
            "expert_slot": s,
            "shard_scope": scope,
            "round": rec["review_round"],
            "open_issues": [] if clean_dec == "ACCEPT_APPROVE" else carried_blockers,
            "file_hashes": bound_hashes,
            "last_verdict": verdict,
            "last_consult_id": rec["consult_id"],
            "updated_at": now_ts(),
        }
        append_log(
            state,
            category="EXTERNAL_EXPERT",
            severity="BLOCKER",
            actor_label=resolved_by,
            target_label=f"外援仲裁 {target_key}",
            action=f"EXTERNAL_ARBITRATION_{clean_dec}",
            detail=f"[{rec['consult_id']}] slot=#{s} {clean_reason}",
            verdict=verdict,
            evidence_refs=[rec["consult_id"], target_key],
        )
        created_recs.append(rec)

    primary = created_recs[0]
    primary["resolved_slots"] = list(target_slots)
    label_slots = ",".join(f"#{s}" for s in target_slots)
    create_checkpoint(state, label=f"外援仲裁：{target_stage}/{clean_eid or 'STAGE'}[{label_slots}] → {clean_dec}", trigger="ARBITRATION")
    save_state(state)
    return primary


_AUTO_MIRROR = object()


def render_dashboard(
    state: dict[str, Any],
    artifact_html_path: Optional[Path | str] = None,
    mirror_html_path: Any = _AUTO_MIRROR,
) -> Path:
    """
    将 100% 真实的 Antigravity 多会话生态 state.json 渲染为侧边栏实时监视大屏：
    - 动态解析当前 WORKSPACE_MIRROR_HTML（修复 set_base_dir 后旧默认参数泄漏写错目录的 Bug）；
    - 转义 </、<!--、U+2028、U+2029，杜绝论文摘要特殊字符破坏内联脚本；
    - 原子落盘，绝不产生半截 HTML。
    """
    target_path = resolve_artifact_html_path(state=state, artifact_html_path=artifact_html_path)
    render_state = dict(state)
    if not str(render_state.get("live_ctx_endpoint") or "").strip():
        ep_file = RUNTIME_DIR / "live_context_watcher.endpoint"
        if ep_file.is_file():
            try:
                ep_url = ep_file.read_text(encoding="utf-8").strip()
                if re.match(r"^http://127\.0\.0\.1:\d+/live_ctx\.json$", ep_url):
                    render_state["live_ctx_endpoint"] = ep_url
            except OSError:
                pass
    try:
        render_state["external_gate_snapshot"] = get_external_expert_gate_status(state, check_disk_hashes=True)
    except Exception:
        render_state["external_gate_snapshot"] = None
    payload_json = (
        json.dumps(render_state, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("<!--", "<\\!--")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    html = load_dashboard_template().replace("__REAL_STATE_JSON__", payload_json)

    _atomic_write_text(target_path, html)
    resolved_mirror = WORKSPACE_MIRROR_HTML if mirror_html_path is _AUTO_MIRROR else mirror_html_path
    if resolved_mirror is not None:
        mirror_path = Path(resolved_mirror)
        if mirror_path.resolve() != target_path.resolve():
            _atomic_write_text(mirror_path, html)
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
