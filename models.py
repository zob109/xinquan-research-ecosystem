"""
心泉科研生态系统 (Xinquan Research Ecosystem) — 核心数据模型定义。
严格定义角色、生命周期状态、科研目标/KPI、审查单、70% 上下文代际交接包、
10 闸极严交接审查结果、人生轨迹/人生总结及全链路不可篡改日志结构。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


DEFAULT_CONTEXT_LIMIT_TOKENS = 512_000


class RoleCategory(str, Enum):
    COMMAND = "command"          # 指挥中枢（唯一主管）
    DESIGN = "design"            # 研究设计与工程实现
    AUDIT = "audit"              # 严苛审核与纠察（一票否决）
    LIFECYCLE = "lifecycle"      # 生命周期与交接守门
    ARCHIVE = "archive"          # 沉淀与学术档案


class AgentStatus(str, Enum):
    ACTIVE = "ACTIVE"                        # 正常运行中
    PAUSED_BY_USER = "PAUSED_BY_USER"        # 被用户最高权限打断/挂起
    HANDOFF_PREPARING = "HANDOFF_PREPARING"  # 上下文 >=70%，锁定新任务并起草交接包
    HANDOFF_REQUIRED = "HANDOFF_REQUIRED"    # 运行时达到 70% 红线，硬锁非交接派活
    HANDOFF_AUDITING = "HANDOFF_AUDITING"    # 交接包已提交给工作交接审核员审查
    HANDOFF_REVISION = "HANDOFF_REVISION"    # 交接审核未通过，强制打回重写
    STANDBY_RECEIVING = "STANDBY_RECEIVING"  # 新孵化同型继任者，待审完后接管
    FROZEN_KILLED = "FROZEN_KILLED"          # 全局急停终止待命
    ARCHIVED = "ARCHIVED"                    # 已完成交接，沉积入沉淀库


class Verdict(str, Enum):
    PENDING = "PENDING"
    PASS = "PASS"
    REJECT = "REJECT"
    VETO_BLOCKER = "VETO_BLOCKER"
    SUPREME_OVERRIDE = "SUPREME_OVERRIDE"


class Severity(str, Enum):
    BLOCKER = "BLOCKER"
    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"
    INFO = "INFO"


@dataclass
class RoleSpec:
    role_id: str
    name: str
    en_name: str
    category: RoleCategory
    singleton: bool
    has_veto_power: bool
    mission: str
    strict_duties: list[str]
    forbidden_actions: list[str]
    system_prompt: str
    context_limit_tokens: int = DEFAULT_CONTEXT_LIMIT_TOKENS
    handoff_threshold_pct: float = 70.0


@dataclass
class ResearchKPI:
    kpi_id: str
    title: str
    metric_definition: str
    target_value: str
    current_value: str
    eval_protocol: str
    status: str = "IN_PROGRESS"  # IN_PROGRESS | VERIFIED | AT_RISK | BLOCKED


@dataclass
class ResearchGoal:
    goal_id: str
    title: str
    objective: str
    workspace_path: str
    redlines: list[str]
    kpis: list[ResearchKPI]
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class AgentTask:
    task_id: str
    title: str
    description: str
    assigned_by: str
    assigned_to: str
    priority: str = "HIGH"  # SUPREME | CRITICAL | HIGH | NORMAL
    status: str = "IN_PROGRESS"  # QUEUED | IN_PROGRESS | BLOCKED_AUDIT | COMPLETED | INTERRUPTED
    evidence_refs: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class LifeTrajectoryEvent:
    timestamp: str
    phase: str
    summary: str
    detail: str
    context_pct: float
    related_id: str = ""


@dataclass
class LifeSummary:
    core_contributions: list[str]
    defects_intercepted: list[str]
    mistakes_and_reflections: list[str]
    advice_to_successor: list[str]
    final_context_pct: float
    total_tasks_handled: int
    total_audits_or_vetoes: int


@dataclass
class AgentMessage:
    msg_id: str
    timestamp: str
    sender_id: str
    sender_label: str
    receiver_id: str
    receiver_label: str
    msg_type: str  # DIRECTIVE | REPORT | AUDIT_REQUEST | AUDIT_VERDICT | HANDOFF_DRAFT | HANDOFF_VERDICT | SUPREME_INTERRUPT
    subject: str
    content: str
    evidence_refs: list[str] = field(default_factory=list)


@dataclass
class ExperimentGroup:
    exp_id: str
    name: str
    purpose: str
    hypothesis: str
    eval_protocol: str
    code_auditor_id: str
    experiment_auditor_id: str
    status: str = "DESIGNING"  # DESIGNING | AUDITING | RUNNING | VERIFIED | BLOCKED | KILLED_BRANCH | KILLED_BY_REWIND | TERMINATED | ARCHIVED
    idea_id: str = ""
    milestone: str = ""
    iteration: int = 1
    kill_reason: str = ""
    kill_id: Optional[str] = None
    created_at: str = field(default_factory=utc_now_iso)


@dataclass
class WorkIORecord:
    """智能体单次实际工作实录：完整保留接收到的输入与产出的实际工作成果，支持点击智能体直接审阅。"""
    io_id: str
    title: str
    stage: str
    status: str  # COMPLETED | VETO_BLOCKER | REJECT | IN_PROGRESS
    context_pct: float
    input_from: str
    input_instruction: str
    input_context_refs: list[str] = field(default_factory=list)
    input_raw_prompt: str = ""
    output_to: str = ""
    output_verdict: str = ""
    output_summary: str = ""
    output_deliverable: str = ""
    output_artifacts: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    timestamp: str = field(default_factory=utc_now_iso)


@dataclass
class AgentInstance:
    agent_id: str
    role_id: str
    role_name: str
    generation: int
    status: AgentStatus
    context_used_tokens: int
    model: str = "Gemini 4 Neon"
    thinking_effort: str = "high"  # 仅唯一科研主管为 xhigh，其余全部智能体为 high
    experiment_id: Optional[str] = None
    experiment_name: Optional[str] = None
    context_limit_tokens: int = DEFAULT_CONTEXT_LIMIT_TOKENS
    handoff_threshold_pct: float = 70.0
    predecessor_id: Optional[str] = None
    successor_id: Optional[str] = None
    active_handoff_id: Optional[str] = None
    tasks: list[AgentTask] = field(default_factory=list)
    transcript: list[dict[str, Any]] = field(default_factory=list)
    io_records: list[WorkIORecord] = field(default_factory=list)
    life_trajectory: list[LifeTrajectoryEvent] = field(default_factory=list)
    life_summary: Optional[LifeSummary] = None
    created_at: str = field(default_factory=utc_now_iso)
    archived_at: Optional[str] = None
    interrupt_reason: Optional[str] = None

    @property
    def display_name(self) -> str:
        exp_tag = f" [{self.experiment_id}]" if self.experiment_id else ""
        return f"{self.role_name}{exp_tag} Gen-{self.generation}"

    @property
    def context_pct(self) -> float:
        if self.context_limit_tokens <= 0:
            return 0.0
        return round((self.context_used_tokens / self.context_limit_tokens) * 100.0, 2)


@dataclass
class AuditFinding:
    finding_id: str
    severity: Severity
    category: str
    description: str
    evidence_ref: str
    remediation: str
    resolved: bool = False


@dataclass
class ResearchAuditReport:
    audit_id: str
    auditor_id: str
    auditor_role: str
    target_agent_id: str
    target_subject: str
    audit_type: str  # BASELINE_INSPECTION | IDEA_REDTEAM_AUDIT | PLAN_FAIRNESS_AUDIT | CODE_AUDIT | EXPERIMENT_AUDIT | RESULT_VERIFICATION | FINAL_MANUSCRIPT_AUDIT
    verdict: Verdict
    findings: list[AuditFinding]
    summary: str
    cited_paper_ids: list[str] = field(default_factory=list)
    stage: str = ""
    audit_track: str = ""
    supersedes_audit_id: Optional[str] = None
    created_at: str = field(default_factory=utc_now_iso)
    supreme_override_note: Optional[str] = None


@dataclass
class FetchedPaper:
    """基线纠察员拉取至本地论文实证库的目标论文实体（带 SHA-256 防幻觉校验）。"""
    paper_id: str
    arxiv_id: str
    title: str
    authors: list[str]
    venue_year: str
    source_url: str
    pdf_url: str
    local_path: str
    sha256: str
    size_bytes: int
    fetched_by: str
    fetched_at: str = field(default_factory=utc_now_iso)
    fetch_status: str = "VERIFIED_LOCAL"  # VERIFIED_LOCAL | FAILED
    abstract_excerpt: str = ""
    extracted_metrics: list[str] = field(default_factory=list)
    key_hyperparams: list[str] = field(default_factory=list)
    code_repo_url: str = ""
    acceptance_status: str = "STATUS_UNVERIFIED"  # ACCEPTED | UNDER_REVIEW | PREPRINT_UNREVIEWED | STATUS_UNVERIFIED
    accepted_venue: str = ""
    arxiv_comment: str = ""
    journal_ref: str = ""
    acceptance_evidence: str = ""
    topic: str = ""  # 课题动态赛道 ID/名称（随具体研究自定义，零写死领域）
    tags: list[str] = field(default_factory=list)
    paper_role: str = ""  # CORE_BASELINE | METHOD_PILLAR | COMPETITOR_COLLISION | REFERENCE_ONLY | EXCLUDED_REJECTED | ""
    origin_stage: str = ""  # SURVEY | IDEA_DESIGN | EXP_PLAN | ...
    classification_note: str = ""


@dataclass
class ChiefChatTurn:
    """最高权限用户与唯一科研主管的对话记录（用户发言绑定发言前完整时间节点快照，支持随时撤回还原）。"""
    turn_id: str
    sender: str  # user | chief
    sender_label: str
    text: str
    checkpoint_id: Optional[str] = None
    timestamp: str = field(default_factory=utc_now_iso)


@dataclass
class TimelineCheckpoint:
    """全生态系统时间节点快照（支持任意节点一键回溯与主管对话撤回全量还原）。"""
    checkpoint_id: str
    seq: int
    label: str
    trigger: str  # INITIAL | PRE_CHAT_TURN | MILESTONE | PAPER_FETCH | STAGE_GATE | MANUAL
    related_chat_id: Optional[str]
    timestamp: str
    summary_counts: dict[str, int]
    snapshot: dict[str, Any] = field(default_factory=dict)


class ResearchStage(str, Enum):
    """七阶段严谨科研推进流程（每阶段出口必须获最高权限用户批准，严禁未审批擅自跨阶段建工程师或开实验）。"""
    IDLE = "IDLE"                        # 阶段 0：静候立项
    SURVEY = "SURVEY"                    # 阶段 1：文献调研与基线论文拉取
    IDEA_DESIGN = "IDEA_DESIGN"          # 阶段 2：Idea 凝练与可证伪理论假设
    EXP_PLAN = "EXP_PLAN"                # 阶段 3：实验方案与公平性预审
    CODE_IMPL = "CODE_IMPL"              # 阶段 4：Golden Reference 实现与代码严审
    PERF_OPT = "PERF_OPT"                # 阶段 5：训练速度极致压缩与算子优化
    EXP_EXECUTION = "EXP_EXECUTION"      # 阶段 6：正式多 Seed 实验执行与监控
    VERIFY_CONCLUDE = "VERIFY_CONCLUDE"  # 阶段 7：消融扩展、多 Seed 验真与沉淀


@dataclass
class StageGate:
    """阶段门控审批单：主管汇报阶段成果与下一步计划，必须获用户批准才能进入下一阶段。"""
    stage: ResearchStage
    next_stage: Optional[ResearchStage]
    status: str  # IN_PROGRESS | AWAITING_APPROVAL | APPROVED | REVISION_REQUESTED
    summary: str
    proposed_next_actions: list[str] = field(default_factory=list)
    approved_by: Optional[str] = None
    feedback: str = ""
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class HandoffGateScore:
    gate_id: str
    gate_name: str
    weight: int
    is_fatal_redline: bool
    passed: bool
    score: int
    findings: str


@dataclass
class HandoffAuditResult:
    review_round: int
    auditor_id: str
    auditor_label: str
    verdict: Verdict  # PASS | REJECT | SUPREME_OVERRIDE
    total_score: int
    fatal_failures: list[str]
    gate_scores: list[HandoffGateScore]
    vague_terms_detected: list[str]
    required_revisions: list[str]
    reviewed_at: str = field(default_factory=utc_now_iso)


@dataclass
class HandoffPackage:
    """
    交接文档标准结构：严格要求事实/存疑/假设三分、精确证据溯源、
    完整失败/坑清单、冷启动断点、不变量红线核对、跨角色承诺及人生总结。
    """
    revision: int
    verified_facts: list[dict[str, str]]       # [{"claim": ..., "evidence": ..., "protocol": ...}]
    disputed_or_unverified: list[dict[str, str]]  # [{"item": ..., "risk": ..., "evidence": ...}]
    open_hypotheses: list[dict[str, str]]      # [{"hypothesis": ..., "falsification_plan": ...}]
    known_pitfalls_and_failures: list[dict[str, str]]  # [{"pitfall": ..., "evidence": ..., "prohibition": ...}]
    exact_resume_breakpoint: dict[str, str]    # {"current_state": ..., "first_atomic_action": ..., "precheck_gate": ..., "blockers": ...}
    redline_checklist: list[dict[str, str]]    # [{"redline": ..., "status": ..., "verified_at": ...}]
    inter_agent_commitments: list[dict[str, str]]  # [{"peer": ..., "direction": ..., "item": ..., "status": ...}]
    unresolved_blockers: list[str]
    life_trajectory_snapshot: list[LifeTrajectoryEvent]
    life_summary: LifeSummary
    submitted_at: str = field(default_factory=utc_now_iso)


@dataclass
class HandoffRecord:
    handoff_id: str
    role_id: str
    role_name: str
    outgoing_agent_id: str
    outgoing_label: str
    incoming_agent_id: str
    incoming_label: str
    auditor_agent_id: str
    auditor_label: str
    trigger_context_pct: float
    status: str  # DRAFTING | UNDER_AUDIT | REJECTED_REVISING | APPROVED_TRANSFERRED | SUPREME_APPROVED
    revisions: list[HandoffPackage] = field(default_factory=list)
    audit_history: list[HandoffAuditResult] = field(default_factory=list)
    successor_ack: Optional[str] = None
    created_at: str = field(default_factory=utc_now_iso)
    completed_at: Optional[str] = None


@dataclass
class KilledIdeaPostmortem:
    """被实验/红队证伪斩杀的 Idea 尸检档案：永久沉淀失败实证与避坑铁律，防止回退阶段后失忆重踩旧坑。"""
    kill_id: str
    rewind_id: str
    idea_id: str
    codename: str
    killed_from_stage: str
    rewound_to_stage: str
    triggered_kill_criteria: list[str]
    empirical_metrics_summary: str
    root_cause_analysis: str
    do_not_repeat_lessons: list[str]
    reusable_assets: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    authorized_by: str = "唯一科研主管 + 最高权限用户"
    killed_at: str = field(default_factory=utc_now_iso)
    vault_file: str = ""


@dataclass
class StageRewindRecord:
    """非破坏性科学阶段回退记录（保留全部已验证论文、失败日志与斩杀尸检，安全回收后续阶段专职子会话）。"""
    rewind_id: str
    from_stage: str
    to_stage: str
    iteration_after: int
    reason: str
    triggered_by: str
    rewind_kind: str = "IDEA_KILL"  # IDEA_KILL | PLAN_REVISION | SCOPE_RESET | VERIFY_SUPPLEMENT
    kill_id: Optional[str] = None
    consecutive_rewind_warning: bool = False
    archived_agent_ids: list[str] = field(default_factory=list)
    killed_conversation_ids: list[str] = field(default_factory=list)
    checkpoint_id: str = ""
    timestamp: str = field(default_factory=utc_now_iso)


@dataclass
class AuditLogEntry:
    log_id: str
    seq: int
    timestamp: str
    category: str       # GOAL | TASK | MESSAGE | AUDIT | CONTEXT | HANDOFF | ARCHIVE | PAPER_GROUNDING | TIME_TRAVEL | STAGE_REWIND | IDEA_KILL | SUPREME_INTERRUPT | SYSTEM
    severity: Severity
    actor_id: str
    actor_label: str
    target_id: str
    target_label: str
    actor_context_pct: float
    action: str
    detail: str
    verdict: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
