"""Standalone portable verification suite for xinquan-research-ecosystem v12.10."""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import live_runtime as lr  # noqa: E402
import paper_fetcher as pf  # noqa: E402


def _good_handoff_pkg(*, extra_blockers: list[str] | None = None, evidence_path: str = "F:\\科研工作区\\实验方案.md") -> dict:
    blockers = list(extra_blockers or [])
    return {
        "verified_facts": [
            {
                "claim": "1B 模型在 3 个随机种子下平均 Val PPL=14.14 (std=0.03, seed=42)",
                "evidence": f"{evidence_path} 与 PAPER-001 (arXiv:2607.10611)",
                "protocol": "n=3 seeds, seed=42, 20B tokens",
            }
        ],
        "disputed_or_unverified": [
            {
                "item": "7B 规模下的通信重叠比尚未真机实测",
                "risk": "PCIe 带宽可能成为瓶颈",
                "evidence": "AUD-STAGE3-001",
            }
        ],
        "open_hypotheses": [
            {
                "hypothesis": "分层二阶矩量化可维持 PPL 退化 <= 0.15",
                "falsification_plan": "M0.5 2B tokens 实测若 > +0.40 立即斩杀",
            }
        ],
        "known_pitfalls_and_failures": [
            {
                "pitfall": "无兜底 4-bit 二阶矩码本在离群层发散" + (f" ({', '.join(blockers)})" if blockers else ""),
                "evidence": "KILL-DEMO01 与 POSTMORTEM_IDEA_02_KILL_DEMO01.json",
                "prohibition": "严禁对 Embedding/LM-Head 使用无分层 4-bit 码本",
            }
        ],
        "exact_resume_breakpoint": {
            "current_state": "已完成阶段 2 理论红队三轮攻防并冻结白名单，准备进入阶段 3 方案设计",
            "first_atomic_action": "读取 runtime_state/state.json 与最新 POSTMORTEM 文件并派发阶段 3 设计师",
            "precheck_gate": "必须核验所有未闭环 VETO_BLOCKER 为 0 且白名单 100% 为已接收论文",
            "blockers": ("待闭环高危项：" + ", ".join(blockers)) if blockers else "当前无新增阻塞项，可按门控顺序推进",
        },
        "redline_checklist": [
            {"redline": "严禁跨阶段混用专职子 Agent", "status": "VERIFIED", "verified_at": "CP-001"},
            {"redline": "严禁将未接收预印本混充顶会成果", "status": "VERIFIED", "verified_at": "CP-001"},
            {"redline": "常规非 MoE 模型统一称常规全参模型", "status": "VERIFIED", "verified_at": "CP-001"},
        ],
        "inter_agent_commitments": [
            {"peer": "xq_experiment_designer", "direction": "outgoing", "item": "移交冻结白名单与避坑清单", "status": "READY"}
        ],
        "unresolved_blockers": blockers,
        "life_trajectory_snapshot": [
            {"timestamp": "2026-12-19 10:00:00", "phase": "INIT", "summary": "启动调研", "detail": "完成 arXiv 拉取与校验 28 篇论文", "context_pct": 12.0},
            {"timestamp": "2026-12-19 11:00:00", "phase": "AUDIT", "summary": "通过红队", "detail": "完成三轮理论反例攻防并全部闭环", "context_pct": 48.0},
            {"timestamp": "2026-12-19 12:00:00", "phase": "HANDOFF", "summary": "触发70%换代", "detail": "触达 70% 红线立即锁停新任务并起草 10 闸交接包", "context_pct": 71.2},
        ],
        "life_summary": {
            "core_contributions": ["完成阶段 2 全部理论推导并闭环全部反例"],
            "defects_intercepted": ["拦截 1 处预印本混入基线问题"],
            "mistakes_and_reflections": ["首轮未显式列出硬件带宽约束，二轮已补全"],
            "advice_to_successor": [
                "接棒后先核查 runtime_state/vault/POSTMORTEM_*.json",
                "严格遵守 70% 硬锁，严禁拖延交接",
            ],
            "final_context_pct": 71.2,
            "total_tasks_handled": 4,
            "total_audits_or_vetoes": 2,
        },
    }


class TestPortableEcosystemBundle(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_base_dir = lr.BASE_DIR

    def tearDown(self) -> None:
        lr.set_base_dir(self._orig_base_dir)

    def test_acceptance_inference_negation_venues_and_pdf_magic_gate(self) -> None:
        # 1. Under review must NEVER be misclassified as ACCEPTED
        u = pf.infer_acceptance_from_arxiv(comment="Submitted to NeurIPS 2026, 18 pages")
        self.assertEqual(u["acceptance_status"], "UNDER_REVIEW")

        # 2. Negated acceptance / rejected / withdrawn must NEVER be misclassified as ACCEPTED!
        neg1 = pf.infer_acceptance_from_arxiv(comment="Not accepted at ICLR 2026; updated preprint")
        self.assertEqual(neg1["acceptance_status"], "PREPRINT_UNREVIEWED")
        neg2 = pf.infer_acceptance_from_arxiv(comment="Withdrawn from NeurIPS 2025")
        self.assertEqual(neg2["acceptance_status"], "PREPRINT_UNREVIEWED")

        # 3. Explicit journal_ref & newly added systems/ML venues -> ACCEPTED
        a1 = pf.infer_acceptance_from_arxiv(journal_ref="ICML 2026 (PMLR Vol. 306)")
        self.assertEqual(a1["acceptance_status"], "ACCEPTED")
        a2 = pf.infer_acceptance_from_arxiv(comment="Accepted at EuroSys 2026")
        self.assertEqual(a2["acceptance_status"], "ACCEPTED")
        self.assertIn("EuroSys 2026", a2["accepted_venue"])
        a3 = pf.infer_acceptance_from_arxiv(comment="AISTATS 2025 Oral")
        self.assertEqual(a3["acceptance_status"], "ACCEPTED")

        # 4. HTML rate-limit page disguised as PDF MUST be rejected (PAPER_PDF_INVALID_CONTENT)!
        atom_xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">'
            b'<entry><id>http://arxiv.org/abs/2612.12345v2</id><title>Mock Paper</title>'
            b'<summary>Mock summary</summary><published>2026-12-01T00:00:00Z</published>'
            b'<author><name>Alice</name></author></entry></feed>'
        )
        fake_html_error = b"<html><body><h1>429 Rate Limit</h1>" + b"x" * 2048 + b"</body></html>"

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()

        with tempfile.TemporaryDirectory() as td:
            with mock.patch("urllib.request.urlopen", side_effect=[_FakeResp(atom_xml), _FakeResp(fake_html_error)]):
                with self.assertRaises(RuntimeError) as ctx:
                    pf.fetch_paper_from_arxiv(arxiv_id="2612.12345v2", vault_dir=td, fetched_by="test_scout", download_pdf=True)
                self.assertIn("PAPER_PDF_INVALID_CONTENT", str(ctx.exception))

            # Valid %PDF- succeeds and normalizes base arxiv_id (strips v2)
            valid_pdf = b"%PDF-1.5\n" + b"0" * 2048
            with mock.patch("urllib.request.urlopen", side_effect=[_FakeResp(atom_xml), _FakeResp(valid_pdf)]):
                p_ok = pf.fetch_paper_from_arxiv(arxiv_id="2612.12345v2", vault_dir=td, fetched_by="test_scout", download_pdf=True)
                self.assertEqual(p_ok.arxiv_id, "2612.12345")
                ok, _ = pf.verify_paper_grounding(p_ok, require_acceptance_verified=True)
                self.assertTrue(ok)

    def test_native_transcript_harvest_exact_api_tokens_modern_tools_and_compaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tf = pathlib.Path(td) / "transcript.jsonl"
            lines = [
                json.dumps({
                    "step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-19T10:00:00Z",
                    "model": "gemini-4-neon-xhigh", "input_tokens": 50000, "cache_read_tokens": 42000, "output_tokens": 800,
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": '"F:/repo/a.py"'}},
                        {"name": "edit_file", "args": {"Path": '"F:/repo/b.py"'}},
                    ],
                }),
                # Simulate >30% unexpected platform compaction cliff drop!
                json.dumps({
                    "step_index": 2, "type": "PLANNER_RESPONSE", "created_at": "2026-12-19T10:05:00Z",
                    "model": "gemini-4-neon-xhigh", "input_tokens": 2000, "cache_read_tokens": 18000, "output_tokens": 480,
                    "tool_calls": [
                        {"name": "write_file", "args": {"Path": '"F:/repo/c.py"'}},
                        {"name": "search_web", "args": {"query": '"FP4 training"'}},
                    ],
                }),
            ]
            tf.write_text("\n".join(lines) + "\n", encoding="utf-8")
            hv = lr.harvest_transcript(str(tf), context_limit_tokens=128000)
            self.assertTrue(hv["found"])
            self.assertEqual(hv["token_source"], "exact_api")
            self.assertEqual(hv["estimated_tokens"], 20480)
            self.assertAlmostEqual(hv["context_pct"], 16.0, places=1)
            self.assertTrue(hv["compaction_detected"])
            self.assertEqual(hv["model"], "gemini-4-neon-xhigh")
            tool_names = [t["tool"] for t in hv["tool_calls"]]
            self.assertEqual(tool_names, ["read_file", "edit_file", "write_file", "search_web"])
            self.assertEqual(hv["tool_calls"][0]["summary"], "F:/repo/a.py")

    def test_hard_locks_frozen_70pct_singleton_and_stale_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(router_conversation_id="router-locks", artifact_dir=td)
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-chief-1")

            # Singleton lock: cannot spawn a 2nd active chief_director
            with self.assertRaises(RuntimeError) as ctx_s:
                lr.upsert_agent(state, agent_id="AGT-CHIEF-DUP", role_id="chief_director", conversation_id="cid-chief-2")
            self.assertIn("SINGLETON_ROLE_VIOLATION", str(ctx_s.exception))

            # Advance IDLE -> SURVEY & spawn Stage 1 scout
            state, _ = lr.advance_stage(state, "SURVEY")
            lr.upsert_agent(state, agent_id="AGT-SCOUT-1", role_id="literature_scout", conversation_id="cid-scout-1")

            # 70% hard lock blocks regular dispatch, allows handoff draft task
            ag = state["agents"][-1]
            ag["context_pct"] = 72.5
            ag["status"] = "HANDOFF_REQUIRED"
            with self.assertRaises(RuntimeError) as ctx_70:
                lr.record_dispatch_started(state, agent_id="AGT-SCOUT-1", title="继续调研", input_from="主管", input_prompt="再找 5 篇论文")
            self.assertIn("CONTEXT_70PCT_HARD_LOCK", str(ctx_70.exception))
            rec_ho = lr.record_dispatch_started(
                state, agent_id="AGT-SCOUT-1", title="起草 10 闸交接包", input_from="守护层", input_prompt="起草交接包", is_handoff_draft_task=True
            )
            self.assertEqual(rec_ho["output"]["verdict"], "IN_PROGRESS")

            # Emergency stop freezes all operations & marks ALL agents FROZEN_KILLED
            state, kill_cids = lr.emergency_stop(state, reason="用户触发全局急停演练")
            self.assertTrue(state["global_frozen"])
            self.assertEqual(set(kill_cids), {"cid-chief-1", "cid-scout-1"})
            self.assertTrue(all(a["status"] == "FROZEN_KILLED" for a in state["agents"]))
            with self.assertRaises(RuntimeError) as ctx_frz:
                lr.upsert_agent(state, agent_id="AGT-NEW", role_id="baseline_inspector", conversation_id="cid-new")
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_frz.exception))

            # Standby/frozen dashboard MUST still show Paper Vault & Vault Node cleanly
            state["papers"].append({"paper_id": "P-1", "arxiv_id": "2607.10611", "title": "T1", "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2026"})
            state = lr.resume_ecosystem(state, note="解除冻结测试")
            self.assertFalse(state["global_frozen"])
            self.assertEqual(state["agents"], [])  # frozen killed archived cleanly
            html_path = lr.render_dashboard(state)
            html = pathlib.Path(html_path).read_text(encoding="utf-8")
            self.assertIn("NODE_PAPER_VAULT", html)
            self.assertIn("NODE_VAULT", html)

            # Stale wrong-stage agent injected directly must be blocked by record_dispatch_started & cleaned by sanitize_stage_agents
            state["research_stage"] = "EXP_PLAN"
            state["agents"].append({
                "agent_id": "AGT-ZOMBIE-S1", "role_id": "literature_scout", "role_name": "专项文献调研员",
                "generation": 1, "conversation_id": "cid-z1", "status": "ACTIVE", "live_state": "idle", "context_pct": 20.0,
            })
            with self.assertRaises(RuntimeError) as ctx_stale:
                lr.record_dispatch_started(state, agent_id="AGT-ZOMBIE-S1", title="非法派活", input_from="主管", input_prompt="干活")
            self.assertIn("STAGE_ROLE_ISOLATION_VIOLATION", str(ctx_stale.exception))
            state, cleaned = lr.sanitize_stage_agents(state)
            self.assertEqual(cleaned, ["cid-z1"])
            self.assertEqual(state["agents"], [])

    def test_strict_per_stage_role_isolation_matrix(self) -> None:
        """Every dedicated specialist role MUST only work in its own exclusive stage (zero cross-stage mixing)."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            all_stages = ["IDLE", *lr.STAGE_ORDER]
            dedicated_roles = [r for roles in lr.STAGE_DEDICATED_ROLES.values() for r in roles]
            self.assertEqual(len(dedicated_roles), 15)
            self.assertEqual(len(set(dedicated_roles)), 15)
            self.assertEqual(len(lr.ROLE_META), 18)

            specs = json.loads((REPO_ROOT / "references" / "subagent_specs.json").read_text(encoding="utf-8"))
            self.assertEqual({s["role_id"] for s in specs["subagents"]}, set(lr.ROLE_META.keys()))

            for stage in all_stages:
                state = lr.create_empty_state(router_conversation_id="router-iso", artifact_dir=td)
                state["research_stage"] = stage
                for gov in lr.GOVERNANCE_ROLES:
                    ag = lr.upsert_agent(state, agent_id=f"AGT-{gov}", role_id=gov, conversation_id=f"cid-{gov}")
                    self.assertEqual(ag["role_id"], gov)

                for rid in dedicated_roles:
                    owner = lr.ROLE_OWNER_STAGE[rid]
                    if owner == stage:
                        if stage in lr.PER_EXPERIMENT_STAGES:
                            with self.assertRaises(ValueError):
                                lr.upsert_agent(state, agent_id=f"AGT-BAD-{rid}", role_id=rid, conversation_id="cid-bad")
                            ag = lr.upsert_agent(
                                state, agent_id=f"AGT-{rid}", role_id=rid, conversation_id=f"cid-{rid}", experiment_id="EXP-001"
                            )
                            self.assertEqual(ag["experiment_id"], "EXP-001")
                        else:
                            ag = lr.upsert_agent(state, agent_id=f"AGT-{rid}", role_id=rid, conversation_id=f"cid-{rid}")
                            self.assertEqual(ag["owner_stage"], stage)
                    else:
                        with self.assertRaises(RuntimeError) as ctx:
                            lr.upsert_agent(
                                state,
                                agent_id=f"AGT-FORBID-{rid}",
                                role_id=rid,
                                conversation_id="cid-forbid",
                                experiment_id="EXP-001" if owner in lr.PER_EXPERIMENT_STAGES else "",
                            )
                        self.assertTrue(
                            "STAGE_ROLE_ISOLATION_VIOLATION" in str(ctx.exception)
                            or "STAGE_GATE_BLOCKED" in str(ctx.exception)
                        )

    def test_multiround_audit_gate_partial_branch_kill_rewind_circuit_breaker_and_grayscale_ui(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(project_name="全生命周期v12.1回归", router_conversation_id="router-main", artifact_dir=td)
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-chief-1")

            # Stage 0 -> Stage 1
            state, _ = lr.advance_stage(state, "SURVEY")
            lr.upsert_agent(state, agent_id="AGT-SCOUT-1", role_id="literature_scout", conversation_id="cid-scout-1")
            lr.upsert_agent(state, agent_id="AGT-BASE-1", role_id="baseline_inspector", conversation_id="cid-base-1")
            state["papers"].append({"paper_id": "PAPER-001", "arxiv_id": "2607.10611", "title": "M+Adam", "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2026"})

            # Cannot advance without Stage 1 audit PASS
            with self.assertRaises(RuntimeError) as ctx_no_pass:
                lr.advance_stage(state, "IDEA_DESIGN")
            self.assertIn("STAGE_EXIT_AUDIT_PASS_REQUIRED", str(ctx_no_pass.exception))

            # Multi-round audit: R1 VETO_BLOCKER blocks -> R2 PASS supersedes R1 and unlocks!
            lr.register_audit(
                state, audit_id="AUD-S1-R1", auditor_agent_id="AGT-BASE-1", target_agent_id="AGT-SCOUT-1",
                target_subject="阶段1论文池", audit_type="BASELINE_INSPECTION", verdict="VETO_BLOCKER",
                summary="漏标 1 篇接收状态", audit_track="S1_POOL",
            )
            with self.assertRaises(RuntimeError) as ctx_veto:
                lr.advance_stage(state, "IDEA_DESIGN")
            self.assertIn("STAGE_AUDIT_VETO_UNRESOLVED", str(ctx_veto.exception))

            lr.register_audit(
                state, audit_id="AUD-S1-R2", auditor_agent_id="AGT-BASE-1", target_agent_id="AGT-SCOUT-1",
                target_subject="阶段1论文池", audit_type="BASELINE_INSPECTION", verdict="PASS",
                summary="全部补验通过", audit_track="S1_POOL", supersedes_audit_id="AUD-S1-R1",
            )
            state, kills_s1 = lr.advance_stage(state, "IDEA_DESIGN", require_external_expert_approval=False)
            self.assertEqual(set(kills_s1), {"cid-scout-1", "cid-base-1"})

            # Stage 2 -> Stage 3 -> Stage 4 (using explicit supreme_override_reason on Stage 2/3 just to test override logging too)
            lr.upsert_agent(state, agent_id="AGT-TH-1", role_id="theory_architect", conversation_id="cid-th-1")
            lr.upsert_agent(state, agent_id="AGT-RT-1", role_id="idea_redteam_reviewer", conversation_id="cid-rt-1")
            lr.register_audit(
                state, audit_id="AUD-S2-PASS", auditor_agent_id="AGT-RT-1", target_agent_id="AGT-TH-1",
                target_subject="IDEA-02", audit_type="IDEA_REDTEAM_AUDIT", verdict="PASS", summary="理论零缺陷",
            )
            state, _ = lr.advance_stage(state, "EXP_PLAN", require_external_expert_approval=False)
            lr.upsert_agent(state, agent_id="AGT-DES-1", role_id="experiment_designer", conversation_id="cid-des-1")
            lr.upsert_agent(state, agent_id="AGT-FAUD-1", role_id="plan_fairness_auditor", conversation_id="cid-faud-1")
            state, _ = lr.advance_stage(state, "CODE_IMPL", supreme_override_reason="测试最高权限特批放行通道")
            self.assertTrue(any(l["action"] == "SUPREME_OVERRIDE_STAGE_ADVANCE" for l in state["logs"]))

            # Register TWO parallel milestone experiment groups in Stage 4 (CODE_IMPL)
            lr.register_experiment(state, exp_id="EXP-001", name="IDEA-02 消融分支A", idea_id="IDEA-02", milestone="M0.5")
            lr.register_experiment(state, exp_id="EXP-002", name="IDEA-02 主干分支B", idea_id="IDEA-02", milestone="M1")
            lr.upsert_agent(state, agent_id="AGT-ENG-1", role_id="research_engineer", conversation_id="cid-eng-1", experiment_id="EXP-001")
            lr.upsert_agent(state, agent_id="AGT-CAUD-1", role_id="code_auditor", conversation_id="cid-caud-1", experiment_id="EXP-001")
            lr.upsert_agent(state, agent_id="AGT-ENG-2", role_id="research_engineer", conversation_id="cid-eng-2", experiment_id="EXP-002")

            # Partial single-branch kill: ONLY EXP-001 dies, EXP-002 stays 100% alive in Stage 4!
            state, kills_branch = lr.kill_experiment(
                state, "EXP-001", reason="分支A 在 1B 实测吞吐退化 -18% 触发局部止损",
                postmortem={
                    "idea_id": "IDEA-02-BRANCH-A", "codename": "分支A",
                    "triggered_kill_criteria": ["K_SPEED"], "empirical_metrics_summary": "-18% tok/s",
                    "root_cause_analysis": "核融合访存未对齐", "do_not_repeat_lessons": ["禁用非对齐块大小"],
                },
            )
            self.assertEqual(state["research_stage"], "CODE_IMPL")
            self.assertEqual(set(kills_branch), {"cid-eng-1", "cid-caud-1"})
            self.assertIn("AGT-ENG-2", [a["agent_id"] for a in state["agents"]])
            self.assertEqual(state["experiments"][0]["status"], "KILLED_BRANCH")
            self.assertEqual(state["experiments"][1]["status"], "DESIGNING")

            # Mandatory postmortem gate: rewinding Stage 4 -> Stage 2 without killed_idea MUST fail!
            with self.assertRaises(ValueError) as ctx_pm:
                lr.rewind_stage(state, "IDEA_DESIGN", reason="效果不好直接撤回")
            self.assertIn("POSTMORTEM_REQUIRED_FOR_IDEA_REWIND", str(ctx_pm.exception))

            # Full rewind Stage 4 -> Stage 2 WITH postmortem -> 2nd kill triggers circuit breaker AND checkpoint contains rewind_rec!
            state, kills_rew = lr.rewind_stage(
                state, "IDEA_DESIGN",
                reason="Exp-002 主干实测触发 K2.1 (+0.62 PPL > +0.40)，整路斩杀回退阶段 2",
                killed_idea={
                    "idea_id": "IDEA-02", "codename": "GHR-M+Adam-v1",
                    "triggered_kill_criteria": ["K2.1 (+0.62 PPL > +0.40)"],
                    "empirical_metrics_summary": "1B 20B tokens Val PPL +0.62",
                    "root_cause_analysis": "低秩离群层无兜底量化方差超界",
                    "do_not_repeat_lessons": ["严禁对 Embedding/LM-Head 使用无分层 4-bit 二阶矩码本"],
                },
            )
            self.assertEqual(state["research_stage"], "IDEA_DESIGN")
            self.assertEqual(set(kills_rew), {"cid-eng-2"})
            self.assertTrue(state["stage_rewinds"][0]["consecutive_rewind_warning"])
            self.assertTrue(state["stage_gate"]["circuit_breaker_alert"])

            # Verify saved CP-XXX.json snapshot ACTUALLY contains the rewind_rec (bug fix check!)
            last_cp = state["checkpoints"][-1]
            cp_snap = json.loads(pathlib.Path(last_cp["file"]).read_text(encoding="utf-8"))
            self.assertEqual(len(cp_snap["stage_rewinds"]), 1)
            self.assertEqual(cp_snap["stage_rewinds"][0]["checkpoint_id"], last_cp["checkpoint_id"])

            # Anti-amnesia dispatch gate in Stage 2: dispatching without postmortem reference MUST fail!
            lr.upsert_agent(state, agent_id="AGT-TH-ITER2", role_id="theory_architect", conversation_id="cid-th-2", generation=1)
            with self.assertRaises(RuntimeError) as ctx_amnesia:
                lr.record_dispatch_started(state, agent_id="AGT-TH-ITER2", title="提出新 Idea", input_from="主管", input_prompt="再想一个新的低比特优化器")
            self.assertIn("POSTMORTEM_INJECTION_REQUIRED", str(ctx_amnesia.exception))

            # Passing active postmortem refs unlocks dispatch cleanly!
            lr.record_dispatch_started(
                state, agent_id="AGT-TH-ITER2", title="带尸检提出新 Idea", input_from="主管",
                input_prompt="基于既有尸检设计绕开离群层发散的新方案",
                context_refs=lr.get_active_postmortem_refs(state),
            )

            # Verify dashboard renders grayscale collapsible explored branches + Vault timeline + circuit breaker pill!
            html = pathlib.Path(lr.render_dashboard(state)).read_text(encoding="utf-8")
            self.assertIn("NODE_KILLED_EXPLORED", html)
            self.assertIn("toggle-killed-exps", html)
            self.assertIn("科学阶段回退时间线", html)
            self.assertIn("防死循环熔断预警", html)
            self.assertNotIn("\u7a20\u5bc6", html)

    def test_handoff_auditor_v12_1_chinese_provenance_g6_autoinject_and_deadlock_breaker(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(router_conversation_id="router-ho", artifact_dir=td)
            state["research_stage"] = "IDEA_DESIGN"
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-chief-1")
            lr.upsert_agent(state, agent_id="AGT-HO-1", role_id="handoff_auditor", conversation_id="cid-ho-1")
            lr.upsert_agent(state, agent_id="AGT-TH-1", role_id="theory_architect", conversation_id="cid-th-1")

            # Inject an active killed_idea and unresolved VETO_BLOCKER -> G6 MUST catch if omitted!
            state["killed_ideas"].append({"kill_id": "KILL-AUTO99", "idea_id": "IDEA-OLD", "codename": "Old", "vault_file": "POSTMORTEM_OLD.json"})
            state["audits"].append({"audit_id": "AUD-OPEN-88", "stage": "IDEA_DESIGN", "verdict": "VETO_BLOCKER", "audit_track": "T1"})

            # Non-handoff_auditor attempting to audit theory_architect MUST fail!
            with self.assertRaises(PermissionError) as ctx_role:
                lr.audit_runtime_handoff(
                    state, handoff_id="HO-BADROLE", outgoing_agent_id="AGT-TH-1", incoming_label="Gen-2",
                    auditor_agent_id="AGT-CHIEF-1", pkg_dict=_good_handoff_pkg(),
                )
            self.assertIn("HANDOFF_AUDITOR_ROLE_REQUIRED", str(ctx_role.exception))

            # Omitting KILL-AUTO99 / AUD-OPEN-88 causes G6 REJECT!
            res_rej = lr.audit_runtime_handoff(
                state, handoff_id="HO-TEST-1", outgoing_agent_id="AGT-TH-1", incoming_label="Gen-2",
                auditor_agent_id="AGT-HO-1", pkg_dict=_good_handoff_pkg(extra_blockers=[]), review_round=1,
            )
            self.assertEqual(res_rej["verdict"], "REJECT")
            self.assertTrue(any("G6" in f for f in res_rej["fatal_failures"]))

            # Banned non-MoE term caught by G2!
            bad_term_pkg = _good_handoff_pkg(extra_blockers=["KILL-AUTO99", "AUD-OPEN-88"])
            bad_term_pkg["open_hypotheses"][0]["hypothesis"] = "\u7a20\u5bc6模型对比"
            res_term = lr.audit_runtime_handoff(
                state, handoff_id="HO-TEST-TERM", outgoing_agent_id="AGT-TH-1", incoming_label="Gen-2",
                auditor_agent_id="AGT-HO-1", pkg_dict=bad_term_pkg, review_round=1,
            )
            self.assertEqual(res_term["verdict"], "REJECT")
            self.assertIn("\u7a20\u5bc6", res_term["vague_terms_detected"])

            # Including auto-injected blockers + Chinese provenance path passes 100/100 PASS!
            res_pass = lr.audit_runtime_handoff(
                state, handoff_id="HO-TEST-1", outgoing_agent_id="AGT-TH-1", incoming_label="Gen-2",
                auditor_agent_id="AGT-HO-1", pkg_dict=_good_handoff_pkg(extra_blockers=["KILL-AUTO99", "AUD-OPEN-88"]), review_round=2,
            )
            self.assertEqual(res_pass["verdict"], "PASS")
            self.assertGreaterEqual(res_pass["total_score"], 90)

            # Complete rotation writes collision-free iter+handoff_id vault file!
            old_cid = lr.complete_agent_rotation(
                state, handoff_id="HO-TEST-1", outgoing_agent_id="AGT-TH-1",
                incoming_agent_id="AGT-TH-1", incoming_conversation_id="cid-th-2",
                life_summary=_good_handoff_pkg()["life_summary"],
            )
            self.assertEqual(old_cid, "cid-th-1")
            self.assertIn("_iter1_gen1_HO-TEST-1.json", state["archived_agents"][0]["vault_file"])

            # Deadlock breaker: handoff_auditor itself rotating CAN be audited by chief_director (still zero self-audit!)
            res_ho_self = lr.audit_runtime_handoff(
                state, handoff_id="HO-AUD-ROT", outgoing_agent_id="AGT-HO-1", incoming_label="交接审稿Gen-2",
                auditor_agent_id="AGT-CHIEF-1", pkg_dict=_good_handoff_pkg(extra_blockers=["KILL-AUTO99", "AUD-OPEN-88"]), review_round=1,
            )
            self.assertEqual(res_ho_self["verdict"], "PASS")

    def test_sync_live_states_missing_dead_and_cross_os_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(router_conversation_id="router-sync", artifact_dir=td)
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-alive", live_state="running")
            lr.upsert_agent(state, agent_id="AGT-HO-1", role_id="handoff_auditor", conversation_id="cid-ghost", live_state="running")

            # Missing conversation_id must be marked stopped, not forever running!
            lr.sync_live_states(state, [{"conversationId": "cid-alive", "state": "idle", "stateDetail": "待命中"}])
            by_id = {a["agent_id"]: a for a in state["agents"]}
            self.assertEqual(by_id["AGT-CHIEF-1"]["live_state"], "idle")
            self.assertEqual(by_id["AGT-HO-1"]["live_state"], "stopped")

            # Cross-OS rollback fallback: mutate checkpoint file path to a fake Linux path -> must still restore from CHECKPOINTS_DIR!
            cp = lr.create_checkpoint(state, label="跨平台迁移测试")
            cp["file"] = "/home/antigravity/nonexistent_old_host/checkpoints/CP-001.json"
            restored, _ = lr.rollback_checkpoint(state, "CP-001")
            self.assertEqual(restored["project_id"], state["project_id"])

    def test_legacy_v10_load_rollback_auto_sanitize_and_new_session_adoption(self) -> None:
        """Loading or rolling back a legacy v10/v11 state MUST auto-archive old cross-stage/killed agents, never resurrecting baseline_inspector into Stage 2/3!"""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            lr.ensure_dirs()
            # Build a realistic legacy v10 state like CP-027 / CP-022 with Stage-1 scouts, baseline_inspector & FROZEN_KILLED nodes
            legacy = lr.create_empty_state(project_name="旧v10快照迁移测试", router_conversation_id="old-router", artifact_dir=td)
            legacy["version"] = "v10_sibling_pool_rotatable_chief"
            legacy["research_stage"] = "EXP_PLAN"
            legacy["global_frozen"] = True
            legacy["papers"].append({"paper_id": "PAPER-01", "arxiv_id": "2607.10611", "title": "M+Adam", "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2026"})
            legacy["agents"] = [
                {"agent_id": "AGENT-SCOUT-A", "role_id": "literature_scout", "role_name": "专项文献调研员", "generation": 1, "conversation_id": "cid-s1", "status": "ACTIVE", "live_state": "idle", "context_pct": 31.0},
                {"agent_id": "AGENT-INSPECTOR-S3", "role_id": "baseline_inspector", "role_name": "文献与基线纠察员", "generation": 1, "conversation_id": "cid-bi", "status": "FROZEN_KILLED", "live_state": "killed", "context_pct": 42.0},
                {"agent_id": "AGENT-THEORY-S3", "role_id": "theory_architect", "role_name": "理论与 Idea 架构师", "generation": 1, "conversation_id": "cid-th", "status": "FROZEN_KILLED", "live_state": "killed", "context_pct": 28.0},
                {"agent_id": "AGENT-HO-OLD", "role_id": "handoff_auditor", "role_name": "工作交接审核员", "generation": 1, "conversation_id": "cid-old-ho", "status": "ACTIVE", "live_state": "idle", "context_pct": 27.0},
            ]
            lr.save_state(legacy)

            # 1. load_state(auto_sanitize=True) MUST immediately archive Stage 1/2 & FROZEN_KILLED legacy nodes!
            loaded = lr.load_state()
            self.assertEqual([a["agent_id"] for a in loaded["agents"]], ["AGENT-HO-OLD"])
            self.assertEqual(len(loaded["archived_agents"]), 3)
            self.assertEqual(len(loaded["papers"]), 1)

            # 2. adopt_workspace_in_new_session MUST also archive dead previous-session governance agents (cid-old-ho not in new session's live_subagents)
            adopted = lr.adopt_workspace_in_new_session(
                loaded,
                router_conversation_id="brand-new-router-cid",
                artifact_dir=td,
                live_subagents=[],
                unfreeze=True,
            )
            self.assertEqual(adopted["agents"], [])
            self.assertFalse(adopted["global_frozen"])
            self.assertEqual(adopted["router_conversation_id"], "brand-new-router-cid")
            self.assertEqual(len(adopted["archived_agents"]), 4)
            self.assertEqual(len(adopted["papers"]), 1)

            # 3. Rolling back to a legacy CP-022-style IDEA_DESIGN checkpoint with Stage-1 baseline_inspector MUST auto-clean Stage-1 roles!
            cp22_snap = lr.create_empty_state(router_conversation_id="cloud-router", artifact_dir=td)
            cp22_snap["research_stage"] = "IDEA_DESIGN"
            cp22_snap["agents"] = [
                {"agent_id": "AGENT-SCOUT-A", "role_id": "literature_scout", "role_name": "专项文献调研员", "generation": 1, "conversation_id": "c1", "status": "ACTIVE", "live_state": "idle"},
                {"agent_id": "AGENT-BASE-OLD", "role_id": "baseline_inspector", "role_name": "文献与基线纠察员", "generation": 2, "conversation_id": "c2", "status": "ACTIVE", "live_state": "idle"},
                {"agent_id": "AGENT-TH-G3", "role_id": "theory_architect", "role_name": "理论与 Idea 架构师", "generation": 3, "conversation_id": "c3", "status": "ACTIVE", "live_state": "idle"},
            ]
            cp22_file = lr.CHECKPOINTS_DIR / "CP-022.json"
            cp22_file.write_text(json.dumps(cp22_snap, ensure_ascii=False), encoding="utf-8")
            adopted["checkpoints"].append({"checkpoint_id": "CP-022", "seq": 22, "label": "legacy CP-022", "file": str(cp22_file)})
            restored, _ = lr.rollback_checkpoint(adopted, "CP-022")
            self.assertEqual([a["role_id"] for a in restored["agents"]], ["theory_architect"])

            # 4. Dashboard JS defense-in-depth stage filter present
            html = pathlib.Path(lr.render_dashboard(restored)).read_text(encoding="utf-8")
            self.assertIn("STAGE_ALLOWED_UI", html)

    def test_v12_3_governance_hard_locks_retire_archivist_and_anti_bypass(self) -> None:
        """Verify Gen-2 handoff lock, Gen-1 disguise replacement lock, replay lock, and mandatory archivist retirement."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(router_conversation_id="router-gov", artifact_dir=td)
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-c1")
            state, _ = lr.advance_stage(state, "SURVEY")
            lr.upsert_agent(state, agent_id="AGT-BASE-1", role_id="baseline_inspector", conversation_id="cid-b1")
            lr.upsert_agent(state, agent_id="AGT-SCOUT-T1", role_id="literature_scout", scope_tag="Track1-FP4", conversation_id="cid-s1")

            # 1. Cannot sneak Gen-2 without handoff_auditor PASS
            with self.assertRaises(PermissionError) as ctx_g2:
                lr.upsert_agent(state, agent_id="AGT-BASE-2", role_id="baseline_inspector", generation=2, conversation_id="cid-b2")
            self.assertIn("HANDOFF_AUDIT_REQUIRED_FOR_NEXT_GEN", str(ctx_g2.exception))

            # 2. retire_completed_agent requires real archivist_scribe & real non-boilerplate life_summary
            real_ls = _good_handoff_pkg()["life_summary"]
            with self.assertRaises(PermissionError) as ctx_arch:
                lr.retire_completed_agent(state, agent_id="AGT-BASE-1", life_summary=real_ls, archivist_agent_id="AGT-CHIEF-1", require_external_approval=False)
            self.assertIn("ARCHIVIST_SCRIBE_REQUIRED", str(ctx_arch.exception))

            lr.upsert_agent(state, agent_id="AGT-ARCH-1", role_id="archivist_scribe", conversation_id="cid-arch1")
            with self.assertRaises(ValueError) as ctx_boiler:
                lr.retire_completed_agent(
                    state, agent_id="AGT-BASE-1", archivist_agent_id="AGT-ARCH-1", require_external_approval=False,
                    life_summary={"core_contributions": ["done"], "mistakes_and_reflections": ["阶段切换/回退自动归档：stub"], "advice_to_successor": ["ok"]},
                )
            self.assertIn("LIFE_SUMMARY_BOILERPLATE_FORBIDDEN", str(ctx_boiler.exception))

            # v13.3: retiring baseline_inspector at 100% WITHOUT a PASS handoff_id MUST raise OVER70_HANDOFF_AUDIT_REQUIRED!
            next(a for a in state["agents"] if a["agent_id"] == "AGT-BASE-1")["context_pct"] = 100.0
            with self.assertRaises(PermissionError) as ctx_o70:
                lr.retire_completed_agent(state, agent_id="AGT-BASE-1", life_summary=real_ls, archivist_agent_id="AGT-ARCH-1", reason="Wave 1B 结项")
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED", str(ctx_o70.exception))

            # Simulate legacy pre-v13.3 archive of baseline_inspector at 100% WITHOUT handoff audit -> disguising Gen-2 as generation=1 MUST still fail!
            next(a for a in state["agents"] if a["agent_id"] == "AGT-BASE-1")["context_pct"] = 65.0
            state, killed_b1 = lr.retire_completed_agent(state, agent_id="AGT-BASE-1", life_summary=real_ls, archivist_agent_id="AGT-ARCH-1", reason="Wave 1B 结项", require_external_approval=False)
            next(a for a in state["archived_agents"] if a["agent_id"] == "AGT-BASE-1")["context_pct"] = 100.0
            self.assertEqual(killed_b1, "cid-b1")
            self.assertIn("学术档案与沉淀编纂员", state["archived_agents"][0]["archived_by"])
            with self.assertRaises(PermissionError) as ctx_disguise:
                lr.upsert_agent(state, agent_id="AGT-BASE-FAKEG1", role_id="baseline_inspector", generation=1, conversation_id="cid-b2")
            self.assertIn("HANDOFF_AUDIT_REQUIRED_FOR_REPLACEMENT", str(ctx_disguise.exception))

            # Meanwhile a scout on a DIFFERENT scope_tag ("Track2-ICLR2027") is allowed even after Track1-FP4 archived at 100%!
            next(a for a in state["agents"] if a["agent_id"] == "AGT-SCOUT-T1")["context_pct"] = 65.0
            state, _ = lr.retire_completed_agent(state, agent_id="AGT-SCOUT-T1", life_summary=real_ls, archivist_agent_id="AGT-ARCH-1", require_external_approval=False)
            next(a for a in state["archived_agents"] if a["agent_id"] == "AGT-SCOUT-T1")["context_pct"] = 100.0
            lr.upsert_agent(state, agent_id="AGT-SCOUT-T2", role_id="literature_scout", scope_tag="Track2-ICLR2027", conversation_id="cid-s2")

            # 3. Handoff replay & target mismatch blocked in complete_agent_rotation!
            lr.upsert_agent(state, agent_id="AGT-HO-1", role_id="handoff_auditor", conversation_id="cid-ho1")
            res = lr.audit_runtime_handoff(
                state, handoff_id="HO-REPLAY-1", outgoing_agent_id="AGT-SCOUT-T2", incoming_label="Gen-2",
                auditor_agent_id="AGT-HO-1", pkg_dict=_good_handoff_pkg(), review_round=1,
            )
            self.assertEqual(res["verdict"], "PASS")
            with self.assertRaises(PermissionError) as ctx_mis:
                lr.complete_agent_rotation(
                    state, handoff_id="HO-REPLAY-1", outgoing_agent_id="AGT-CHIEF-1",
                    incoming_agent_id="AGT-CHIEF-2", incoming_conversation_id="cid-c2", life_summary=real_ls,
                )
            self.assertIn("HANDOFF_TARGET_MISMATCH", str(ctx_mis.exception))

            lr.complete_agent_rotation(
                state, handoff_id="HO-REPLAY-1", outgoing_agent_id="AGT-SCOUT-T2",
                incoming_agent_id="AGT-SCOUT-T2-G2", incoming_conversation_id="cid-s2-g2",
                life_summary=real_ls, archivist_agent_id="AGT-ARCH-1",
            )
            with self.assertRaises(PermissionError) as ctx_rep:
                lr.complete_agent_rotation(
                    state, handoff_id="HO-REPLAY-1", outgoing_agent_id="AGT-SCOUT-T2-G2",
                    incoming_agent_id="AGT-SCOUT-T2-G3", incoming_conversation_id="cid-s2-g3", life_summary=real_ls,
                )
            self.assertIn("HANDOFF_ALREADY_CONSUMED", str(ctx_rep.exception))

    def test_v12_3_all_line_audit_bugfixes(self) -> None:
        """Verify all 8 line-by-line audit fixes: dynamic mirror path, script escaping, compaction dedup, latest-25 tools, exact token tracking, null-safe handoff audit, arXiv Error entry, standby governance UI."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(project_name="逐行审计回归\u2028测试<!--safe-->", router_conversation_id="router-fix", artifact_dir=td)
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-c1")

            # 1. Dynamic mirror path MUST write to td/web/index.html, NEVER pollute REPO_ROOT/web!
            out_html = lr.render_dashboard(state)
            self.assertTrue((pathlib.Path(td) / "web" / "index.html").is_file())
            self.assertFalse((REPO_ROOT / "web").exists())
            html_txt = pathlib.Path(out_html).read_text(encoding="utf-8")
            self.assertNotIn("\u2028", html_txt)
            self.assertIn("NODE_HANDOFF_STANDBY", html_txt)
            self.assertIn("NODE_ARCHIVIST_STANDBY", html_txt)
            self.assertIn("已停止/失联", html_txt)

            # 2. Compaction alert dedup + exact_api token non-double-counting + latest 25 tools
            tf = pathlib.Path(td) / "t.jsonl"
            tf.write_text(
                "\n".join([
                    json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "input_tokens": 30000, "cache_read_tokens": 20000, "output_tokens": 500, "tool_calls": [{"name": f"tool_{i}", "args": {}} for i in range(30)]}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "input_tokens": 5000, "cache_read_tokens": 10000, "output_tokens": 360, "tool_calls": [{"name": "tool_latest", "args": {}}]}),
                ]) + "\n",
                encoding="utf-8",
            )
            state["agents"][0]["transcript_uri"] = str(tf)
            lr.sync_live_states(state, [{"conversationId": "cid-c1", "state": "idle"}])
            lr.sync_live_states(state, [{"conversationId": "cid-c1", "state": "idle"}])
            comp_logs = [l for l in state["logs"] if l["action"] == "COMPACTION_LEAK_DETECTED"]
            self.assertEqual(len(comp_logs), 1)

            # track_session_tokens must NOT double-count when exact_api exists
            tk = lr.track_session_tokens(state, agent_id="AGT-CHIEF-1", input_text="x" * 20000, output_text="y" * 20000)
            self.assertEqual(tk["context_used_tokens"], 15360)

            # record_agent_io preserves latest 25 tools (including tool_latest!)
            io_rec = lr.record_agent_io(
                state, agent_id="AGT-CHIEF-1", title="测工具截断", input_from="用户", input_prompt="p",
                output_to="用户", output_verdict="OK", output_summary="ok", output_deliverable="ok",
            )
            self.assertEqual(io_rec["tool_calls_snapshot"][-1]["tool"], "tool_latest")
            self.assertEqual(len(io_rec["tool_calls_snapshot"]), 25)

            # 3. resume_ecosystem clears stale active_chief pointers
            state, _ = lr.emergency_stop(state, reason="急停测试")
            self.assertEqual(state["active_chief_agent_id"], "")
            state = lr.resume_ecosystem(state)
            self.assertEqual(state["active_chief_agent_id"], "")

            # 4. handoff_auditor null-safe handling (no AttributeError on JSON None fields!)
            import handoff_auditor as ha
            from models import AgentInstance, AgentStatus, HandoffPackage, LifeSummary
            null_pkg = HandoffPackage(
                revision=1,
                verified_facts=[{"claim": None, "evidence": None, "protocol": None}],  # type: ignore[list-item]
                disputed_or_unverified=[{"item": None, "risk": None, "evidence": None}],  # type: ignore[list-item]
                open_hypotheses=[{"hypothesis": None, "falsification_plan": None}],  # type: ignore[list-item]
                known_pitfalls_and_failures=[{"pitfall": None, "evidence": None, "prohibition": None}],  # type: ignore[list-item]
                exact_resume_breakpoint={"current_state": None, "first_atomic_action": None, "precheck_gate": None, "blockers": None},  # type: ignore[dict-item]
                redline_checklist=[{"redline": None, "status": None}],  # type: ignore[list-item]
                inter_agent_commitments=[{"peer": None, "item": None, "status": None}],  # type: ignore[list-item]
                unresolved_blockers=[],
                life_trajectory_snapshot=[],
                life_summary=LifeSummary([], [], [], [], 70.0, 0, 0),
            )
            res_null = ha.audit_handoff_package(
                null_pkg,
                outgoing=AgentInstance("A1", "chief_director", "主管", 1, AgentStatus.HANDOFF_AUDITING, 90000),
                auditor=AgentInstance("A2", "handoff_auditor", "审稿", 1, AgentStatus.ACTIVE, 1000),
            )
            self.assertEqual(res_null.verdict.value, "REJECT")

            # 5. paper_fetcher rejects arXiv <title>Error</title> entries
            err_xml = (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/api/errors</id><title>Error</title></entry></feed>'
            )
            class _FakeErr(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self, *args): self.close()
            with mock.patch("urllib.request.urlopen", return_value=_FakeErr(err_xml)):
                with self.assertRaises(ValueError) as ctx_err:
                    pf.fetch_paper_from_arxiv(arxiv_id="2509.99999", vault_dir=td, fetched_by="test", download_pdf=False)
                self.assertIn("PAPER_NOT_FOUND_ON_ARXIV", str(ctx_err.exception))

    def test_v12_4_adversarial_deadlock_iteration_bleed_replay_and_edge_cases(self) -> None:
        """Adversarial regression suite for all 10 v12.4 fixes."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(router_conversation_id="router-adv", artifact_dir=td)
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-c1")
            lr.upsert_agent(state, agent_id="AGT-HO-1", role_id="handoff_auditor", conversation_id="cid-ho1")
            lr.upsert_agent(state, agent_id="AGT-ARCH-1", role_id="archivist_scribe", conversation_id="cid-ar1")
            state, _ = lr.advance_stage(state, "SURVEY")

            # 1. Retroactive handoff audit breaks the retired>=70% replacement deadlock AND prevents replaying consumed handoff in upsert_agent!
            lr.upsert_agent(state, agent_id="AGT-BASE-1", role_id="baseline_inspector", conversation_id="cid-b1")
            next(a for a in state["agents"] if a["agent_id"] == "AGT-BASE-1")["context_pct"] = 100.0
            real_ls = _good_handoff_pkg()["life_summary"]
            with self.assertRaises(PermissionError) as ctx_v133:
                lr.retire_completed_agent(state, agent_id="AGT-BASE-1", life_summary=real_ls, archivist_agent_id="AGT-ARCH-1")
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED", str(ctx_v133.exception))
            # Simulate pre-v13.3 legacy archived >=70% record to verify retroactive deadlock breaker remains intact
            next(a for a in state["agents"] if a["agent_id"] == "AGT-BASE-1")["context_pct"] = 65.0
            state, _ = lr.retire_completed_agent(state, agent_id="AGT-BASE-1", life_summary=real_ls, archivist_agent_id="AGT-ARCH-1", require_external_approval=False)
            next(a for a in state["archived_agents"] if a["agent_id"] == "AGT-BASE-1")["context_pct"] = 100.0

            # Without retroactive handoff, spawning replacement is blocked
            with self.assertRaises(PermissionError):
                lr.upsert_agent(state, agent_id="AGT-BASE-2", role_id="baseline_inspector", generation=1, conversation_id="cid-b2")

            # Retroactive audit on archived AGT-BASE-1 MUST succeed (no deadlock!)
            retro_res = lr.audit_runtime_handoff(
                state, handoff_id="HO-RETRO-B1", outgoing_agent_id="AGT-BASE-1", incoming_label="纠察员 Gen-2",
                auditor_agent_id="AGT-HO-1", pkg_dict=_good_handoff_pkg(), review_round=1,
            )
            self.assertEqual(retro_res["verdict"], "PASS")
            self.assertTrue(state["handoffs"][0]["retroactive_from_vault"])

            # Now spawning Gen-2 with HO-RETRO-B1 succeeds AND immediately consumes HO-RETRO-B1!
            lr.upsert_agent(state, agent_id="AGT-BASE-2", role_id="baseline_inspector", generation=2, conversation_id="cid-b2", handoff_id="HO-RETRO-B1")
            # Replaying consumed HO-RETRO-B1 to mint a fake Gen-3 directly in upsert_agent MUST fail!
            with self.assertRaises(PermissionError) as ctx_rep2:
                lr.upsert_agent(state, agent_id="AGT-BASE-3", role_id="baseline_inspector", generation=3, conversation_id="cid-b3", handoff_id="HO-RETRO-B1")
            self.assertIn("HANDOFF_ALREADY_CONSUMED", str(ctx_rep2.exception))

            # 2. Duplicate audit_id blocked; multi-iteration audit isolation prevents Iter#1 PASS from passing Iter#2!
            lr.register_audit(
                state, audit_id="AUD-S1-PASS", auditor_agent_id="AGT-BASE-2", target_subject="S1",
                audit_type="BASELINE_INSPECTION", verdict="PASS", summary="ok",
            )
            with self.assertRaises(ValueError) as ctx_dup:
                lr.register_audit(
                    state, audit_id="AUD-S1-PASS", auditor_agent_id="AGT-BASE-2", target_subject="S1",
                    audit_type="BASELINE_INSPECTION", verdict="PASS", summary="dup",
                )
            self.assertIn("DUPLICATE_AUDIT_ID", str(ctx_dup.exception))

            state, _ = lr.advance_stage(state, "IDEA_DESIGN", require_external_expert_approval=False)
            lr.upsert_agent(state, agent_id="AGT-RT-1", role_id="idea_redteam_reviewer", conversation_id="cid-rt1")
            lr.register_audit(
                state, audit_id="AUD-S2-ITER1-PASS", auditor_agent_id="AGT-RT-1", target_subject="IDEA-01",
                audit_type="IDEA_REDTEAM_AUDIT", verdict="PASS", summary="Iter1 pass",
            )
            state, _ = lr.advance_stage(state, "EXP_PLAN", require_external_expert_approval=False)
            # Simulate Iter#1 unresolved VETO in Stage 3, then rewind Stage 3 -> Stage 2 (entering Iteration #2!)
            lr.upsert_agent(state, agent_id="AGT-FA-1", role_id="plan_fairness_auditor", conversation_id="cid-fa1")
            lr.register_audit(
                state, audit_id="AUD-S3-ITER1-VETO", auditor_agent_id="AGT-FA-1", target_subject="PLAN-01",
                audit_type="PLAN_FAIRNESS_AUDIT", verdict="VETO_BLOCKER", summary="Hardware infeasible",
            )
            state, _ = lr.rewind_stage(
                state, "IDEA_DESIGN", reason="阶段3硬件物理不可行，斩杀 IDEA-01",
                killed_idea={
                    "idea_id": "IDEA-01", "codename": "BadIdea",
                    "triggered_kill_criteria": ["K_HW"], "empirical_metrics_summary": "VRAM 95GB > 48GB",
                    "root_cause_analysis": "状态内存超限", "do_not_repeat_lessons": ["单卡必须 <= 40GB"],
                },
            )
            self.assertEqual(state["research_iteration"], 2)
            # Iteration #2 Stage 2 MUST NOT ride on Iteration #1's AUD-S2-ITER1-PASS!
            with self.assertRaises(RuntimeError) as ctx_iter2:
                lr.advance_stage(state, "EXP_PLAN")
            self.assertIn("STAGE_EXIT_AUDIT_PASS_REQUIRED", str(ctx_iter2.exception))

            # Once Iteration #2 gets its own Stage 2 PASS, advancing to Stage 3 succeeds, and Iter#1's dead Stage 3 VETO does NOT block Iter#2!
            lr.upsert_agent(state, agent_id="AGT-RT-2", role_id="idea_redteam_reviewer", conversation_id="cid-rt2")
            lr.register_audit(
                state, audit_id="AUD-S2-ITER2-PASS", auditor_agent_id="AGT-RT-2", target_subject="IDEA-02",
                audit_type="IDEA_REDTEAM_AUDIT", verdict="PASS", summary="Iter2 pass",
            )
            state, _ = lr.advance_stage(state, "EXP_PLAN", require_external_expert_approval=False)
            self.assertEqual(lr.get_unresolved_stage_vetoes(state, "EXP_PLAN"), [])

            # 3. Non-contiguous checkpoint seq=22 -> next must be CP-023 (not CP-002!)
            state["checkpoints"] = [{"checkpoint_id": "CP-022", "seq": 22, "label": "mig", "file": "x"}]
            cp_next = lr.create_checkpoint(state, label="after mig")
            self.assertEqual(cp_next["checkpoint_id"], "CP-023")

            # 4. paper_fetcher: affirmative accept with "unpublished preprint" MUST classify as ACCEPTED, and leading-whitespace PDF saves as .pdf!
            acc_ok = pf.infer_acceptance_from_arxiv(comment="Accepted at NeurIPS 2025; supersedes earlier unpublished preprint")
            self.assertEqual(acc_ok["acceptance_status"], "ACCEPTED")
            self.assertIn("NeurIPS 2025", acc_ok["accepted_venue"])
            p_ws = pf.archive_verified_paper_local(
                vault_dir=td, arxiv_id="2612.88888v2", title="WS PDF", authors=["A"], venue_year="NeurIPS 2025",
                abstract_excerpt="x", extracted_metrics=["m"], key_hyperparams=["h"], fetched_by="test",
                raw_content=b"\n%PDF-1.5\n" + b"0" * 1024, acceptance_status="ACCEPTED", accepted_venue="NeurIPS 2025",
            )
            self.assertTrue(p_ws.local_path.endswith("arxiv_2612.88888.pdf"))
            self.assertEqual(p_ws.arxiv_id, "2612.88888")

            # 5. handoff_auditor rejects empty claim="" in G1, [""] in G10, and survives None/dict inside lists without TypeError!
            import handoff_auditor as ha
            from models import AgentInstance, AgentStatus, HandoffPackage, LifeSummary, LifeTrajectoryEvent
            sneaky_pkg = HandoffPackage(
                revision=1,
                verified_facts=[{"claim": "   ", "evidence": "CP-001", "protocol": "seed=42"}],
                disputed_or_unverified=[{"item": "", "risk": "r", "evidence": "CP-001"}],
                open_hypotheses=[{"hypothesis": ""}],
                known_pitfalls_and_failures=[{"pitfall": "p", "evidence": "CP-001", "prohibition": "no"}],
                exact_resume_breakpoint={"current_state": None, "first_atomic_action": "a" * 12, "precheck_gate": "b" * 12, "blockers": "c" * 12},  # type: ignore[dict-item]
                redline_checklist=[{"redline": "r1", "status": "OK"}, {"redline": "r2", "status": "OK"}, {"redline": "r3", "status": "OK"}],
                inter_agent_commitments=[{"peer": "p", "item": "i", "status": "s"}],
                unresolved_blockers=[None, {"nested": "b"}],  # type: ignore[list-item]
                life_trajectory_snapshot=[LifeTrajectoryEvent("2026-12-19", "P", "S", None, 10.0)],  # type: ignore[arg-type]
                life_summary=LifeSummary(["  "], [], [""], ["", "  "], 70.0, 1, 0),
            )
            res_sneaky = ha.audit_handoff_package(
                sneaky_pkg,
                outgoing=AgentInstance("A1", "chief_director", "主管", 1, AgentStatus.HANDOFF_AUDITING, 90000),
                auditor=AgentInstance("A2", "handoff_auditor", "审稿", 1, AgentStatus.ACTIVE, 1000),
            )
            self.assertEqual(res_sneaky.verdict.value, "REJECT")
            g_map = {g.gate_id: g for g in res_sneaky.gate_scores}
            self.assertFalse(g_map["G1"].passed)
            self.assertFalse(g_map["G4"].passed)
            self.assertFalse(g_map["G9"].passed)
            self.assertFalse(g_map["G10"].passed)

            # 6. Dashboard UI checks: IME isComposing, clipVisual, rose CIRCUIT_BREAKER_ALERT, standby chief label when gen=0
            idle_st = lr.create_empty_state(router_conversation_id="r0", artifact_dir=td)
            html_idle = pathlib.Path(lr.render_dashboard(idle_st)).read_text(encoding="utf-8")
            self.assertIn("isComposing", html_idle)
            self.assertIn("clipVisual", html_idle)
            self.assertIn("CIRCUIT_BREAKER_ALERT", html_idle)
            self.assertIn("主管待命", html_idle)

    def test_skill_md_sha256_manifest_parity(self) -> None:
        """Ensure all 10 core files match exact byte sizes and SHA-256 prefixes declared in SKILL.md."""
        skill_md = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
        rows = re.findall(r"\|\s*`([^`]+)`\s*\|[^|]+\|\s*(\d+)\s*\|\s*`([0-9a-f]{12})`\s*\|", skill_md)
        self.assertEqual(len(rows), 10, f"Expected 10 core asset rows in SKILL.md, got {len(rows)}")
        for rel, size_str, expected_sha in rows:
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing core file: {rel}")
            raw = p.read_bytes()
            self.assertEqual(len(raw), int(size_str), f"Byte size mismatch for {rel}: actual={len(raw)} vs SKILL.md={size_str}")
            actual_sha = hashlib.sha256(raw).hexdigest()[:12]
            self.assertEqual(actual_sha, expected_sha, f"SHA-256 mismatch for {rel}: actual={actual_sha} vs SKILL.md={expected_sha}")

    def test_v12_5_zero_bypass_security_locks_chronological_veto_stage4_stage5_paper_and_sync(self) -> None:
        """Full v12.5 red-team regression: auditor RBAC, chronological veto, Stage 4 dual/per-exp/all-killed, Stage 5 dual-gate, cid isolation, anti-fake-rotation, frozen parity, null iter, register_paper, sync manifest."""
        import copy
        import importlib.util
        import shutil

        with tempfile.TemporaryDirectory() as td:
            tmp_dir = pathlib.Path(td)
            lr.set_base_dir(tmp_dir)
            st = lr.create_empty_state(
                project_name="v12.5 零绕过攻防验证",
                router_conversation_id="conv-router-v125",
                artifact_dir=str(tmp_dir),
            )
            # 1. conversation_id isolation: router cid & duplicate active cid blocked
            with self.assertRaises(ValueError) as ctx_r:
                lr.upsert_agent(st, agent_id="AGT-CHIEF-BAD", role_id="chief_director", conversation_id="conv-router-v125")
            self.assertIn("ROUTER_CONVERSATION_ISOLATION_VIOLATION", str(ctx_r.exception))

            lr.upsert_agent(st, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="conv-chief-1")
            with self.assertRaises(ValueError) as ctx_d:
                lr.upsert_agent(st, agent_id="AGT-ARCH-DUP", role_id="archivist_scribe", conversation_id="conv-chief-1")
            self.assertIn("DUPLICATE_CONVERSATION_ID_VIOLATION", str(ctx_d.exception))

            # 2. register_paper grounding + deduplication
            pdf_path = tmp_dir / "papers" / "2501.00099.pdf"
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            pdf_bytes = b"%PDF-1.7\n1 0 obj << /Title (v12.5 Paper) >> endobj\n"
            pdf_path.write_bytes(pdf_bytes)
            pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()

            with self.assertRaises(ValueError) as ctx_pf:
                lr.register_paper(
                    st,
                    {
                        "paper_id": "P-BAD",
                        "arxiv_id": "2501.00099",
                        "title": "Fake Paper",
                        "local_path": str(pdf_path),
                        "sha256": "0" * 64,
                        "size_bytes": len(pdf_bytes),
                        "fetch_status": "VERIFIED_LOCAL",
                        "acceptance_status": "ACCEPTED",
                        "accepted_venue": "ICML 2025",
                    },
                )
            self.assertIn("PAPER_GROUNDING_FAILED", str(ctx_pf.exception))

            lr.register_paper(
                st,
                {
                    "paper_id": "P-01",
                    "arxiv_id": "2501.00099v1",
                    "title": "Grounded Paper v1",
                    "authors": ["Alice", "Bob"],
                    "local_path": str(pdf_path),
                    "sha256": pdf_sha,
                    "size_bytes": len(pdf_bytes),
                    "fetch_status": "VERIFIED_LOCAL",
                    "acceptance_status": "ACCEPTED",
                    "accepted_venue": "ICML 2025",
                    "acceptance_evidence": "arXiv comment: Accepted to ICML 2025",
                },
            )
            lr.register_paper(
                st,
                {
                    "paper_id": "P-01",
                    "arxiv_id": "2501.00099v2",
                    "title": "Grounded Paper v2",
                    "authors": ["Alice", "Bob"],
                    "local_path": str(pdf_path),
                    "sha256": pdf_sha,
                    "size_bytes": len(pdf_bytes),
                    "fetch_status": "VERIFIED_LOCAL",
                    "acceptance_status": "ACCEPTED",
                    "accepted_venue": "ICML 2025",
                    "acceptance_evidence": "arXiv comment: Accepted to ICML 2025",
                },
            )
            self.assertEqual(len(st["papers"]), 1)
            self.assertEqual(st["papers"][0]["title"], "Grounded Paper v2")

            # 3. Advance IDLE -> SURVEY -> IDEA_DESIGN -> test non-auditor forged PASS, invalid verdict, and chronological PASS->VETO!
            st, _ = lr.advance_stage(st, "SURVEY")
            lr.upsert_agent(st, agent_id="AGT-BASE-1", role_id="baseline_inspector", conversation_id="conv-base-1")
            lr.register_audit(
                st,
                audit_id="AUD-S1-PASS",
                auditor_agent_id="AGT-BASE-1",
                target_subject="Survey",
                audit_type="PAPER_GROUNDING",
                verdict="PASS",
                summary="Survey verified",
            )
            st, _ = lr.advance_stage(st, "IDEA_DESIGN", require_external_expert_approval=False)
            lr.upsert_agent(st, agent_id="AGT-TH-1", role_id="theory_architect", conversation_id="conv-th-1")
            lr.upsert_agent(st, agent_id="AGT-RT-1", role_id="idea_redteam_reviewer", conversation_id="conv-rt-1")

            # Author forging PASS blocked
            with self.assertRaises(PermissionError) as ctx_rbac:
                lr.register_audit(
                    st,
                    audit_id="AUD-S2-FAKE",
                    auditor_agent_id="AGT-TH-1",
                    target_subject="My own idea",
                    audit_type="IDEA_REDTEAM",
                    verdict="PASS",
                    summary="Self-forged pass",
                )
            self.assertIn("AUDITOR_ROLE_REQUIRED_FOR_STAGE", str(ctx_rbac.exception))

            # Arbitrary verdict blocked
            with self.assertRaises(ValueError) as ctx_v:
                lr.register_audit(
                    st,
                    audit_id="AUD-S2-BAD-V",
                    auditor_agent_id="AGT-RT-1",
                    target_subject="Idea",
                    audit_type="IDEA_REDTEAM",
                    verdict="LOOKS_OK",
                    summary="Invalid verdict",
                )
            self.assertIn("INVALID_AUDIT_VERDICT", str(ctx_v.exception))

            # Chronological PASS -> newer VETO_BLOCKER MUST NOT be swallowed by older PASS!
            lr.register_audit(
                st,
                audit_id="AUD-S2-P1",
                auditor_agent_id="AGT-RT-1",
                target_subject="Idea-A",
                audit_type="IDEA_REDTEAM",
                verdict="PASS",
                summary="Initial pass",
            )
            lr.register_audit(
                st,
                audit_id="AUD-S2-V2",
                auditor_agent_id="AGT-RT-1",
                target_subject="Idea-A",
                audit_type="IDEA_REDTEAM",
                verdict="VETO_BLOCKER",
                summary="Found counterexample later!",
            )
            # Also inject JSON null iteration / seq to confirm null-safety
            st["audits"].append({"audit_id": "AUD-LEGACY-NULL", "stage": "SURVEY", "iteration": None, "verdict": "PASS"})
            st["checkpoints"].append({"seq": None, "checkpoint_id": "CP-NULL"})
            unresolved_s2 = lr.get_unresolved_stage_vetoes(st, "IDEA_DESIGN")
            self.assertEqual([a["audit_id"] for a in unresolved_s2], ["AUD-S2-V2"])
            with self.assertRaises(RuntimeError) as ctx_s2b:
                lr.advance_stage(st, "EXP_PLAN")
            self.assertIn("STAGE_AUDIT_VETO_UNRESOLVED", str(ctx_s2b.exception))

            # Newer PASS supersedes AUD-S2-V2
            lr.register_audit(
                st,
                audit_id="AUD-S2-P3",
                auditor_agent_id="AGT-RT-1",
                target_subject="Idea-A",
                audit_type="IDEA_REDTEAM",
                verdict="PASS",
                summary="Counterexample fixed",
            )
            st, _ = lr.advance_stage(st, "EXP_PLAN", require_external_expert_approval=False)

            # 4. Stage 3 -> Stage 4 dual-audit & per-experiment isolation & partial-kill & all-killed
            lr.upsert_agent(st, agent_id="AGT-FA-1", role_id="plan_fairness_auditor", conversation_id="conv-fa-1")
            lr.register_audit(
                st,
                audit_id="AUD-S3-PASS",
                auditor_agent_id="AGT-FA-1",
                target_subject="Exp Plan",
                audit_type="PLAN_FAIRNESS",
                verdict="PASS",
                summary="Fair plan",
            )
            st, _ = lr.advance_stage(st, "CODE_IMPL", require_external_expert_approval=False)
            lr.register_experiment(st, exp_id="EXP-1", name="Branch 1", idea_id="IDEA-1")
            lr.register_experiment(st, exp_id="EXP-2", name="Branch 2", idea_id="IDEA-2")
            lr.upsert_agent(st, agent_id="AGT-CA-1", role_id="code_auditor", experiment_id="EXP-1", conversation_id="conv-ca-1")
            lr.upsert_agent(st, agent_id="AGT-CA-2", role_id="code_auditor", experiment_id="EXP-2", conversation_id="conv-ca-2")

            # EXP-1 VETO + EXP-2 code PASS must NOT clear EXP-1 VETO!
            lr.register_audit(
                st,
                audit_id="AUD-E1-CODE-VETO",
                auditor_agent_id="AGT-CA-1",
                target_subject="EXP-1 code",
                audit_type="CODE_AUDIT",
                verdict="VETO_BLOCKER",
                summary="Leakage in EXP-1",
            )
            lr.register_audit(
                st,
                audit_id="AUD-E2-CODE-PASS",
                auditor_agent_id="AGT-CA-2",
                target_subject="EXP-2 code",
                audit_type="CODE_AUDIT",
                verdict="PASS",
                summary="EXP-2 code clean",
            )
            self.assertEqual([a["audit_id"] for a in lr.get_unresolved_stage_vetoes(st, "CODE_IMPL")], ["AUD-E1-CODE-VETO"])

            # Partial branch stop-loss kills EXP-1; its old VETO must no longer deadlock EXP-2!
            st, _ = lr.kill_experiment(st, "EXP-1", reason="Triggered K1", triggered_by="Chief")
            self.assertEqual(lr.get_unresolved_stage_vetoes(st, "CODE_IMPL"), [])

            # Test all-killed branch: if EXP-2 is also killed, advancing empty-handed to Stage 5 MUST fail!
            st_all_killed = copy.deepcopy(st)
            st_all_killed, _ = lr.kill_experiment(st_all_killed, "EXP-2", reason="Triggered K2", triggered_by="Chief")
            with self.assertRaises(RuntimeError) as ctx_none:
                lr.advance_stage(st_all_killed, "PERF_OPT", require_external_expert_approval=False)
            self.assertIn("STAGE4_NO_SURVIVING_EXPERIMENTS", str(ctx_none.exception))

            # Advance CODE_IMPL -> PERF_OPT -> EXP_EXECUTION -> VERIFY_CONCLUDE!
            st, _ = lr.advance_stage(st, "PERF_OPT", require_external_expert_approval=False)
            lr.upsert_agent(st, agent_id="AGT-PA-2", role_id="perf_equiv_auditor", experiment_id="EXP-2", conversation_id="conv-pa-2")
            lr.register_audit(
                st,
                audit_id="AUD-E2-PERF-PASS",
                auditor_agent_id="AGT-PA-2",
                target_subject="EXP-2 kernels",
                audit_type="PERF_EQUIV_AUDIT",
                verdict="PASS",
                summary="EXP-2 kernels numerically equivalent and Roofline saturated",
            )
            st, _ = lr.advance_stage(st, "EXP_EXECUTION", require_external_expert_approval=False)
            lr.upsert_agent(st, agent_id="AGT-EA-2", role_id="experiment_auditor", experiment_id="EXP-2", conversation_id="conv-ea-2")
            lr.register_audit(
                st,
                audit_id="AUD-E2-EXP-PASS",
                auditor_agent_id="AGT-EA-2",
                target_subject="EXP-2 metrics",
                audit_type="EXPERIMENT_AUDIT",
                verdict="PASS",
                summary="EXP-2 statistically fair and beating baseline",
            )
            st, _ = lr.advance_stage(st, "VERIFY_CONCLUDE", require_external_expert_approval=False)

            # 5. Stage 5 Gate 1 (RESULT_VERIFICATION) lock, revocation, and Gate 2 conclude_research()
            lr.upsert_agent(st, agent_id="AGT-RV-1", role_id="result_verifier", conversation_id="conv-rv-1")
            lr.upsert_agent(st, agent_id="AGT-PW-1", role_id="paper_writer", conversation_id="conv-pw-1")
            with self.assertRaises(RuntimeError) as ctx_g1:
                lr.record_dispatch_started(
                    st,
                    agent_id="AGT-PW-1",
                    title="Write paper too early",
                    input_from="Chief",
                    input_prompt="Draft paper before verification",
                )
            self.assertIn("STAGE5_VERIFIER_GATE1_REQUIRED", str(ctx_g1.exception))

            lr.register_audit(
                st,
                audit_id="AUD-S5-G1-PASS1",
                auditor_agent_id="AGT-RV-1",
                target_subject="Raw logs",
                audit_type="RESULT_VERIFICATION",
                verdict="PASS",
                summary="Gate 1 passed",
            )
            lr.record_dispatch_started(
                st,
                agent_id="AGT-PW-1",
                title="Draft paper after Gate 1",
                input_from="Chief",
                input_prompt="Draft manuscript from verified logs",
            )
            # Gate 1 revoked by newer VETO -> paper_writer locked again!
            lr.register_audit(
                st,
                audit_id="AUD-S5-G1-VETO2",
                auditor_agent_id="AGT-RV-1",
                target_subject="Raw logs",
                audit_type="RESULT_VERIFICATION",
                verdict="VETO_BLOCKER",
                summary="Seed-3 outlier discovered",
            )
            with self.assertRaises(RuntimeError) as ctx_g1_rev:
                lr.record_dispatch_started(
                    st,
                    agent_id="AGT-PW-1",
                    title="Keep writing after revoke",
                    input_from="Chief",
                    input_prompt="Continue writing",
                )
            self.assertIn("STAGE5_VERIFIER_GATE1_REQUIRED", str(ctx_g1_rev.exception))

            # Re-pass Gate 1 -> conclude_research still blocked without Gate 2 FINAL_MANUSCRIPT_AUDIT
            lr.register_audit(
                st,
                audit_id="AUD-S5-G1-PASS3",
                auditor_agent_id="AGT-RV-1",
                target_subject="Raw logs",
                audit_type="RESULT_VERIFICATION",
                verdict="PASS",
                summary="Seed-3 verified",
            )
            with self.assertRaises(RuntimeError) as ctx_g2:
                lr.conclude_research(st, summary="Attempt early conclude")
            self.assertIn("STAGE5_DUAL_GATE_INCOMPLETE", str(ctx_g2.exception))

            lr.register_audit(
                st,
                audit_id="AUD-S5-G2-PASS",
                auditor_agent_id="AGT-RV-1",
                target_subject="Final manuscript",
                audit_type="FINAL_MANUSCRIPT_AUDIT",
                verdict="PASS",
                summary="Manuscript numbers match raw logs 100%",
            )
            lr.conclude_research(st, summary="All Stage 5 dual gates passed", final_deliverables=["paper.pdf"], require_external_expert_approval=False)
            self.assertEqual(st["stage_gate"]["status"], "CONCLUDED")

            # 6. Anti-fake-rotation & atomicity: complete_agent_rotation reusing old_cid fails WITHOUT corrupting state["agents"]
            lr.upsert_agent(st, agent_id="AGT-HO-1", role_id="handoff_auditor", conversation_id="conv-ho-1")
            st["agents"][0]["context_pct"] = 72.0
            good_pkg = _good_handoff_pkg()
            ho_res = lr.audit_runtime_handoff(
                st,
                handoff_id="HO-CHIEF-V125",
                outgoing_agent_id="AGT-CHIEF-1",
                incoming_label="Chief Gen-2",
                auditor_agent_id="AGT-HO-1",
                pkg_dict=good_pkg,
                auto_inject_blockers=False,
            )
            self.assertEqual(ho_res["verdict"], "PASS")
            with self.assertRaises(ValueError) as ctx_fake_rot:
                lr.complete_agent_rotation(
                    st,
                    handoff_id="HO-CHIEF-V125",
                    outgoing_agent_id="AGT-CHIEF-1",
                    incoming_agent_id="AGT-CHIEF-2",
                    incoming_conversation_id="conv-chief-1",  # Reusing old cid!
                    life_summary=good_pkg["life_summary"],
                )
            self.assertIn("ROTATION_REUSED_OLD_CONVERSATION_ID", str(ctx_fake_rot.exception))
            # Atomicity check: AGT-CHIEF-1 MUST still be intact in state["agents"]!
            self.assertTrue(any(a["agent_id"] == "AGT-CHIEF-1" for a in st["agents"]))

            # 7. Global frozen parity + dead-agent dispatch lock
            st, _ = lr.emergency_stop(st, reason="Red-team freeze test")
            with self.assertRaises(RuntimeError) as ctx_fr1:
                lr.rewind_stage(st, "IDEA_DESIGN", reason="test", rewind_kind="SCOPE_RESET", unfreeze=False)
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_fr1.exception))
            with self.assertRaises(RuntimeError) as ctx_fr2:
                lr.audit_runtime_handoff(
                    st,
                    handoff_id="HO-FRZ",
                    outgoing_agent_id="AGT-CHIEF-1",
                    incoming_label="Gen-2",
                    auditor_agent_id="AGT-HO-1",
                    pkg_dict=good_pkg,
                )
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_fr2.exception))
            with self.assertRaises(RuntimeError) as ctx_fr3:
                lr.register_paper(st, st["papers"][0])
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_fr3.exception))
            with self.assertRaises(RuntimeError) as ctx_fr4:
                lr.conclude_research(st, summary="Frozen conclude")
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_fr4.exception))

            # Unfreeze flag ONLY (without archiving killed agents) -> dispatching to FROZEN_KILLED agent MUST fail!
            st_unfrozen = copy.deepcopy(st)
            st_unfrozen["global_frozen"] = False
            with self.assertRaises(RuntimeError) as ctx_dead:
                lr.record_dispatch_started(
                    st_unfrozen,
                    agent_id="AGT-RV-1",
                    title="Revive dead agent",
                    input_from="Chief",
                    input_prompt="Wake up",
                )
            self.assertIn("AGENT_INACTIVE_OR_KILLED", str(ctx_dead.exception))

            # rewind_stage(..., unfreeze=True) succeeds cleanly even from frozen state
            st, _ = lr.rewind_stage(st, "IDEA_DESIGN", reason="Clean scope reset", rewind_kind="SCOPE_RESET", unfreeze=True)
            self.assertFalse(st["global_frozen"])
            self.assertEqual(st["research_stage"], "IDEA_DESIGN")

            # 8. sync_to_workspace.py manifest verifier
            spec = importlib.util.spec_from_file_location("sync_to_workspace", REPO_ROOT / "scripts" / "sync_to_workspace.py")
            sync_mod = importlib.util.module_from_spec(spec)
            assert spec and spec.loader
            spec.loader.exec_module(sync_mod)
            sync_mod.verify_source_against_skill_md(REPO_ROOT)

            tampered = tmp_dir / "tampered_repo"
            tampered.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / "SKILL.md", tampered / "SKILL.md")
            for rel in sync_mod.CORE_FILES:
                dst = tampered / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / rel, dst)
            (tampered / "models.py").write_bytes(b"# tampered\n")
            with self.assertRaises(RuntimeError) as ctx_mm:
                sync_mod.verify_source_against_skill_md(tampered)
            self.assertIn("SKILL_MANIFEST_MISMATCH", str(ctx_mm.exception))

    def test_v12_6_deep_redteam_audit_fixes(self) -> None:
        """Regression suite for all 18 v12.6 deep audit bugs across paper_fetcher, handoff_auditor, live_runtime, and JS."""
        import copy
        import handoff_auditor as ha
        from models import AgentInstance, AgentStatus, AgentTask, HandoffPackage, LifeSummary, LifeTrajectoryEvent

        # 1. paper_fetcher: negated acceptance, withdrawn after accept, submission, accepted for review, Error entry filter
        for cmt in (
            "Has not been accepted at ICML 2025",
            "Not yet accepted to ICLR 2026",
            "Accepted at NeurIPS 2025; later withdrawn by authors",
            "Previously rejected from NeurIPS 2025, not yet accepted at ICLR 2026",
            "Was not published in NeurIPS 2025",
            "Not camera-ready",
        ):
            self.assertEqual(pf.infer_acceptance_from_arxiv(comment=cmt)["acceptance_status"], "PREPRINT_UNREVIEWED", cmt)
        for cmt in (
            "ICLR 2026 submission",
            "NeurIPS 2025 submission, 22 pages",
            "Accepted for review at ICML 2026",
        ):
            self.assertEqual(pf.infer_acceptance_from_arxiv(comment=cmt)["acceptance_status"], "UNDER_REVIEW", cmt)
        # Ensure genuine acceptance with unrelated "unpublished preprint" still passes as ACCEPTED
        self.assertEqual(
            pf.infer_acceptance_from_arxiv(comment="Accepted at NeurIPS 2025; supersedes earlier unpublished preprint")["acceptance_status"],
            "ACCEPTED",
        )
        err_xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">'
            b'<entry><id>http://arxiv.org/api/errors#incorrect_id_format_for_9999.99999</id>'
            b'<title>Error</title><summary>incorrect id format</summary></entry></feed>'
        )
        self.assertEqual(pf.parse_arxiv_atom_entries(err_xml), [])

        # 2. handoff_auditor: G8 word-boundary ("case study", "stdlib", "runtime estimate") & G6 exact ID boundary ("AUD-1" vs "AUD-10")
        out = AgentInstance(
            "AGT-OUT", "chief_director", "科研主管", 1, AgentStatus.HANDOFF_AUDITING, 90000,
            tasks=[AgentTask("TASK-1", "t1", "d1", "u", "AGT-OUT", status="IN_PROGRESS")],
        )
        aud = AgentInstance("AGT-AUD", "handoff_auditor", "工作交接审核员", 1, AgentStatus.ACTIVE, 1000)
        pkg = HandoffPackage(
            revision=1,
            verified_facts=[{"claim": "Checked output", "evidence": "report.md", "protocol": "case study runtime estimate stdlib"}],
            disputed_or_unverified=[{"item": "risk", "risk": "r", "evidence": "AUD-10"}],
            open_hypotheses=[{"hypothesis": "h", "falsification_plan": "f"}],
            known_pitfalls_and_failures=[{"pitfall": "p", "evidence": "log.txt", "prohibition": "no"}],
            exact_resume_breakpoint={
                "current_state": "Working on TASK-10 and AUD-10 right now",
                "first_atomic_action": "Continue executing step 2 carefully",
                "precheck_gate": "Verify sha256 checksum on disk",
                "blockers": "Tracking AUD-10 blocker closely",
            },
            redline_checklist=[{"redline": "r1", "status": "ok"}, {"redline": "r2", "status": "ok"}, {"redline": "r3", "status": "ok"}],
            inter_agent_commitments=[{"peer": "p1", "direction": "out", "item": "i1", "status": "open"}],
            unresolved_blockers=["AUD-10"],
            life_trajectory_snapshot=[
                LifeTrajectoryEvent("2026-01-01", "P1", "s1", "detail one long enough", 10.0),
                LifeTrajectoryEvent("2026-01-02", "P2", "s2", "detail two long enough", 30.0),
                LifeTrajectoryEvent("2026-01-03", "P3", "s3", "detail three long enough", 70.0),
            ],
            life_summary=LifeSummary(["c1"], ["d1"], ["m1"], ["a1", "a2"], 70.0, 1, 1),
        )
        res = ha.audit_handoff_package(pkg, out, aud, expected_unresolved_blockers=["AUD-1"])
        self.assertEqual(res.verdict.value, "REJECT")
        g_map = {g.gate_id: g for g in res.gate_scores}
        self.assertFalse(g_map["G6"].passed)
        self.assertIn("AUD-1", g_map["G6"].findings)
        self.assertIn("TASK-1", g_map["G6"].findings)
        self.assertFalse(g_map["G8"].passed)

        # 3. live_runtime full adversarial battery
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = pathlib.Path(td)
            lr.set_base_dir(tmp_dir)
            st = lr.create_empty_state(router_conversation_id="r-v126", artifact_dir=str(tmp_dir))
            lr.upsert_agent(st, agent_id="C1", role_id="chief_director", conversation_id="c-1")
            lr.upsert_agent(st, agent_id="HO1", role_id="handoff_auditor", conversation_id="ho-1")

            # Existing agent immutability: role change & cid swap blocked
            with self.assertRaises(ValueError) as ctx_role:
                lr.upsert_agent(st, agent_id="C1", role_id="handoff_auditor", allow_legacy_update=True)
            self.assertIn("AGENT_ROLE_IMMUTABLE", str(ctx_role.exception))
            with self.assertRaises(ValueError) as ctx_cid:
                lr.upsert_agent(st, agent_id="C1", role_id="chief_director", conversation_id="c-spoofed")
            self.assertIn("CONVERSATION_ID_IMMUTABLE_USE_ROTATION", str(ctx_cid.exception))

            st, _ = lr.advance_stage(st, "SURVEY")
            lr.upsert_agent(st, agent_id="B1", role_id="baseline_inspector", conversation_id="b-1")
            lr.register_audit(st, audit_id="AUD-S1-VETO", auditor_agent_id="B1", target_subject="survey", audit_type="BASELINE_INSPECTION", verdict="VETO_BLOCKER", summary="missing PDF")
            # Subagent cannot issue SUPREME_OVERRIDE
            with self.assertRaises(ValueError) as ctx_sup:
                lr.register_audit(st, audit_id="AUD-SUP", auditor_agent_id="B1", target_subject="survey", audit_type="BASELINE_INSPECTION", verdict="SUPREME_OVERRIDE", summary="illegal")
            self.assertIn("INVALID_AUDIT_VERDICT", str(ctx_sup.exception))
            # VETO cannot supersede VETO
            with self.assertRaises(ValueError) as ctx_sv:
                lr.register_audit(st, audit_id="AUD-S1-V2", auditor_agent_id="B1", target_subject="survey", audit_type="BASELINE_INSPECTION", verdict="VETO_BLOCKER", summary="v2", supersedes_audit_id="AUD-S1-VETO")
            self.assertIn("INVALID_SUPERSEDE_VERDICT", str(ctx_sv.exception))
            # Non-list findings rejected cleanly
            with self.assertRaises(ValueError) as ctx_f:
                lr.register_audit(st, audit_id="AUD-BAD-F", auditor_agent_id="B1", target_subject="survey", audit_type="BASELINE_INSPECTION", verdict="VETO_BLOCKER", summary="bad", findings="abc")
            self.assertIn("INVALID_AUDIT_FINDINGS", str(ctx_f.exception))
            lr.register_audit(st, audit_id="AUD-S1-PASS", auditor_agent_id="B1", target_subject="survey", audit_type="BASELINE_INSPECTION", verdict="PASS", summary="fixed", supersedes_audit_id="AUD-S1-VETO")

            st, _ = lr.advance_stage(st, "IDEA_DESIGN", require_external_expert_approval=False)
            lr.upsert_agent(st, agent_id="RT1", role_id="idea_redteam_reviewer", conversation_id="rt-1")
            lr.register_audit(st, audit_id="AUD-S2-PASS", auditor_agent_id="RT1", target_subject="idea", audit_type="IDEA_REDTEAM", verdict="PASS", summary="ok")
            st, _ = lr.advance_stage(st, "EXP_PLAN", require_external_expert_approval=False)
            lr.upsert_agent(st, agent_id="FA1", role_id="plan_fairness_auditor", conversation_id="fa-1")
            lr.register_audit(st, audit_id="AUD-S3-PASS", auditor_agent_id="FA1", target_subject="plan", audit_type="PLAN_FAIRNESS", verdict="PASS", summary="ok")
            st, _ = lr.advance_stage(st, "CODE_IMPL", require_external_expert_approval=False)
            lr.register_experiment(st, exp_id="EXP-1", name="E1")
            lr.register_experiment(st, exp_id="EXP-2", name="E2")
            lr.upsert_agent(st, agent_id="CA1", role_id="code_auditor", experiment_id="EXP-1", conversation_id="ca-1")
            lr.register_audit(st, audit_id="AUD-E1-CODE-VETO", auditor_agent_id="CA1", target_subject="E1", audit_type="CODE_AUDIT", verdict="VETO_BLOCKER", summary="bug")

            # Cross-experiment forgery blocked
            with self.assertRaises(PermissionError) as ctx_em:
                lr.register_audit(st, audit_id="AUD-FORGE-E2", auditor_agent_id="CA1", target_subject="E2", audit_type="CODE_AUDIT", verdict="PASS", summary="forge", experiment_id="EXP-2")
            self.assertIn("AUDITOR_EXPERIMENT_MISMATCH", str(ctx_em.exception))
            st["audits"].append({"audit_id": "AUD-E1-OTHER-ROLE", "stage": "CODE_IMPL", "iteration": 1, "experiment_id": "EXP-1", "auditor_role_id": "perf_equiv_auditor", "verdict": "VETO_BLOCKER"})
            with self.assertRaises(PermissionError) as ctx_sc:
                lr.register_audit(st, audit_id="AUD-CROSS-ROLE", auditor_agent_id="CA1", target_subject="E1", audit_type="CODE_AUDIT", verdict="PASS", summary="cross", supersedes_audit_id="AUD-E1-OTHER-ROLE")
            self.assertIn("INVALID_SUPERSEDE_SCOPE", str(ctx_sc.exception))

            # Cross-branch handoff theft blocked
            good_pkg = _good_handoff_pkg()
            lr.audit_runtime_handoff(st, handoff_id="HO-E1-CA", outgoing_agent_id="CA1", incoming_label="CA1 Gen-2", auditor_agent_id="HO1", pkg_dict=good_pkg, auto_inject_blockers=False)
            with self.assertRaises(PermissionError) as ctx_ht:
                lr.upsert_agent(st, agent_id="CA2-STOLEN", role_id="code_auditor", experiment_id="EXP-2", generation=2, conversation_id="ca-2-s", handoff_id="HO-E1-CA")
            self.assertIn("HANDOFF_SCOPE_MISMATCH", str(ctx_ht.exception))

            # String advice_to_successor="ab" must NOT split into ['a', 'b'] to pass G10
            bad_str_pkg = copy.deepcopy(good_pkg)
            bad_str_pkg["life_summary"]["advice_to_successor"] = "ab"
            bad_res = lr.audit_runtime_handoff(st, handoff_id="HO-STR", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=bad_str_pkg, auto_inject_blockers=False)
            g10 = next(g for g in bad_res["gate_scores"] if g["gate_id"] == "G10")
            self.assertFalse(g10["passed"])

            # Rotation collision with existing active agent ID blocked + consumed handoff cannot be re-audited for replay
            lr.audit_runtime_handoff(st, handoff_id="HO-C1", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=good_pkg, auto_inject_blockers=False)
            with self.assertRaises(ValueError) as ctx_col:
                lr.complete_agent_rotation(st, handoff_id="HO-C1", outgoing_agent_id="C1", incoming_agent_id="CA1", incoming_conversation_id="c-col", life_summary=good_pkg["life_summary"])
            self.assertIn("DUPLICATE_AGENT_ID_VIOLATION", str(ctx_col.exception))
            lr.complete_agent_rotation(st, handoff_id="HO-C1", outgoing_agent_id="C1", incoming_agent_id="C2", incoming_conversation_id="c-2", life_summary=good_pkg["life_summary"])
            with self.assertRaises(PermissionError) as ctx_reaud:
                lr.audit_runtime_handoff(st, handoff_id="HO-C1", outgoing_agent_id="C2", incoming_label="C3", auditor_agent_id="HO1", pkg_dict=good_pkg, auto_inject_blockers=False)
            self.assertIn("HANDOFF_ALREADY_CONSUMED", str(ctx_reaud.exception))

            # Double kill_experiment blocked
            lr.kill_experiment(st, "EXP-1", reason="Kill once")
            with self.assertRaises(RuntimeError) as ctx_dk:
                lr.kill_experiment(st, "EXP-1", reason="Kill twice")
            self.assertIn("EXPERIMENT_ALREADY_KILLED", str(ctx_dk.exception))

            # Blank do_not_repeat_lessons=["   "] rejected; JSON null research_iteration handled safely
            with self.assertRaises(ValueError) as ctx_bl:
                lr.rewind_stage(st, "IDEA_DESIGN", reason="blank lesson", killed_idea={
                    "idea_id": "IDEA-9", "root_cause_analysis": "failed", "do_not_repeat_lessons": ["   "], "empirical_metrics_summary": "PPL +1.0",
                })
            self.assertIn("POSTMORTEM_INCOMPLETE", str(ctx_bl.exception))
            st_null = copy.deepcopy(st)
            st_null["research_iteration"] = None
            lr.rewind_stage(st_null, "EXP_PLAN", reason="null iter rewind", rewind_kind="PLAN_REVISION")
            self.assertEqual(st_null["research_iteration"], 2)

            # rollback_checkpoint handles file=None safely
            st_rb = copy.deepcopy(st)
            st_rb["checkpoints"][-1]["file"] = None
            lr.rollback_checkpoint(st_rb, st_rb["checkpoints"][-1]["checkpoint_id"])

            # FROZEN_KILLED stays killed even if sync_live_states reports it briefly running
            st_frz = copy.deepcopy(st)
            st_frz, _ = lr.emergency_stop(st_frz, reason="Stop")
            lr.sync_live_states(st_frz, [{"conversationId": "c-2", "state": "running", "stateDetail": "stale heartbeat"}])
            self.assertEqual(next(a for a in st_frz["agents"] if a["agent_id"] == "C2")["live_state"], "killed")
            with self.assertRaises(RuntimeError) as ctx_rev:
                lr.upsert_agent(st_frz, agent_id="C2", role_id="chief_director", live_state="running")
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_rev.exception))
            st_frz["global_frozen"] = False
            with self.assertRaises(RuntimeError) as ctx_rev2:
                lr.upsert_agent(st_frz, agent_id="C2", role_id="chief_director", live_state="running")
            self.assertIn("AGENT_INACTIVE_OR_KILLED", str(ctx_rev2.exception))

            # harvest_transcript: gradual 44% drop sets compaction_detected & ignores non-tool CHECKPOINT.name
            tp = tmp_dir / "gradual.jsonl"
            tp.write_text("\n".join([
                '{"type":"PLANNER_RESPONSE","input_tokens":80000,"cache_read_tokens":0,"output_tokens":1000}',
                '{"type":"PLANNER_RESPONSE","input_tokens":60000,"cache_read_tokens":0,"output_tokens":1000}',
                '{"type":"PLANNER_RESPONSE","input_tokens":44000,"cache_read_tokens":0,"output_tokens":1000}',
                '{"type":"CHECKPOINT","name":"cp_internal_marker_not_a_tool"}',
            ]), encoding="utf-8")
            hv = lr.harvest_transcript(str(tp))
            self.assertTrue(hv["compaction_detected"])
            self.assertEqual(hv["tool_calls"], [])

            # resolve_transcript_path rejects traversal
            self.assertEqual(lr.resolve_transcript_path("..\\..\\secret"), "")
            self.assertEqual(lr.resolve_transcript_path("../../secret"), "")

    def test_v12_7_systematic_10dim_audit_fixes(self) -> None:
        """Regression suite for all 21 v12.7 systematic 10-dimension audit bugs."""
        import handoff_auditor as ha
        from models import AgentInstance, AgentStatus, AgentTask, FetchedPaper, HandoffPackage, LifeSummary, LifeTrajectoryEvent

        # 1. paper_fetcher: format/template/resubmitted/arXiv journal_ref/legacy IDs/PDF magic in verify_paper_grounding
        self.assertEqual(pf.infer_acceptance_from_arxiv(comment="15 pages, 4 figures, NeurIPS 2025 format")["acceptance_status"], "PREPRINT_UNREVIEWED")
        self.assertEqual(pf.infer_acceptance_from_arxiv(comment="15 pages, formatted for ICLR 2026 template")["acceptance_status"], "PREPRINT_UNREVIEWED")
        self.assertEqual(pf.infer_acceptance_from_arxiv(comment="Resubmitted to ICML 2026")["acceptance_status"], "UNDER_REVIEW")
        self.assertEqual(pf.infer_acceptance_from_arxiv(journal_ref="arXiv preprint arXiv:2501.00001")["acceptance_status"], "PREPRINT_UNREVIEWED")
        self.assertEqual(pf.normalize_arxiv_id("https://arxiv.org/abs/cs/0601001v1"), "cs/0601001v1")

        with tempfile.TemporaryDirectory() as td:
            tmp_dir = pathlib.Path(td)
            # Legacy arXiv ID saves cleanly without slash-path failure
            leg = pf.archive_verified_paper_local(
                vault_dir=str(tmp_dir), arxiv_id="cs/0601001v1", title="Legacy", authors=["A"],
                venue_year="arXiv 2006", abstract_excerpt="abs", extracted_metrics=[], key_hyperparams=[],
                fetched_by="scout", raw_content=b"%PDF-1.4\nlegacy", acceptance_status="PREPRINT_UNREVIEWED",
                accepted_venue="未接收（仅 arXiv 预印本）",
            )
            self.assertTrue(pathlib.Path(leg.local_path).is_file())
            self.assertTrue(pf.verify_paper_grounding(leg, require_acceptance_verified=True)[0])
            # Fake HTML masquerading as .pdf rejected by verify_paper_grounding
            fake_pdf = tmp_dir / "fake.pdf"
            fake_pdf.write_bytes(b"<html>429 Too Many Requests</html>")
            bad_fp = FetchedPaper(
                "P-FAKE", "2501.00001", "t", ["a"], "v", "u", "pu", str(fake_pdf),
                pf.sha256_file(str(fake_pdf)), 34, "b", acceptance_status="ACCEPTED", accepted_venue="ICML 2025",
            )
            ok, msg = pf.verify_paper_grounding(bad_fp, require_acceptance_verified=True)
            self.assertFalse(ok)
            self.assertIn("%PDF-", msg)

            # 2. handoff_auditor: hex literal 0x100 rejected by G8; None life_summary & trajectory events don't crash
            out = AgentInstance("A1", "chief_director", "主", 1, AgentStatus.HANDOFF_AUDITING, 90000, tasks=[AgentTask("TASK-1", "t", "d", "u", "A1", status="IN_PROGRESS")])
            aud = AgentInstance("A2", "handoff_auditor", "审", 1, AgentStatus.ACTIVE, 1000)
            pkg = HandoffPackage(
                revision=1,
                verified_facts=[{"claim": "ptr check", "evidence": "a.py", "protocol": "addr 0x100"}],
                disputed_or_unverified=[{"item": "r", "evidence": "AUD-1"}],
                open_hypotheses=[{"hypothesis": "h", "falsification_plan": "f"}],
                known_pitfalls_and_failures=[{"pitfall": "p", "evidence": "err.log", "prohibition": "no"}],
                exact_resume_breakpoint={"current_state": "Stage 2 active now", "first_atomic_action": "Run check next step", "precheck_gate": "Verify sha256", "blockers": "Handle TASK-1 now"},
                redline_checklist=[{"redline": "r1", "status": "ok"}, {"redline": "r2", "status": "ok"}, {"redline": "r3", "status": "ok"}],
                inter_agent_commitments=[{"peer": "B1", "item": "x", "status": "open"}],
                unresolved_blockers=[],
                life_trajectory_snapshot=[None, {"timestamp": "2026-01-01", "summary": "s", "detail": "detail long"}, {}],  # type: ignore[list-item]
                life_summary=None,  # type: ignore[arg-type]
            )
            res = ha.audit_handoff_package(pkg, out, aud)
            g_map = {g.gate_id: g for g in res.gate_scores}
            self.assertFalse(g_map["G8"].passed)
            self.assertFalse(g_map["G9"].passed)
            self.assertFalse(g_map["G10"].passed)

            # 3. harvest_transcript survives malformed token lines & non-dict JSON lines
            tp = tmp_dir / "mixed.jsonl"
            tp.write_text("\n".join([
                "[1, 2, 3]",
                '"plain string"',
                '{"type":"PLANNER_RESPONSE","input_tokens":"bad","cache_read_tokens":null,"output_tokens":10}',
                '{"type":"PLANNER_RESPONSE","input_tokens":20000,"cache_read_tokens":5000,"output_tokens":500}',
                '{"type":"PLANNER_RESPONSE","input_tokens":-100,"cache_read_tokens":0,"output_tokens":0}',
            ]), encoding="utf-8")
            hv = lr.harvest_transcript(str(tp))
            self.assertEqual(hv["token_source"], "exact_api")
            self.assertEqual(hv["estimated_tokens"], 25500)

            # 4. live_runtime edge/state/validation locks
            lr.set_base_dir(tmp_dir)
            st = lr.create_empty_state(router_conversation_id="router-OLD", artifact_dir=str(tmp_dir / "art-old"))
            lr.create_checkpoint(st, label="cp-old")
            st["router_conversation_id"] = "router-NEW"
            st["artifact_dir"] = str(tmp_dir / "art-new")
            restored, _ = lr.rollback_checkpoint(st, "CP-001")
            self.assertEqual(restored["router_conversation_id"], "router-NEW")
            self.assertEqual(restored["artifact_dir"], str(tmp_dir / "art-new"))

            # Corrupted stage rejected
            st_bad = lr.create_empty_state(router_conversation_id="r1", artifact_dir=str(tmp_dir))
            st_bad["research_stage"] = "CORRUPTED_STAGE"
            with self.assertRaises(ValueError):
                lr.advance_stage(st_bad, "SURVEY")
            with self.assertRaises(ValueError):
                lr.rewind_stage(st_bad, "SURVEY", reason="x")

            # Whitespace IDs, zero context_limit_tokens, string life_summary
            st2 = lr.create_empty_state(router_conversation_id="r2", artifact_dir=str(tmp_dir))
            st2["research_stage"] = "CODE_IMPL"
            with self.assertRaises(ValueError):
                lr.register_experiment(st2, exp_id="   ", name="Blank")
            with self.assertRaises(ValueError):
                lr.upsert_agent(st2, agent_id="CA-WS", role_id="code_auditor", experiment_id="   ", conversation_id="ca-ws")
            with self.assertRaises(ValueError):
                lr.upsert_agent(st2, agent_id="CA-Z", role_id="code_auditor", experiment_id="EXP-1", conversation_id="ca-z", context_limit_tokens=0)
            ls_str = lr._validate_real_life_summary({"core_contributions": "did real work", "mistakes_and_reflections": "learned lesson", "advice_to_successor": "check logs"})
            self.assertEqual(ls_str["core_contributions"], ["did real work"])

            # Duplicate kill_id blocked in both kill_experiment & rewind_stage
            lr.register_experiment(st2, exp_id="EXP-1", name="E1")
            lr.register_experiment(st2, exp_id="EXP-2", name="E2")
            lr.kill_experiment(st2, "EXP-1", reason="r1", postmortem={"kill_id": "KILL-UNIQUE", "idea_id": "I1"})
            with self.assertRaises(ValueError):
                lr.kill_experiment(st2, "EXP-2", reason="r2", postmortem={"kill_id": "KILL-UNIQUE", "idea_id": "I2"})
            with self.assertRaises(ValueError):
                lr.rewind_stage(st2, "IDEA_DESIGN", reason="r3", killed_idea={"kill_id": "KILL-UNIQUE", "idea_id": "I3", "root_cause_analysis": "x", "do_not_repeat_lessons": ["y"], "empirical_metrics_summary": "z"})

            # Nonexistent Stage 4 experiment_id in register_audit blocked; whitespace audit_id blocked
            lr.upsert_agent(st2, agent_id="CA-U", role_id="code_auditor", experiment_id="EXP-1", conversation_id="ca-u")
            with self.assertRaises(ValueError):
                lr.register_audit(st2, audit_id="   ", auditor_agent_id="CA-U", target_subject="x", audit_type="CODE_AUDIT", verdict="PASS", summary="ok")
            st2["agents"].append({"agent_id": "CA-UNBOUND", "role_id": "code_auditor", "role_name": "代码审核员", "generation": 1, "status": "ACTIVE", "live_state": "idle", "experiment_id": "", "conversation_id": "ca-ub"})
            with self.assertRaises(ValueError):
                lr.register_audit(st2, audit_id="AUD-GHOST", auditor_agent_id="CA-UNBOUND", target_subject="x", audit_type="CODE_AUDIT", verdict="PASS", summary="ok", experiment_id="EXP-NO-SUCH")

            # sanitize_stage_agents never keeps ARCHIVED Gen-9 chief over live Gen-1 chief
            st3 = lr.create_empty_state(router_conversation_id="r3", artifact_dir=str(tmp_dir))
            st3["agents"].append({"agent_id": "OLD-ARCH", "role_id": "chief_director", "role_name": "主管", "generation": 9, "status": "ARCHIVED", "live_state": "archived", "conversation_id": "old-9"})
            lr.upsert_agent(st3, agent_id="C-LIVE", role_id="chief_director", generation=1, conversation_id="c-live")
            lr.sanitize_stage_agents(st3)
            self.assertEqual([a["agent_id"] for a in st3["agents"]], ["C-LIVE"])

            # record_agent_io rejects FROZEN_KILLED agent; complete_agent_rotation rejects blank incoming_conversation_id
            lr.upsert_agent(st3, agent_id="HO-1", role_id="handoff_auditor", conversation_id="ho-1")
            st3["agents"][0]["context_pct"] = 72.0
            gp = _good_handoff_pkg()
            lr.audit_runtime_handoff(st3, handoff_id="HO-BLANK-CID", outgoing_agent_id="C-LIVE", incoming_label="C2", auditor_agent_id="HO-1", pkg_dict=gp, auto_inject_blockers=False)
            with self.assertRaises(ValueError):
                lr.complete_agent_rotation(st3, handoff_id="HO-BLANK-CID", outgoing_agent_id="C-LIVE", incoming_agent_id="C2", incoming_conversation_id="   ", life_summary=gp["life_summary"])
            lr.emergency_stop(st3, reason="stop")
            with self.assertRaises(RuntimeError):
                lr.record_agent_io(st3, agent_id="C-LIVE", title="ghost", input_from="u", input_prompt="p", output_to="u", output_verdict="DELIVERED", output_summary="s", output_deliverable="d")

    def test_v12_8_deep_security_and_layout_fixes(self) -> None:
        """Regression suite for all 18 v12.8 deep bugs across paper_fetcher and live_runtime."""
        import copy

        # 1. paper_fetcher: "has been accepted" restored, "will not / would not / not likely to be accepted" blocked, arXiv journal_ref blocked
        for cmt in (
            "This paper has been accepted at IEEE TPAMI",
            "This paper has been accepted for publication",
            "Has been accepted to ICML 2026",
            "Accepted at NeurIPS 2025; supersedes arXiv:2401.00001",
        ):
            self.assertEqual(pf.infer_acceptance_from_arxiv(comment=cmt)["acceptance_status"], "ACCEPTED", cmt)
        for cmt in (
            "Will not be accepted at ICLR 2026",
            "Is not likely to be accepted at ICML 2026",
            "Would not be accepted at NeurIPS 2025",
        ):
            self.assertEqual(pf.infer_acceptance_from_arxiv(comment=cmt)["acceptance_status"], "PREPRINT_UNREVIEWED", cmt)
        self.assertEqual(pf.infer_acceptance_from_arxiv(journal_ref="arXiv:2501.00001")["acceptance_status"], "PREPRINT_UNREVIEWED")

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)

            # 2. load_state normalizes JSON null arrays cleanly
            (tmp / "runtime_state").mkdir(parents=True, exist_ok=True)
            (tmp / "runtime_state/state.json").write_text(
                json.dumps({"research_stage": "IDLE", "research_iteration": None, "agents": None, "papers": None}),
                encoding="utf-8",
            )
            s_null = lr.load_state()
            self.assertEqual(s_null["agents"], [])
            self.assertEqual(s_null["papers"], [])
            self.assertEqual(s_null["research_iteration"], 1)

            # 3. Retired archived agent conversation_id cannot be reused in rotation or new upsert_agent
            st = lr.create_empty_state(router_conversation_id="r-1", artifact_dir=td)
            lr.upsert_agent(st, agent_id="C1", role_id="chief_director", conversation_id="cid-c1")
            lr.upsert_agent(st, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            gp = _good_handoff_pkg()
            lr.audit_runtime_handoff(st, handoff_id="HO-1", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            lr.complete_agent_rotation(st, handoff_id="HO-1", outgoing_agent_id="C1", incoming_agent_id="C2", incoming_conversation_id="cid-c2", life_summary=gp["life_summary"])
            lr.audit_runtime_handoff(st, handoff_id="HO-2", outgoing_agent_id="C2", incoming_label="C3", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            with self.assertRaises(ValueError) as ctx_ret_cid:
                lr.complete_agent_rotation(st, handoff_id="HO-2", outgoing_agent_id="C2", incoming_agent_id="C3", incoming_conversation_id="cid-c1", life_summary=gp["life_summary"])
            self.assertIn("RETIRED_CONVERSATION_ID_REUSE_VIOLATION", str(ctx_ret_cid.exception))
            with self.assertRaises(ValueError) as ctx_ret_up:
                lr.upsert_agent(st, agent_id="HO-DUP", role_id="handoff_auditor", conversation_id="cid-c1")
            self.assertIn("RETIRED_CONVERSATION_ID_REUSE_VIOLATION", str(ctx_ret_up.exception))

            # 4. audit_runtime_handoff: swap outgoing blocked, dead auditor blocked, blank handoff_id blocked, revision key protected
            st_sw = lr.create_empty_state(router_conversation_id="r-sw", artifact_dir=td)
            st_sw["research_stage"] = "SURVEY"
            lr.upsert_agent(st_sw, agent_id="C1", role_id="chief_director", conversation_id="c1")
            lr.upsert_agent(st_sw, agent_id="S1", role_id="survey_synthesizer", conversation_id="s1")
            lr.upsert_agent(st_sw, agent_id="HO1", role_id="handoff_auditor", conversation_id="ho1")
            bad_gp = copy.deepcopy(gp)
            bad_gp["verified_facts"] = []
            lr.audit_runtime_handoff(st_sw, handoff_id="HO-SWAP", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=bad_gp, auto_inject_blockers=False)
            with self.assertRaises(PermissionError) as ctx_sw:
                lr.audit_runtime_handoff(st_sw, handoff_id="HO-SWAP", outgoing_agent_id="S1", incoming_label="S2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            self.assertIn("HANDOFF_TARGET_MISMATCH", str(ctx_sw.exception))
            with self.assertRaises(ValueError):
                lr.audit_runtime_handoff(st_sw, handoff_id="   ", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            lr.audit_runtime_handoff(st_sw, handoff_id="HO-REV", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict={**gp, "revision": 999}, review_round=1, auto_inject_blockers=False)
            self.assertEqual(next(h for h in st_sw["handoffs"] if h["handoff_id"] == "HO-REV")["revisions"][-1]["revision"], 1)
            lr.emergency_stop(st_sw, reason="stop")
            st_sw["global_frozen"] = False
            with self.assertRaises(RuntimeError) as ctx_da:
                lr.audit_runtime_handoff(st_sw, handoff_id="HO-DA", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            self.assertIn("AGENT_INACTIVE_OR_KILLED", str(ctx_da.exception))

            # 5. retire_completed_agent tagging another agent's passed handoff_id cannot bypass replacement audit lock
            st_b6 = lr.create_empty_state(router_conversation_id="r-6", artifact_dir=td)
            st_b6["research_stage"] = "SURVEY"
            lr.upsert_agent(st_b6, agent_id="LS1", role_id="literature_scout", scope_tag="A", conversation_id="ls1")
            lr.upsert_agent(st_b6, agent_id="LS2", role_id="literature_scout", scope_tag="A", conversation_id="ls2")
            lr.upsert_agent(st_b6, agent_id="HO1", role_id="handoff_auditor", conversation_id="ho1")
            lr.upsert_agent(st_b6, agent_id="AR1", role_id="archivist_scribe", conversation_id="ar1")
            st_b6["agents"][0]["context_pct"] = 75.0
            st_b6["agents"][1]["context_pct"] = 75.0
            lr.audit_runtime_handoff(st_b6, handoff_id="HO-LS1-PASS", outgoing_agent_id="LS1", incoming_label="LS1-G2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            lr.retire_completed_agent(st_b6, agent_id="LS1", archivist_agent_id="AR1", life_summary=gp["life_summary"], handoff_id="HO-LS1-PASS")
            with self.assertRaises(PermissionError) as ctx_b6_o70:
                lr.retire_completed_agent(st_b6, agent_id="LS2", archivist_agent_id="AR1", life_summary=gp["life_summary"], handoff_id="HO-LS1-PASS")
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED", str(ctx_b6_o70.exception))
            # Also verify legacy pre-v13.3 archived record tagging another agent's handoff_id cannot bypass replacement audit lock
            st_b6["agents"][0]["context_pct"] = 65.0
            lr.retire_completed_agent(st_b6, agent_id="LS2", archivist_agent_id="AR1", life_summary=gp["life_summary"], handoff_id="HO-LS1-PASS", require_external_approval=False)
            next(a for a in st_b6["archived_agents"] if a["agent_id"] == "LS2")["context_pct"] = 75.0
            with self.assertRaises(PermissionError) as ctx_b6:
                lr.upsert_agent(st_b6, agent_id="LS3", role_id="literature_scout", scope_tag="A", generation=1, conversation_id="ls3")
            self.assertIn("HANDOFF_AUDIT_REQUIRED_FOR_REPLACEMENT", str(ctx_b6.exception))

            # 6. HANDOFF_AUDITING & PAUSED_BY_USER block research dispatch even when ctx < 70%
            st_b7 = lr.create_empty_state(router_conversation_id="r-7", artifact_dir=td)
            st_b7["research_stage"] = "SURVEY"
            lr.upsert_agent(st_b7, agent_id="LS1", role_id="literature_scout", conversation_id="ls1")
            st_b7["agents"][0]["status"] = "HANDOFF_AUDITING"
            st_b7["agents"][0]["context_pct"] = 30.0
            with self.assertRaises(RuntimeError) as ctx_ha:
                lr.record_dispatch_started(st_b7, agent_id="LS1", title="Sneak", input_from="Chief", input_prompt="Work")
            self.assertIn("CONTEXT_70PCT_HARD_LOCK", str(ctx_ha.exception))
            st_b7["agents"][0]["status"] = "PAUSED_BY_USER"
            with self.assertRaises(RuntimeError) as ctx_pu:
                lr.record_dispatch_started(st_b7, agent_id="LS1", title="Sneak", input_from="Chief", input_prompt="Work")
            self.assertIn("AGENT_PAUSED_BY_USER", str(ctx_pu.exception))

            # 7. adopt_workspace_in_new_session deduplicates chiefs, excludes ARCHIVED, and rejects blank router cid
            st_b8 = lr.create_empty_state(router_conversation_id="r-8", artifact_dir=td)
            with self.assertRaises(ValueError):
                lr.adopt_workspace_in_new_session(st_b8, router_conversation_id="   ")
            st_b8["agents"] = [
                {"agent_id": "C1", "role_id": "chief_director", "role_name": "主管", "generation": 1, "conversation_id": "c1", "status": "ACTIVE", "live_state": "idle"},
                {"agent_id": "C2", "role_id": "chief_director", "role_name": "主管", "generation": 2, "conversation_id": "c2", "status": "ACTIVE", "live_state": "idle"},
                {"agent_id": "C3", "role_id": "chief_director", "role_name": "主管", "generation": 3, "conversation_id": "c3", "status": "ARCHIVED", "live_state": "archived"},
            ]
            lr.adopt_workspace_in_new_session(st_b8, router_conversation_id="new-r", live_subagents=[{"conversationId": "c1"}, {"conversationId": "c2"}, {"conversationId": "c3"}])
            self.assertEqual([a["agent_id"] for a in st_b8["agents"]], ["C2"])

            # 8. register_paper enforces real disk size_bytes
            pdf = tmp / "real.pdf"
            pdf_bytes = b"%PDF-1.7\nreal bytes\n"
            pdf.write_bytes(pdf_bytes)
            rec = lr.register_paper(st_b8, {
                "paper_id": "P1", "arxiv_id": "2501.00001", "title": "T",
                "local_path": str(pdf), "sha256": hashlib.sha256(pdf_bytes).hexdigest(), "size_bytes": 999999,
                "fetch_status": "VERIFIED_LOCAL", "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2025",
            })
            self.assertEqual(rec["size_bytes"], len(pdf_bytes))

            # 9. conclude_research rejects stale Gate 2 FINAL_MANUSCRIPT_AUDIT signed before newer Gate 1 PASS
            st_b10 = lr.create_empty_state(router_conversation_id="r-10", artifact_dir=td)
            st_b10["research_stage"] = "VERIFY_CONCLUDE"
            lr.upsert_agent(st_b10, agent_id="RV1", role_id="result_verifier", conversation_id="rv1")
            lr.register_audit(st_b10, audit_id="AUD-G1-1", auditor_agent_id="RV1", target_subject="logs", audit_type="RESULT_VERIFICATION", verdict="PASS", summary="ok1")
            lr.register_audit(st_b10, audit_id="AUD-G2-STALE", auditor_agent_id="RV1", target_subject="ms", audit_type="FINAL_MANUSCRIPT_AUDIT", verdict="PASS", summary="ok-ms")
            lr.register_audit(st_b10, audit_id="AUD-G1-VETO", auditor_agent_id="RV1", target_subject="logs", audit_type="RESULT_VERIFICATION", verdict="VETO_BLOCKER", summary="changed")
            lr.register_audit(st_b10, audit_id="AUD-G1-2", auditor_agent_id="RV1", target_subject="logs", audit_type="RESULT_VERIFICATION", verdict="PASS", summary="ok2")
            with self.assertRaises(RuntimeError) as ctx_st:
                lr.conclude_research(st_b10, summary="stale g2", require_external_expert_approval=False)
            self.assertIn("STAGE5_STALE_MANUSCRIPT_AUDIT", str(ctx_st.exception))
            lr.register_audit(st_b10, audit_id="AUD-G2-FRESH", auditor_agent_id="RV1", target_subject="ms", audit_type="FINAL_MANUSCRIPT_AUDIT", verdict="PASS", summary="fresh ok")
            lr.conclude_research(st_b10, summary="fresh dual gate", require_external_expert_approval=False)
            self.assertEqual(st_b10["stage_gate"]["status"], "CONCLUDED")

    def test_v12_9_final_surgical_and_property_fuzz_fixes(self) -> None:
        """Regression suite for all 8 v12.9 surgical bugs + deterministic 500-op stateful invariant fuzzer."""
        import copy
        import importlib.util
        import random
        import handoff_auditor as ha
        from models import AgentInstance, AgentStatus, HandoffPackage, LifeSummary

        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            gp = _good_handoff_pkg()

            # 1. Two-step upsert_agent retired cid reuse & chief cid sync & blank agent_id
            st = lr.create_empty_state(router_conversation_id="r-1", artifact_dir=td)
            with self.assertRaises(ValueError):
                lr.upsert_agent(st, agent_id="   ", role_id="chief_director", conversation_id="cid-x")
            lr.upsert_agent(st, agent_id="C1", role_id="chief_director", conversation_id="cid-old")
            lr.upsert_agent(st, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            lr.audit_runtime_handoff(st, handoff_id="HO-1", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            lr.complete_agent_rotation(st, handoff_id="HO-1", outgoing_agent_id="C1", incoming_agent_id="C2", incoming_conversation_id="cid-c2", life_summary=gp["life_summary"])
            lr.upsert_agent(st, agent_id="HO2", role_id="handoff_auditor", conversation_id="")
            with self.assertRaises(ValueError) as ctx_2step:
                lr.upsert_agent(st, agent_id="HO2", role_id="handoff_auditor", conversation_id="cid-old")
            self.assertIn("RETIRED_CONVERSATION_ID_REUSE_VIOLATION", str(ctx_2step.exception))

            st_ch = lr.create_empty_state(router_conversation_id="r-ch", artifact_dir=td)
            lr.upsert_agent(st_ch, agent_id="C1", role_id="chief_director", conversation_id="")
            lr.upsert_agent(st_ch, agent_id="C1", role_id="chief_director", conversation_id="cid-real-chief")
            self.assertEqual(st_ch["active_chief_conversation_id"], "cid-real-chief")

            # 2. complete_agent_rotation blank incoming_agent_id & atomic stage check (zero half-mutation!)
            st_half = lr.create_empty_state(router_conversation_id="r-half", artifact_dir=td)
            st_half["research_stage"] = "SURVEY"
            lr.upsert_agent(st_half, agent_id="B1", role_id="baseline_inspector", conversation_id="cid-b1")
            lr.upsert_agent(st_half, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            lr.audit_runtime_handoff(st_half, handoff_id="HO-B1", outgoing_agent_id="B1", incoming_label="B2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            with self.assertRaises(ValueError):
                lr.complete_agent_rotation(st_half, handoff_id="HO-B1", outgoing_agent_id="B1", incoming_agent_id="   ", incoming_conversation_id="cid-b2", life_summary=gp["life_summary"])
            st_half["research_stage"] = "IDEA_DESIGN"
            with self.assertRaises(RuntimeError) as ctx_atom:
                lr.complete_agent_rotation(st_half, handoff_id="HO-B1", outgoing_agent_id="B1", incoming_agent_id="B2", incoming_conversation_id="cid-b2", life_summary=gp["life_summary"])
            self.assertIn("STAGE_ROLE_ISOLATION_VIOLATION", str(ctx_atom.exception))
            self.assertTrue(any(a["agent_id"] == "B1" for a in st_half["agents"]))

            # 3. handoff_auditor double-space vague term & None in expected_unresolved_blockers
            out = AgentInstance("A1", "chief_director", "主", 1, AgentStatus.HANDOFF_AUDITING, 90000)
            aud = AgentInstance("A2", "handoff_auditor", "审", 1, AgentStatus.ACTIVE, 1000)
            pkg = HandoffPackage(
                revision=1,
                verified_facts=[{"claim": "looks  good overall", "evidence": "a.py", "protocol": "seed=42"}],
                disputed_or_unverified=[{"item": "r", "evidence": "AUD-1"}],
                open_hypotheses=[{"hypothesis": "h", "falsification_plan": "f"}],
                known_pitfalls_and_failures=[{"pitfall": "p", "evidence": "a.log", "prohibition": "no"}],
                exact_resume_breakpoint={"current_state": "Stage 1 active now", "first_atomic_action": "Do next check safely", "precheck_gate": "Check sha256", "blockers": "None right now here"},
                redline_checklist=[{"redline": "r1", "status": "ok"}, {"redline": "r2", "status": "ok"}, {"redline": "r3", "status": "ok"}],
                inter_agent_commitments=[{"peer": "B1", "item": "x", "status": "open"}],
                unresolved_blockers=[],
                life_trajectory_snapshot=[],
                life_summary=LifeSummary(["c1"], ["d1"], ["m1"], ["a1", "a2"], 70.0, 1, 1),
            )
            r_ha = ha.audit_handoff_package(pkg, out, aud, expected_unresolved_blockers=[None, "AUD-1"])  # type: ignore[list-item]
            self.assertIn("looks good", r_ha.vague_terms_detected)

            # 4. sync_to_workspace rejects incomplete SKILL.md manifest
            spec = importlib.util.spec_from_file_location("sync_to_workspace", REPO_ROOT / "scripts" / "sync_to_workspace.py")
            sync_mod = importlib.util.module_from_spec(spec)
            assert spec and spec.loader
            spec.loader.exec_module(sync_mod)
            fake_repo = pathlib.Path(td) / "incomplete_repo"
            fake_repo.mkdir()
            (fake_repo / "SKILL.md").write_text("# incomplete\n", encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx_inc:
                sync_mod.verify_source_against_skill_md(fake_repo)
            self.assertIn("SKILL_MANIFEST_INCOMPLETE", str(ctx_inc.exception))

            # 5. Deterministic 500-op stateful invariant fuzzer
            rng = random.Random(20261219)
            fz = lr.create_empty_state(router_conversation_id="router-fuzz", artifact_dir=td)
            seq = [0, 0]
            ncid = lambda: (seq.__setitem__(0, seq[0] + 1) or f"cf-{seq[0]}")
            naid = lambda p: (seq.__setitem__(1, seq[1] + 1) or f"{p}-{seq[1]}")
            roles_all = list(lr.ROLE_META.keys())
            stages = list(lr.STAGE_ORDER)
            for _ in range(500):
                op = rng.choice(["upsert", "dispatch", "io", "reg_exp", "kill_exp", "audit", "advance", "conclude", "rewind", "stop", "resume", "ho_audit", "rotate", "retire", "sanitize", "cp", "rollback", "sync"])
                try:
                    if op == "upsert":
                        lr.upsert_agent(fz, agent_id=naid("AG"), role_id=rng.choice(roles_all), conversation_id=ncid(), experiment_id=rng.choice(["", "EXP-1", "EXP-2"]), generation=rng.choice([1, 2]))
                    elif op == "dispatch" and fz["agents"]:
                        lr.record_dispatch_started(fz, agent_id=rng.choice(fz["agents"])["agent_id"], title="t", input_from="c", input_prompt="p POSTMORTEM")
                    elif op == "io" and fz["agents"]:
                        lr.record_agent_io(fz, agent_id=rng.choice(fz["agents"])["agent_id"], title="t", input_from="c", input_prompt="p", output_to="c", output_verdict="DELIVERED", output_summary="s", output_deliverable="d")
                    elif op == "reg_exp":
                        lr.register_experiment(fz, exp_id=rng.choice(["EXP-1", "EXP-2", "EXP-3"]), name="E")
                    elif op == "kill_exp":
                        lr.kill_experiment(fz, rng.choice(["EXP-1", "EXP-2"]), reason="r")
                    elif op == "audit" and fz["agents"]:
                        lr.register_audit(fz, audit_id=naid("AUD"), auditor_agent_id=rng.choice(fz["agents"])["agent_id"], target_subject="s", audit_type=rng.choice(["BASELINE_INSPECTION", "CODE_AUDIT", "EXPERIMENT_AUDIT", "RESULT_VERIFICATION", "FINAL_MANUSCRIPT_AUDIT"]), verdict=rng.choice(["PASS", "VETO_BLOCKER", "REJECT"]), summary="s")
                    elif op == "advance":
                        fz, _ = lr.advance_stage(fz, rng.choice(stages))
                    elif op == "conclude":
                        lr.conclude_research(fz, summary="s")
                    elif op == "rewind":
                        fz, _ = lr.rewind_stage(fz, rng.choice(stages), reason="r", killed_idea={"idea_id": naid("I"), "root_cause_analysis": "x", "do_not_repeat_lessons": ["l"], "empirical_metrics_summary": "bad"})
                    elif op == "stop":
                        fz, _ = lr.emergency_stop(fz, reason="fuzz stop")
                    elif op == "resume":
                        fz = lr.resume_ecosystem(fz)
                    elif op == "ho_audit" and len(fz["agents"]) >= 2:
                        o, a = rng.sample(fz["agents"], 2)
                        lr.audit_runtime_handoff(fz, handoff_id=naid("HO"), outgoing_agent_id=o["agent_id"], incoming_label="next", auditor_agent_id=a["agent_id"], pkg_dict=copy.deepcopy(gp), auto_inject_blockers=False)
                    elif op == "rotate" and fz["handoffs"]:
                        ho = rng.choice(fz["handoffs"])
                        lr.complete_agent_rotation(fz, handoff_id=ho["handoff_id"], outgoing_agent_id=ho["outgoing_agent_id"], incoming_agent_id=naid("INC"), incoming_conversation_id=ncid(), life_summary=gp["life_summary"])
                    elif op == "retire" and len(fz["agents"]) >= 2:
                        o, a = rng.sample(fz["agents"], 2)
                        fz, _ = lr.retire_completed_agent(fz, agent_id=o["agent_id"], archivist_agent_id=a["agent_id"], life_summary=gp["life_summary"])
                    elif op == "sanitize":
                        fz, _ = lr.sanitize_stage_agents(fz)
                    elif op == "cp":
                        lr.create_checkpoint(fz, label="fuzz")
                    elif op == "rollback" and fz["checkpoints"]:
                        fz, _ = lr.rollback_checkpoint(fz, rng.choice(fz["checkpoints"])["checkpoint_id"])
                    elif op == "sync":
                        lr.sync_live_states(fz, [{"conversationId": a["conversation_id"], "state": rng.choice(["running", "idle"])} for a in fz["agents"] if a.get("conversation_id")])
                except (ValueError, RuntimeError, PermissionError):
                    pass
                active_chiefs = [a for a in fz["agents"] if a["role_id"] == "chief_director" and a.get("status") not in ("ARCHIVED", "FROZEN_KILLED") and a.get("live_state") not in ("killed", "archived")]
                self.assertLessEqual(len(active_chiefs), 1)
                self.assertEqual(fz.get("active_chief_agent_id"), active_chiefs[0]["agent_id"] if active_chiefs else "")
                ids = [a["agent_id"] for a in fz["agents"]]
                self.assertEqual(len(ids), len(set(ids)))
                arch_cids = {a.get("conversation_id") for a in fz["archived_agents"] if a.get("conversation_id")}
                active_cids = [a.get("conversation_id") for a in fz["agents"] if a.get("conversation_id") and a.get("status") not in ("ARCHIVED", "FROZEN_KILLED")]
                self.assertEqual(len(active_cids), len(set(active_cids)))
                self.assertFalse(set(active_cids) & arch_cids)
                self.assertNotIn(fz["router_conversation_id"], active_cids)

    def test_v12_10_windows_uri_json_args_bool_guards_and_multientry(self) -> None:
        """Regression suite for Windows file:/// URI, JSON-string tool args, bool/zero guards, display_name fallback, and multi-entry Atom feed."""
        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)

            # 1. Windows file:/// URI (including spaces via %20) works in normalize_path & harvest_transcript
            spaced = tmp / "sub dir"
            spaced.mkdir()
            tp = spaced / "t.jsonl"
            tp.write_text(json.dumps({
                "type": "PLANNER_RESPONSE",
                "input_tokens": 10000, "cache_read_tokens": 2000, "output_tokens": 500,
                "tool_calls": [{"name": "read_file", "args": json.dumps({"Path": "F:\\proj\\main.py"})}],
            }) + "\n", encoding="utf-8")
            win_uri = tp.as_uri()
            self.assertIsNotNone(lr.normalize_path(win_uri))
            hv = lr.harvest_transcript(win_uri)
            self.assertTrue(hv["found"])
            self.assertEqual(hv["estimated_tokens"], 12500)
            self.assertEqual(hv["tool_calls"][0]["summary"], "F:\\proj\\main.py")

            # 2. bool & zero guards + display_name fallback
            st = lr.create_empty_state(router_conversation_id="r-1", artifact_dir=td)
            with self.assertRaises(ValueError):
                lr.upsert_agent(st, agent_id="C0", role_id="chief_director", generation=0, conversation_id="cid-0")
            with self.assertRaises(ValueError):
                lr.upsert_agent(st, agent_id="CB", role_id="chief_director", generation=True, conversation_id="cid-b")  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                lr.upsert_agent(st, agent_id="CL", role_id="chief_director", context_limit_tokens=True, conversation_id="cid-l")  # type: ignore[arg-type]
            lr.upsert_agent(st, agent_id="C1", role_id="chief_director", conversation_id="cid-c1")
            lr.upsert_agent(st, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            with self.assertRaises(ValueError):
                lr.audit_runtime_handoff(st, handoff_id="HO-BR", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=_good_handoff_pkg(), review_round=True, auto_inject_blockers=False)  # type: ignore[arg-type]
            self.assertEqual(lr.display_name({"role_id": "chief_director", "generation": 1}), "chief_director Gen-1")

            # 3. fetch_paper_from_arxiv skips leading <title>Error</title> entry to valid entry #2
            multi_xml = (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">'
                b'<entry><id>http://arxiv.org/api/errors#bad</id><title>Error</title><summary>bad</summary></entry>'
                b'<entry><id>http://arxiv.org/abs/2501.12345v2</id><title>Real Paper Title</title>'
                b'<summary>Valid abstract</summary><author><name>Alice</name></author>'
                b'<arxiv:comment>Accepted at ICML 2025 (Oral)</arxiv:comment>'
                b'<published>2025-05-01T00:00:00Z</published></entry></feed>'
            )
            fake_pdf = b"%PDF-1.7\n" + b"0" * 1200

            class _Resp:
                def __init__(self, data: bytes) -> None:
                    self._d = data
                def read(self) -> bytes:
                    return self._d
                def __enter__(self):
                    return self
                def __exit__(self, *args) -> bool:
                    return False

            with mock.patch("urllib.request.urlopen", side_effect=[_Resp(multi_xml), _Resp(fake_pdf)]):
                fp = pf.fetch_paper_from_arxiv(arxiv_id="2501.12345v2", vault_dir=td, fetched_by="scout", download_pdf=True)
            self.assertEqual(fp.title, "Real Paper Title")
            self.assertEqual(fp.acceptance_status, "ACCEPTED")
            lr.register_paper(st, fp)
            self.assertEqual(len(st["papers"]), 1)

    def test_v12_11_dark_corner_veto_role_null_cp_rotation_limit_and_killed_audit(self) -> None:
        """Regression suite for all 9 v12.11 dark-corner bugs + phantom regex tool guard + cross-role track auto-supersede."""
        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            gp = _good_handoff_pkg()

            # 1. Cross-role PASS must NOT clear empty-track or same-track VETO from another auditor role; SUPREME_OVERRIDE still clears
            st_v = lr.create_empty_state(router_conversation_id="r-v", artifact_dir=td)
            st_v["research_stage"] = "EXP_EXECUTION"
            st_v["audits"] = [
                {"audit_id": "CA-PASS", "stage": "EXP_EXECUTION", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "CODE_AUDIT", "auditor_role_id": "code_auditor", "verdict": "PASS"},
                {"audit_id": "EA-VETO-LEGACY", "stage": "EXP_EXECUTION", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "", "auditor_role_id": "experiment_auditor", "verdict": "VETO_BLOCKER"},
            ]
            self.assertEqual([a["audit_id"] for a in lr.get_unresolved_stage_vetoes(st_v, "EXP_EXECUTION")], ["EA-VETO-LEGACY"])
            st_v["audits"].insert(0, {"audit_id": "EA-PASS", "stage": "EXP_EXECUTION", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "EXEC_AUDIT", "auditor_role_id": "experiment_auditor", "verdict": "PASS"})
            self.assertEqual(lr.get_unresolved_stage_vetoes(st_v, "EXP_EXECUTION"), [])
            # Same non-empty track collision across roles: code_auditor PASS must NOT clear experiment_auditor VETO
            st_v["audits"] = [
                {"audit_id": "CA-MAIN-PASS", "stage": "EXP_EXECUTION", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "MAIN", "auditor_role_id": "code_auditor", "verdict": "PASS"},
                {"audit_id": "EA-MAIN-VETO", "stage": "EXP_EXECUTION", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "MAIN", "auditor_role_id": "experiment_auditor", "verdict": "VETO_BLOCKER"},
            ]
            self.assertEqual([a["audit_id"] for a in lr.get_unresolved_stage_vetoes(st_v, "EXP_EXECUTION")], ["EA-MAIN-VETO"])
            st_v["audits"].insert(0, {"audit_id": "OVR-MAIN", "stage": "EXP_EXECUTION", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "MAIN", "auditor_role_id": "", "verdict": "SUPREME_OVERRIDE"})
            self.assertEqual(lr.get_unresolved_stage_vetoes(st_v, "EXP_EXECUTION"), [])

            # register_audit auto-supersede must NOT cross auditor roles even on identical audit_track
            st_v["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st_v, exp_id="EXP-1", name="Active")
            lr.upsert_agent(st_v, agent_id="CA-1", role_id="code_auditor", experiment_id="EXP-1", conversation_id="cid-ca1")
            st_v["audits"] = [
                {"audit_id": "EA-S1", "stage": "CODE_IMPL", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "SHARED", "auditor_role_id": "perf_equiv_auditor", "verdict": "VETO_BLOCKER"},
            ]
            ea_veto = st_v["audits"][0]
            lr.register_audit(st_v, audit_id="CA-S1", auditor_agent_id="CA-1", target_subject="code", audit_type="CODE_AUDIT", audit_track="SHARED", verdict="PASS", summary="ok")
            self.assertFalse(ea_veto.get("superseded_by"))

            # 2. register_audit rejects new audit signed against KILLED_BRANCH experiment
            lr.kill_experiment(st_v, "EXP-1", reason="diverged")
            st_v["agents"].append({"agent_id": "CA-Z", "role_id": "code_auditor", "role_name": "代码审核员", "generation": 1, "status": "ACTIVE", "live_state": "idle", "experiment_id": "EXP-1", "conversation_id": "cid-caz"})
            with self.assertRaises(RuntimeError) as ctx_ka:
                lr.register_audit(st_v, audit_id="CA-AFTER-KILL", auditor_agent_id="CA-Z", target_subject="dead", audit_type="CODE_AUDIT", verdict="PASS", summary="too late")
            self.assertIn("EXPERIMENT_ALREADY_KILLED", str(ctx_ka.exception))

            # 3. rollback_checkpoint handles JSON null lists & research_iteration=None safely, and syncs chief pointers when auto_sanitize=False
            st_cp = lr.create_empty_state(router_conversation_id="r-cp", artifact_dir=td)
            lr.upsert_agent(st_cp, agent_id="C1", role_id="chief_director", conversation_id="cid-c1")
            cp_meta = lr.create_checkpoint(st_cp, label="null-test")
            cp_p = pathlib.Path(cp_meta["file"])
            cp_data = json.loads(cp_p.read_text(encoding="utf-8"))
            for k in ("agents", "killed_ideas", "stage_rewinds", "logs", "research_iteration"):
                cp_data[k] = None
            cp_p.write_text(json.dumps(cp_data), encoding="utf-8")
            restored, _ = lr.rollback_checkpoint(st_cp, cp_meta["checkpoint_id"], auto_sanitize=False)
            self.assertEqual(restored["agents"], [])
            self.assertEqual(restored["killed_ideas"], [])
            self.assertEqual(restored["stage_rewinds"], [])
            self.assertEqual(restored["research_iteration"], 1)
            self.assertEqual(restored["active_chief_agent_id"], "")

            # 4. sync_live_states skips None / non-dict entries cleanly
            st_sync = lr.create_empty_state(router_conversation_id="r-sync", artifact_dir=td)
            lr.upsert_agent(st_sync, agent_id="C1", role_id="chief_director", conversation_id="cid-s1")
            self.assertEqual(lr.sync_live_states(st_sync, [None, "bad", {"conversationId": "cid-s1", "state": "running"}], refresh_transcripts=False), 1)  # type: ignore[list-item]
            self.assertEqual(st_sync["agents"][0]["live_state"], "running")

            # 5. record_dispatch_started & record_agent_io tolerate None output/tool_calls/missing containers & string context_refs/artifacts
            ag_null = st_sync["agents"][0]
            ag_null["io_records"] = [None, {"output": None}]
            ag_null["tool_calls"] = None
            del ag_null["life_trajectory"]
            drec = lr.record_dispatch_started(st_sync, agent_id="C1", title="T1", input_from="u", input_prompt="go", context_refs="REF-SINGLE")  # type: ignore[arg-type]
            self.assertEqual(drec["input"]["context_refs"], ["REF-SINGLE"])
            ag_null["io_records"].append({"output": None})
            ag_null["tool_calls"] = None
            irec = lr.record_agent_io(st_sync, agent_id="C1", title="T1", input_from="u", input_prompt="go", output_to="u", output_verdict="DELIVERED", output_summary="ok", output_deliverable="body", context_refs="CTX-ONE", artifacts="a.md")  # type: ignore[arg-type]
            self.assertEqual(irec["input"]["context_refs"], ["CTX-ONE"])
            self.assertEqual(irec["output"]["artifacts"], ["a.md"])
            self.assertEqual(len(ag_null["life_trajectory"]), 1)

            # 6. complete_agent_rotation preserves custom context_limit_tokens (e.g. 256000) & handoff_threshold_pct
            st_rot = lr.create_empty_state(router_conversation_id="r-rot", artifact_dir=td)
            lr.upsert_agent(st_rot, agent_id="C1", role_id="chief_director", conversation_id="cid-r1", context_limit_tokens=256000)
            st_rot["agents"][0]["handoff_threshold_pct"] = 65
            lr.upsert_agent(st_rot, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            # 7 & 8. _validate_real_life_summary & audit_runtime_handoff tolerate non-numeric counts/pcts without ValueError
            bad_num_pkg = json.loads(json.dumps(gp))
            bad_num_pkg["life_summary"]["final_context_pct"] = "bad"
            bad_num_pkg["life_summary"]["total_tasks_handled"] = "NaN"
            bad_num_pkg["life_summary"]["total_audits_or_vetoes"] = True
            bad_num_pkg["life_trajectory_snapshot"] = [{"phase": "WORK", "summary": "s", "detail": "d", "context_pct": "oops"}]
            lr.audit_runtime_handoff(st_rot, handoff_id="HO-NUM", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=bad_num_pkg, auto_inject_blockers=False)
            lr.complete_agent_rotation(st_rot, handoff_id="HO-NUM", outgoing_agent_id="C1", incoming_agent_id="C2", incoming_conversation_id="cid-r2", life_summary=bad_num_pkg["life_summary"])
            c2 = next(a for a in st_rot["agents"] if a["agent_id"] == "C2")
            self.assertEqual(c2["context_limit_tokens"], 256000)
            self.assertEqual(c2["handoff_threshold_pct"], 65)

            # 9. harvest_transcript ignores JSON tool-like strings embedded in non-tool events (USER_INPUT/SYSTEM_MESSAGE/PLANNER_RESPONSE w/ empty tool_calls)
            tp_phantom = tmp / "phantom.jsonl"
            tp_phantom.write_text("\n".join([
                json.dumps({"type": "USER_INPUT", "text": 'Please mention {"name": "run_command"} here'}),
                json.dumps({"type": "SYSTEM_MESSAGE", "content": '{"tool_name": "edit_file"}'}),
                json.dumps({"type": "CHECKPOINT", "summary": '{"functionCall": "write_file"}'}),
                json.dumps({"type": "PLANNER_RESPONSE", "input_tokens": 5000, "thinking": '{"name": "search_web"}', "tool_calls": []}),
            ]) + "\n", encoding="utf-8")
            hv_p = lr.harvest_transcript(str(tp_phantom))
            self.assertEqual(hv_p["tool_calls"], [])

    def test_v12_12_fullmodule_auditor_fetcher_sync_and_runtime_hardening(self) -> None:
        """Regression suite for all v12.12 findings across handoff_auditor, paper_fetcher, sync_to_workspace, and live_runtime."""
        import importlib.util
        import handoff_auditor as ha
        from models import AgentInstance, AgentStatus, FetchedPaper, HandoffPackage, LifeSummary, LifeTrajectoryEvent

        # 1. handoff_auditor: ZWSP evasion, trajectory vague terms, provenance boundaries, bare '%', None/str containers, review_round validation
        out = AgentInstance("A1", "chief_director", "主", 1, AgentStatus.HANDOFF_AUDITING, 90000)
        aud = AgentInstance("A2", "handoff_auditor", "审", 1, AgentStatus.ACTIVE, 1000)

        def _pkg(**kw):
            base = dict(
                revision=1,
                verified_facts=[{"claim": "Acc 80%", "evidence": "a.py:10", "protocol": "seed=42, n=100"}],
                disputed_or_unverified=[{"item": "risk", "evidence": "AUD-1"}],
                open_hypotheses=[{"hypothesis": "h", "falsification_plan": "f"}],
                known_pitfalls_and_failures=[{"pitfall": "p", "evidence": "run.log", "prohibition": "no"}],
                exact_resume_breakpoint={"current_state": "Stage 1 running cleanly", "first_atomic_action": "Run check script now", "precheck_gate": "Verify sha256 hash", "blockers": "No open blockers now"},
                redline_checklist=[{"redline": "r1", "status": "ok"}, {"redline": "r2", "status": "ok"}, {"redline": "r3", "status": "ok"}],
                inter_agent_commitments=[{"peer": "B1", "item": "x", "status": "open"}],
                unresolved_blockers=[],
                life_trajectory_snapshot=[
                    LifeTrajectoryEvent("2026-01-01", "P1", "s1", "detailed event 1", 10.0),
                    LifeTrajectoryEvent("2026-01-02", "P2", "s2", "detailed event 2", 30.0),
                    LifeTrajectoryEvent("2026-01-03", "P3", "s3", "detailed event 3", 70.0),
                ],
                life_summary=LifeSummary(["c1"], ["d1"], ["m1"], ["a1", "a2"], 70.0, 1, 1),
            )
            base.update(kw)
            return HandoffPackage(**base)

        r_zw = ha.audit_handoff_package(_pkg(verified_facts=[{"claim": "效\u200b果不错 80%", "evidence": "a.py", "protocol": "seed=42"}]), out, aud)
        self.assertIn("效果不错", r_zw.vague_terms_detected)
        r_tr = ha.audit_handoff_package(_pkg(life_trajectory_snapshot=[
            LifeTrajectoryEvent("2026-01-01", "P1", "s1", "这个实验效果不错 very good", 10.0),
            LifeTrajectoryEvent("2026-01-02", "P2", "s2", "detailed event 2", 30.0),
            LifeTrajectoryEvent("2026-01-03", "P3", "s3", "detailed event 3", 70.0),
        ]), out, aud)
        self.assertIn("效果不错", r_tr.vague_terms_detected)
        for fake_ev in ("EVAL1", "PROTOCOL2", "WHO-1", "FRAUD-9", "OVERKILL-1", "SUBTASK-1", "level1", "ML2", "ALL1", "CELL3"):
            self.assertIsNone(ha.PROVENANCE_PATTERN.search(fake_ev), fake_ev)
        for good_ev in ("a.py", "a.py:10", "a.py#L10", "L10", "#L10", "line 12", "opt2", "seed=42", "avg@16", "AUD-1", "LOG-001", "HO-1", "TASK-1", "PAPER-1", "CP-001", "KILL-1", "REWIND-1", "EXP-1", "IDEA-02", "POSTMORTEM_IDEA02_KILL1", "sha256:12345678", "arXiv:2501.12345"):
            self.assertIsNotNone(ha.PROVENANCE_PATTERN.search(good_ev), good_ev)
        self.assertIsNone(ha.PROTOCOL_QUANT_PATTERN.search("approx %"))
        self.assertIsNotNone(ha.PROTOCOL_QUANT_PATTERN.search("82.5%"))
        for fname, exp_gate, exp_verdict in (
            ("verified_facts", "G1", "REJECT"),
            ("disputed_or_unverified", "G1", "REJECT"),
            ("open_hypotheses", "G1", "REJECT"),
            ("known_pitfalls_and_failures", "G3", "REJECT"),
            ("redline_checklist", "G5", "REJECT"),
            ("inter_agent_commitments", "G7", "PASS"),  # G7 weight=8 non-redline -> score 92/100 PASS with G7 failed
        ):
            res_n = ha.audit_handoff_package(_pkg(**{fname: None}), out, aud)
            self.assertFalse(next(g for g in res_n.gate_scores if g.gate_id == exp_gate).passed, fname)
            self.assertEqual(res_n.verdict.value, exp_verdict, fname)
        r_str = ha.audit_handoff_package(_pkg(verified_facts="a string of chars"), out, aud)
        self.assertFalse(next(g for g in r_str.gate_scores if g.gate_id == "G1").passed)
        out_nt = AgentInstance("A1", "chief_director", "主", 1, AgentStatus.HANDOFF_AUDITING, 90000, tasks=None)  # type: ignore[arg-type]
        self.assertEqual(ha.audit_handoff_package(_pkg(), out_nt, aud).verdict.value, "PASS")
        with self.assertRaises(ValueError):
            ha.audit_handoff_package(_pkg(), out, aud, review_round=0)
        with self.assertRaises(ValueError):
            ha.audit_handoff_package(_pkg(), out, aud, review_round=True)  # type: ignore[arg-type]

        # 2. paper_fetcher: strict ARXIV_ID_RE, false-ACCEPTED guards, 0-byte & contradictory venue grounding checks
        for bad_id in ("https://github.com/1234567", "foo/1234567", "2501.123456789", "9999.00001", "2513.00001"):
            with self.assertRaises(ValueError, msg=bad_id):
                pf.normalize_arxiv_id(bad_id)
        for good_id in ("https://arxiv.org/abs/2501.12345v2", "arXiv:cs/0601001", "cs.LG/0601001", "hep-th/9901001", "2501.0001"):
            self.assertTrue(pf.normalize_arxiv_id(good_id))
        for kw in (
            dict(journal_ref="Not yet accepted at ICML 2025"),
            dict(journal_ref="Draft for NeurIPS 2026"),
            dict(journal_ref="Unpublished manuscript"),
            dict(journal_ref="Declined at ICLR 2025"),
            dict(comment="Accepted at NeurIPS 2024. Retracted by authors."),
            dict(comment="Code will be published at https://github.com/foo/bar"),
            dict(comment="Model weights published at HuggingFace"),
            dict(comment="Reproducing ICML 2024 baseline results"),
            dict(comment="Baseline from CVPR 2024"),
            dict(comment="Target venue: ICLR 2026"),
            dict(comment="Prepared for NeurIPS 2026"),
            dict(comment="Follow-up to ACL 2024"),
            dict(comment="If accepted at ICML 2026, code will be released"),
            dict(comment="Awaiting acceptance at NeurIPS 2026"),
            dict(doi="https://doi.org/10.48550/arXiv.2501.00001"),
            dict(doi="10.5281/zenodo.1234567"),
            dict(doi="10.1101/2025.01.01.123456"),
            dict(doi="10.2139/ssrn.1234567"),
            dict(doi="10.21203/rs.3.rs-1234567/v1"),
            dict(doi="10.17605/OSF.IO/ABCDE"),
        ):
            self.assertNotEqual(pf.infer_acceptance_from_arxiv(**kw)["acceptance_status"], "ACCEPTED", str(kw))
        # Genuine acceptance with GitHub code link must still be ACCEPTED
        self.assertEqual(
            pf.infer_acceptance_from_arxiv(comment="Accepted at NeurIPS 2025. Code published at https://github.com/foo/bar")["acceptance_status"],
            "ACCEPTED",
        )

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            z = tmp / "empty.txt"
            z.write_bytes(b"")
            ok_z, _ = pf.verify_paper_grounding(
                FetchedPaper("P0", "2501.00001", "T", ["A"], "V", "u", "p", str(z), hashlib.sha256(b"").hexdigest(), 0, "b", acceptance_status="PREPRINT_UNREVIEWED", accepted_venue="preprint"),
                require_acceptance_verified=True,
            )
            self.assertFalse(ok_z)
            nz = tmp / "ok.txt"
            nz.write_bytes(b"hello")
            ok_c, _ = pf.verify_paper_grounding(
                FetchedPaper("P1", "2501.00001", "T", ["A"], "V", "u", "p", str(nz), hashlib.sha256(b"hello").hexdigest(), 5, "b", acceptance_status="ACCEPTED", accepted_venue="未接收（仅 arXiv 预印本）"),
                require_acceptance_verified=True,
            )
            self.assertFalse(ok_c)

            # 3. sync_to_workspace rejects missing & duplicate SKILL.md manifests
            spec = importlib.util.spec_from_file_location("sync_v12_12", REPO_ROOT / "scripts" / "sync_to_workspace.py")
            sync_mod = importlib.util.module_from_spec(spec)
            assert spec and spec.loader
            spec.loader.exec_module(sync_mod)
            empty_dir = tmp / "no_skill"
            empty_dir.mkdir()
            with self.assertRaises(RuntimeError) as ctx_ms:
                sync_mod.verify_source_against_skill_md(empty_dir)
            self.assertIn("SKILL_MANIFEST_MISSING", str(ctx_ms.exception))
            dup_dir = tmp / "dup_skill"
            dup_dir.mkdir()
            (dup_dir / "SKILL.md").write_text(
                "| `models.py` | `models.py` | 1 | `000000000000` |\n| `models.py` | `models.py` | 1 | `000000000000` |\n",
                encoding="utf-8",
            )
            with self.assertRaises(RuntimeError) as ctx_dup:
                sync_mod.verify_source_against_skill_md(dup_dir)
            self.assertIn("SKILL_MANIFEST_DUPLICATE", str(ctx_dup.exception))

            # 4. live_runtime: retire dead blocked, emergency_stop skips None, rewind blank kill_criteria blocked, advance/conclude skip None audits
            lr.set_base_dir(tmp)
            st_e = lr.create_empty_state(router_conversation_id="r-e", artifact_dir=td)
            st_e["agents"] = [None]  # type: ignore[list-item]
            lr.emergency_stop(st_e, reason="stop")
            st_r = lr.create_empty_state(router_conversation_id="r-r", artifact_dir=td)
            st_r["research_stage"] = "CODE_IMPL"
            lr.upsert_agent(st_r, agent_id="CA1", role_id="code_auditor", experiment_id="EXP-1", conversation_id="cid-ca1")
            lr.emergency_stop(st_r, reason="freeze")
            st_r["global_frozen"] = False
            lr.upsert_agent(st_r, agent_id="AR1", role_id="archivist_scribe", conversation_id="cid-ar1")
            with self.assertRaises(RuntimeError) as ctx_rd:
                lr.retire_completed_agent(st_r, agent_id="CA1", archivist_agent_id="AR1", life_summary={"core_contributions": ["c"], "mistakes_and_reflections": ["m"], "advice_to_successor": ["a"]})
            self.assertIn("AGENT_INACTIVE_OR_KILLED", str(ctx_rd.exception))
            with self.assertRaises(ValueError) as ctx_bkc:
                lr.rewind_stage(st_r, "IDEA_DESIGN", reason="test", killed_idea={"idea_id": "I-1", "root_cause_analysis": "r", "do_not_repeat_lessons": ["l"], "triggered_kill_criteria": ["   "], "empirical_metrics_summary": "   "})
            self.assertIn("POSTMORTEM_INCOMPLETE", str(ctx_bkc.exception))
            st_na = lr.create_empty_state(router_conversation_id="r-na", artifact_dir=td)
            st_na["research_stage"] = "SURVEY"
            st_na["audits"] = [None]  # type: ignore[list-item]
            with self.assertRaises(RuntimeError) as ctx_adv:
                lr.advance_stage(st_na, "IDEA_DESIGN")
            self.assertIn("STAGE_EXIT_AUDIT_PASS_REQUIRED", str(ctx_adv.exception))
            st_na["research_stage"] = "VERIFY_CONCLUDE"
            with self.assertRaises(RuntimeError) as ctx_con:
                lr.conclude_research(st_na, summary="x")
            self.assertIn("STAGE5_DUAL_GATE_INCOMPLETE", str(ctx_con.exception))

    def test_v12_13_endtoend_unicode_acceptance_none_agents_and_payload_guards(self) -> None:
        """Regression suite for v12.13 NFKC evasion, tricky acceptance phrasings, None-agent resilience, and invalid paper payload."""
        import handoff_auditor as ha
        from models import AgentInstance, AgentStatus, HandoffPackage, LifeSummary, LifeTrajectoryEvent

        # 1. Fullwidth Unicode evasion in handoff_auditor
        out = AgentInstance("A1", "chief_director", "主", 1, AgentStatus.HANDOFF_AUDITING, 90000)
        aud = AgentInstance("A2", "handoff_auditor", "审", 1, AgentStatus.ACTIVE, 1000)
        pkg_fw = HandoffPackage(
            revision=1,
            verified_facts=[{"claim": "ｌｏｏｋｓ ｇｏｏｄ 80%", "evidence": "a.py", "protocol": "seed=42"}],
            disputed_or_unverified=[{"item": "r", "evidence": "AUD-1"}],
            open_hypotheses=[{"hypothesis": "h", "falsification_plan": "f"}],
            known_pitfalls_and_failures=[{"pitfall": "p", "evidence": "a.log", "prohibition": "no"}],
            exact_resume_breakpoint={"current_state": "Stage 1 running cleanly", "first_atomic_action": "Do next check safely", "precheck_gate": "Check sha256 hash", "blockers": "No open blockers now"},
            redline_checklist=[{"redline": "r1", "status": "ok"}, {"redline": "r2", "status": "ok"}, {"redline": "r3", "status": "ok"}],
            inter_agent_commitments=[{"peer": "B1", "item": "x", "status": "open"}],
            unresolved_blockers=[],
            life_trajectory_snapshot=[
                LifeTrajectoryEvent("2026-01-01", "P1", "s1", "detailed event 1", 10.0),
                LifeTrajectoryEvent("2026-01-02", "P2", "s2", "detailed event 2", 30.0),
                LifeTrajectoryEvent("2026-01-03", "P3", "s3", "detailed event 3", 70.0),
            ],
            life_summary=LifeSummary(["c1"], ["d1"], ["m1"], ["a1", "a2"], 70.0, 1, 1),
        )
        r_fw = ha.audit_handoff_package(pkg_fw, out, aud)
        self.assertIn("looks good", r_fw.vague_terms_detected)

        # 2. paper_fetcher tricky non-accepted phrasings
        for kw, bad_exp in (
            (dict(comment="No acceptance at ICML 2025"), "ACCEPTED"),
            (dict(comment="Accepted with major revision at ICLR 2026"), "ACCEPTED"),
            (dict(comment="Conditionally accepted at NeurIPS 2025"), "ACCEPTED"),
            (dict(comment="Paper for ICLR 2026"), "ACCEPTED"),
            (dict(journal_ref="Technical report 2025"), "ACCEPTED"),
            (dict(journal_ref="Working paper 2025"), "ACCEPTED"),
        ):
            self.assertNotEqual(pf.infer_acceptance_from_arxiv(**kw)["acceptance_status"], bad_exp, str(kw))

        # 3. live_runtime None-agent resilience across sanitize/adopt/resume/load_state/advance_stage + register_paper payload guard
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            for fn in ("sanitize", "adopt", "resume", "load", "advance"):
                st = lr.create_empty_state(router_conversation_id="r-1", artifact_dir=td)
                st["agents"] = [None]  # type: ignore[list-item]
                if fn == "sanitize":
                    lr.sanitize_stage_agents(st)
                elif fn == "adopt":
                    lr.adopt_workspace_in_new_session(st, router_conversation_id="r-2", live_subagents=[None, "bad"])  # type: ignore[list-item]
                elif fn == "resume":
                    lr.resume_ecosystem(st)
                elif fn == "load":
                    lr.save_state(st)
                    lr.load_state(auto_sanitize=True)
                elif fn == "advance":
                    lr.advance_stage(st, "SURVEY")
                self.assertEqual(st["agents"], [] if fn != "load" else [None])

            st_p = lr.create_empty_state(router_conversation_id="r-p", artifact_dir=td)
            for bad_p in (None, "not-a-dict", 123):
                with self.assertRaises(ValueError) as ctx_bp:
                    lr.register_paper(st_p, bad_p)
                self.assertIn("INVALID_PAPER_PAYLOAD", str(ctx_bp.exception))

    def test_v12_14_comment_fp_self_archive_upsert_killed_and_none_resilience(self) -> None:
        """Regression suite for v12.14 arXiv comment FP elimination, self-archive lock, upsert live_state lock, bad limit, and None-entry resilience."""
        # 1. paper_fetcher: 13 real-world non-accepted comments blocked, 12 accepted comments preserved
        for kw in (
            dict(comment="This manuscript is intended for ICLR 2026"),
            dict(comment="Comments on ICLR 2025 paper"),
            dict(comment="Response to NeurIPS 2025 reviewers"),
            dict(comment="Errata for ICML 2024"),
            dict(comment="Corrigendum to NeurIPS 2024"),
            dict(comment="Appendix for ICLR 2026"),
            dict(comment="Supplementary material for CVPR 2025"),
            dict(comment="Originally posted for NeurIPS 2025"),
            dict(comment="Tutorial at ICML 2025"),
            dict(comment="Keynote talk at NeurIPS 2025"),
            dict(comment="Extended abstract, NeurIPS 2025"),
            dict(comment="Preliminary report for ICML 2026"),
            dict(comment="10 pages. Inspired by ICLR 2025."),
        ):
            self.assertNotEqual(pf.infer_acceptance_from_arxiv(**kw)["acceptance_status"], "ACCEPTED", str(kw))
        for kw in (
            dict(comment="Accepted at ICLR 2025 (Oral presentation)"),
            dict(comment="Published as a conference paper at ICLR 2025"),
            dict(comment="Accepted by AAAI 2026 (Oral)"),
            dict(comment="Camera-ready version for NeurIPS 2025"),
            dict(comment="To appear at CVPR 2026"),
            dict(comment="v1: preprint; v2: accepted at ICML 2025"),
            dict(comment="Code and benchmark released; paper accepted at ACL 2025"),
            dict(comment="Forthcoming in JMLR 2025"),
            dict(comment="In press at Nature 2025"),
            dict(comment="Will appear in TMLR 2025"),
            dict(comment="15 pages, 8 figures, ICML 2025"),
            dict(comment="NeurIPS 2025 Spotlight"),
        ):
            self.assertEqual(pf.infer_acceptance_from_arxiv(**kw)["acceptance_status"], "ACCEPTED", str(kw))

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            gp = _good_handoff_pkg()

            # 2. harvest_transcript rejects invalid/bool context_limit_tokens by falling back to 512000 (model-adaptive default)
            tp = tmp / "t.jsonl"
            tp.write_text('{"type":"PLANNER_RESPONSE","input_tokens":5000,"output_tokens":100}\n', encoding="utf-8")
            for bad_lim in (0, -1, True):
                hv = lr.harvest_transcript(str(tp), context_limit_tokens=bad_lim)  # type: ignore[arg-type]
                self.assertEqual(hv["context_pct"], round(5100 / 512000 * 100.0, 1))

            # 3. upsert_agent forbids setting live_state='killed'/'archived' directly; rotation forbids archivist self-archiving
            st_sa = lr.create_empty_state(router_conversation_id="r-sa", artifact_dir=td)
            lr.upsert_agent(st_sa, agent_id="AR1", role_id="archivist_scribe", conversation_id="cid-ar1")
            lr.upsert_agent(st_sa, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            with self.assertRaises(ValueError) as ctx_ls:
                lr.upsert_agent(st_sa, agent_id="AR1", role_id="archivist_scribe", live_state="killed")
            self.assertIn("INVALID_LIVE_STATE", str(ctx_ls.exception))
            lr.audit_runtime_handoff(st_sa, handoff_id="HO-AR1", outgoing_agent_id="AR1", incoming_label="AR2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            with self.assertRaises(ValueError) as ctx_sa:
                lr.complete_agent_rotation(st_sa, handoff_id="HO-AR1", outgoing_agent_id="AR1", incoming_agent_id="AR2", incoming_conversation_id="cid-ar2", life_summary=gp["life_summary"], archivist_agent_id="AR1")
            self.assertIn("ZERO_SELF_ARCHIVE_VIOLATION", str(ctx_sa.exception))

            # 4. Systematic None-entry resilience across all core runtime helpers
            st_n = lr.create_empty_state(router_conversation_id="r-n", artifact_dir=td)
            st_n["research_stage"] = "CODE_IMPL"
            st_n["logs"] = [None]  # type: ignore[list-item]
            st_n["checkpoints"] = [None]  # type: ignore[list-item]
            st_n["agents"] = [None]  # type: ignore[list-item]
            st_n["papers"] = [None]  # type: ignore[list-item]
            st_n["killed_ideas"] = [None]  # type: ignore[list-item]
            st_n["audits"] = [None]  # type: ignore[list-item]
            st_n["experiments"] = [None, {"exp_id": "EXP-1", "name": "E", "status": "DESIGNING", "iteration": 1}]  # type: ignore[list-item]
            pdf = tmp / "p.pdf"
            pb = b"%PDF-1.7\nbody\n"
            pdf.write_bytes(pb)
            lr.register_paper(st_n, {"paper_id": "   ", "arxiv_id": "2501.00001", "title": "T", "local_path": str(pdf), "sha256": hashlib.sha256(pb).hexdigest(), "size_bytes": len(pb), "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2025"})
            lr.append_log(st_n, category="SYS", action="A", actor_label="a", target_label="t", detail="d")
            lr.create_checkpoint(st_n, label="cp")
            self.assertEqual(lr.get_active_postmortem_refs(st_n), [])
            self.assertEqual(lr.get_active_postmortem_brief(st_n), [])
            lr.upsert_agent(st_n, agent_id="CA1", role_id="code_auditor", experiment_id="EXP-1", conversation_id="cid-ca1")
            lr.kill_experiment(st_n, "EXP-1", reason="r", postmortem={"kill_id": "K1", "idea_id": "I1"})
            st_n["experiments"].append({"exp_id": "EXP-2", "name": "E2", "status": "DESIGNING", "iteration": 1})
            lr.upsert_agent(st_n, agent_id="CA2", role_id="code_auditor", experiment_id="EXP-2", conversation_id="cid-ca2")
            lr.upsert_agent(st_n, agent_id="RE2", role_id="research_engineer", experiment_id="EXP-2", conversation_id="cid-re2")
            lr.register_audit(st_n, audit_id="AUD-N1", auditor_agent_id="CA2", target_subject="c", audit_type="CODE_AUDIT", verdict="PASS", summary="ok")
            lr.record_dispatch_started(st_n, agent_id="RE2", title="t", input_from="c", input_prompt="p POSTMORTEM")
            lr.record_agent_io(st_n, agent_id="RE2", title="t", input_from="c", input_prompt="p", output_to="c", output_verdict="DELIVERED", output_summary="s", output_deliverable="d")

    def test_v12_15_redos_whitespace_self_audit_principle_and_stage5_type(self) -> None:
        """Regression suite for v12.15 ReDoS elimination, whitespace self-audit guards, accepted-in-principle, blank paper_id, None killed_ideas, Stage 5 trimmed audit_type, and trimmed rotation cid."""
        import time
        import handoff_auditor as ha
        from models import AgentInstance, AgentStatus, HandoffPackage, LifeSummary, LifeTrajectoryEvent

        # 1. ReDoS guard on PROTOCOL_QUANT_PATTERN (<0.05s on 5000 digits)
        t0 = time.perf_counter()
        self.assertIsNone(ha.PROTOCOL_QUANT_PATTERN.search("1" * 5000 + "abc"))
        self.assertLess(time.perf_counter() - t0, 0.05)

        # 2. paper_fetcher: "Accepted in principle" must NOT be ACCEPTED
        self.assertEqual(
            pf.infer_acceptance_from_arxiv(comment="Accepted in principle at NeurIPS 2025")["acceptance_status"],
            "UNDER_REVIEW",
        )

        # 3. handoff_auditor whitespace-padded self-audit blocked
        gp = _good_handoff_pkg()
        pkg_min = HandoffPackage(
            1, gp["verified_facts"], gp["disputed_or_unverified"], gp["open_hypotheses"],
            gp["known_pitfalls_and_failures"], gp["exact_resume_breakpoint"], gp["redline_checklist"],
            gp["inter_agent_commitments"], [],
            [LifeTrajectoryEvent("2026-01-01", "P1", "s1", "detailed event 1", 10.0),
             LifeTrajectoryEvent("2026-01-02", "P2", "s2", "detailed event 2", 30.0),
             LifeTrajectoryEvent("2026-01-03", "P3", "s3", "detailed event 3", 70.0)],
            LifeSummary(["c1"], ["d1"], ["m1"], ["a1", "a2"], 70.0, 1, 1),
        )
        with self.assertRaises(ValueError):
            ha.audit_handoff_package(
                pkg_min,
                AgentInstance(" A1 ", "chief_director", "主", 1, AgentStatus.HANDOFF_AUDITING, 90000),
                AgentInstance("A1", "handoff_auditor", "审", 1, AgentStatus.ACTIVE, 1000),
            )

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)

            # 4. register_paper blank paper_id generates a valid non-blank PAPER-* id
            pdf = tmp / "p.pdf"
            pb = b"%PDF-1.7\nbody\n"
            pdf.write_bytes(pb)
            st = lr.create_empty_state(router_conversation_id="r1", artifact_dir=td)
            rec = lr.register_paper(st, {"paper_id": "   ", "arxiv_id": "2501.00001", "title": "T", "local_path": str(pdf), "sha256": hashlib.sha256(pb).hexdigest(), "size_bytes": len(pb), "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2025"})
            self.assertTrue(rec["paper_id"].startswith("PAPER-"))

            # 5. record_dispatch_started survives killed_ideas=[None]
            st2 = lr.create_empty_state(router_conversation_id="r2", artifact_dir=td)
            st2["research_stage"] = "IDEA_DESIGN"
            st2["killed_ideas"] = [None]  # type: ignore[list-item]
            lr.upsert_agent(st2, agent_id="TA1", role_id="theory_architect", conversation_id="cid-ta1")
            lr.record_dispatch_started(st2, agent_id="TA1", title="t", input_from="c", input_prompt="go")

            # 6. Stage 5 whitespace-padded audit_type works cleanly for Gate 1 dispatch and Gate 2 conclude
            st5 = lr.create_empty_state(router_conversation_id="r5", artifact_dir=td)
            st5["research_stage"] = "VERIFY_CONCLUDE"
            lr.upsert_agent(st5, agent_id="RV1", role_id="result_verifier", conversation_id="cid-rv1")
            lr.upsert_agent(st5, agent_id="PW1", role_id="paper_writer", conversation_id="cid-pw1")
            lr.register_audit(st5, audit_id="A-G1", auditor_agent_id="RV1", target_subject="logs", audit_type="RESULT_VERIFICATION ", verdict="PASS", summary="ok")
            lr.record_dispatch_started(st5, agent_id="PW1", title="write", input_from="c", input_prompt="write paper")
            lr.register_audit(st5, audit_id="A-G2", auditor_agent_id="RV1", target_subject="ms", audit_type=" FINAL_MANUSCRIPT_AUDIT ", verdict="PASS", summary="ok")
            lr.conclude_research(st5, summary="done", require_external_expert_approval=False)

            # 7. Whitespace-padded conversation_id self-audit blocked in register_audit & audit_runtime_handoff
            st_ws = lr.create_empty_state(router_conversation_id="r-ws", artifact_dir=td)
            st_ws["research_stage"] = "SURVEY"
            lr.upsert_agent(st_ws, agent_id="S1", role_id="survey_synthesizer", conversation_id="cid-same")
            st_ws["agents"].append({"agent_id": "BI1", "role_id": "baseline_inspector", "role_name": "纠", "generation": 1, "status": "ACTIVE", "live_state": "idle", "conversation_id": " cid-same "})
            with self.assertRaises(ValueError):
                lr.register_audit(st_ws, audit_id="AUD-WS", auditor_agent_id="BI1", target_agent_id="S1", target_subject="s", audit_type="BASELINE_INSPECTION", verdict="PASS", summary="ok")
            st_ws["agents"].append({"agent_id": "HO1", "role_id": "handoff_auditor", "role_name": "交", "generation": 1, "status": "ACTIVE", "live_state": "idle", "conversation_id": " cid-same "})
            with self.assertRaises(ValueError):
                lr.audit_runtime_handoff(st_ws, handoff_id="HO-WS", outgoing_agent_id="S1", incoming_label="S2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)

            # 8. complete_agent_rotation stores stripped incoming_conversation_id
            st_sp = lr.create_empty_state(router_conversation_id="r-sp", artifact_dir=td)
            lr.upsert_agent(st_sp, agent_id="C1", role_id="chief_director", conversation_id="cid-c1")
            lr.upsert_agent(st_sp, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-ho1")
            lr.audit_runtime_handoff(st_sp, handoff_id="HO-SP", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=gp, auto_inject_blockers=False)
            lr.complete_agent_rotation(st_sp, handoff_id="HO-SP", outgoing_agent_id="C1", incoming_agent_id="C2", incoming_conversation_id=" cid-c2 ", life_summary=gp["life_summary"])
            self.assertEqual(next(a for a in st_sp["agents"] if a["agent_id"] == "C2")["conversation_id"], "cid-c2")

    def test_v12_16_resolved_str_false_kill_pm_type_cid_trim_and_none_cp_ho(self) -> None:
        """Regression suite for v12.16 strict resolved bool, kill_experiment non-dict postmortem, trimmed cids, and None checkpoint/handoff entries."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)

            # 1. kill_experiment rejects non-dict postmortem with ValueError (not AttributeError)
            st = lr.create_empty_state(router_conversation_id="r1", artifact_dir=td)
            st["research_stage"] = "EXP_EXECUTION"
            lr.register_experiment(st, exp_id="EXP-1", name="E1")
            with self.assertRaises(ValueError) as ctx_pm:
                lr.kill_experiment(st, "EXP-1", reason="bad", postmortem="not-a-dict")  # type: ignore[arg-type]
            self.assertIn("POSTMORTEM_INVALID", str(ctx_pm.exception))

            # 2. findings=[{"resolved": "false"}] MUST NOT clear VETO_BLOCKER (strict bool is True)
            st_f = lr.create_empty_state(router_conversation_id="rf", artifact_dir=td)
            st_f["research_stage"] = "SURVEY"
            lr.upsert_agent(st_f, agent_id="BI1", role_id="baseline_inspector", conversation_id="cid-bi1")
            lr.register_audit(st_f, audit_id="AUD-F1", auditor_agent_id="BI1", target_subject="s", audit_type="BASELINE_INSPECTION", verdict="VETO_BLOCKER", summary="bad", findings=[{"severity": "BLOCKER", "resolved": "false"}])
            self.assertEqual([a["audit_id"] for a in lr.get_unresolved_stage_vetoes(st_f, "SURVEY")], ["AUD-F1"])
            st_f["audits"][0]["findings"][0]["resolved"] = True
            self.assertEqual(lr.get_unresolved_stage_vetoes(st_f, "SURVEY"), [])

            # 3. upsert_agent, sync_live_states, and adopt_workspace_in_new_session trim conversation_id whitespace
            st_u = lr.create_empty_state(router_conversation_id="ru", artifact_dir=td)
            ag_u = lr.upsert_agent(st_u, agent_id="C1", role_id="chief_director", conversation_id=" cid-trim ")
            self.assertEqual(ag_u["conversation_id"], "cid-trim")
            self.assertEqual(lr.sync_live_states(st_u, [{"conversationId": " cid-trim ", "state": "running"}], refresh_transcripts=False), 1)
            self.assertEqual(ag_u["live_state"], "running")
            lr.adopt_workspace_in_new_session(st_u, router_conversation_id="new-r", live_subagents=[{"conversationId": " cid-trim "}])
            self.assertEqual([a["agent_id"] for a in st_u["agents"]], ["C1"])

            # 4. rollback_checkpoint, complete_agent_rotation, and audit_runtime_handoff tolerate None items in checkpoints/handoffs
            cp = lr.create_checkpoint(st_u, label="ok")
            st_u["checkpoints"].insert(0, None)  # type: ignore[list-item]
            lr.rollback_checkpoint(st_u, cp["checkpoint_id"])
            st_hr = lr.create_empty_state(router_conversation_id="rhr", artifact_dir=td)
            st_hr["handoffs"] = [None]  # type: ignore[list-item]
            with self.assertRaises(PermissionError):
                lr.complete_agent_rotation(st_hr, handoff_id="HO-1", outgoing_agent_id="C1", incoming_agent_id="C2", incoming_conversation_id="c2", life_summary={"core_contributions": ["c"], "mistakes_and_reflections": ["m"], "advice_to_successor": ["a"]})
            lr.upsert_agent(st_hr, agent_id="C1", role_id="chief_director", conversation_id="c1")
            lr.upsert_agent(st_hr, agent_id="HO1", role_id="handoff_auditor", conversation_id="h1")
            res_ho = lr.audit_runtime_handoff(st_hr, handoff_id="HO-1", outgoing_agent_id="C1", incoming_label="C2", auditor_agent_id="HO1", pkg_dict=_good_handoff_pkg(), auto_inject_blockers=False)
            self.assertEqual(res_ho["verdict"], "PASS")

    def test_v12_17_model_adaptive_512k_limit_and_explicit_ctx_ui(self) -> None:
        """Verify 512K default context limit for Gemini 4 Neon/Carbon/Hydrogen/Helium, 128K for tiered/gpt-oss, and explicit used/total token UI."""
        from models import AgentInstance, AgentStatus, DEFAULT_CONTEXT_LIMIT_TOKENS

        self.assertEqual(DEFAULT_CONTEXT_LIMIT_TOKENS, 512_000)
        self.assertEqual(AgentInstance("A", "chief_director", "主", 1, AgentStatus.ACTIVE, 51200).context_limit_tokens, 512_000)
        for m in ("gemini-4-neon-xhigh", "gemini-4-carbon-high", "gemini-4-hydrogen-xhigh", "gemini-helium-xhigh", "Gemini 4 Neon", ""):
            self.assertEqual(lr.resolve_context_limit_tokens(m), 512_000, m)
        for m in ("gemini-4-hydrogen-tiered-high", "gpt-oss-120b-medium"):
            self.assertEqual(lr.resolve_context_limit_tokens(m), 128_000, m)
        self.assertEqual(lr.resolve_context_limit_tokens("gemini-4-neon-xhigh", override=256_000), 256_000)

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            tp_neon = tmp / "neon.jsonl"
            tp_neon.write_text(json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-xhigh", "input_tokens": 245357, "output_tokens": 0}) + "\n", encoding="utf-8")
            hv_n = lr.harvest_transcript(str(tp_neon))
            self.assertEqual(hv_n["context_limit_tokens"], 512_000)
            self.assertEqual(hv_n["context_pct"], round(245357 / 512_000 * 100.0, 1))

            tp_tier = tmp / "tier.jsonl"
            tp_tier.write_text(json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-tiered-high", "input_tokens": 64000, "output_tokens": 0}) + "\n", encoding="utf-8")
            hv_t = lr.harvest_transcript(str(tp_tier))
            self.assertEqual(hv_t["context_limit_tokens"], 128_000)
            self.assertEqual(hv_t["context_pct"], 50.0)

            st = lr.create_empty_state(router_conversation_id="r1", artifact_dir=td)
            ag_n = lr.upsert_agent(st, agent_id="C1", role_id="chief_director", conversation_id="cid-n", transcript_uri=str(tp_neon))
            self.assertEqual(ag_n["context_limit_tokens"], 512_000)
            self.assertLess(ag_n["context_pct"], 50.0)
            self.assertEqual(ag_n["status"], "ACTIVE")

            ag_t = lr.upsert_agent(st, agent_id="HO1", role_id="handoff_auditor", conversation_id="cid-t", transcript_uri=str(tp_tier))
            self.assertEqual(ag_t["context_limit_tokens"], 128_000)
            self.assertEqual(ag_t["context_pct"], 50.0)

    def test_v12_18_codex_external_expert_and_runtime_api(self) -> None:
        """Verify Codex external_expert CLI builder, JSONL parser, secret skip, frozen lock, advisory isolation, resume mode, and report persistence."""
        import subprocess
        import external_expert as ee

        # 1. Fresh vs resume command flags (read-only on fresh; resume omits -s/--color/-C; defaults gpt-6.3-astra/max)
        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            out_f = tmp / "last.txt"
            cmd_new = ee.build_codex_command(codex_bin="codex.exe", model="gpt-6.3-astra", effort="max", workdir=tmp, output_file=out_f)
            self.assertIn("gpt-6.3-astra", cmd_new)
            self.assertIn("model_reasoning_effort=max", cmd_new)
            self.assertIn("read-only", cmd_new)
            cmd_res = ee.build_codex_command(codex_bin="codex.exe", model="gpt-6.3-astra", effort="max", workdir=tmp, output_file=out_f, resume_session_id="01a28f39-9aeb-76c2-b179-0aab900a6489")
            self.assertEqual(cmd_res[1:4], ["--search", "exec", "resume"])
            self.assertEqual(cmd_new[1:3], ["--search", "exec"])
            self.assertNotIn("-s", cmd_res)
            self.assertNotIn("--color", cmd_res)
            self.assertNotIn("-C", cmd_res)
            with self.assertRaises(ValueError):
                ee.build_codex_command(codex_bin="codex.exe", model="-bad", effort="max", workdir=tmp, output_file=out_f)
            with self.assertRaises(ValueError):
                ee.build_codex_command(codex_bin="codex.exe", model="gpt-6.3-astra", effort="bogus", workdir=tmp, output_file=out_f)
            with self.assertRaises(ValueError):
                ee.build_codex_command(codex_bin="codex.exe", model="gpt-6.3-astra", effort="max", workdir=tmp, output_file=out_f, resume_session_id="--last")

            # 2. Secret file filter skips auth.json / .env / *.key
            secret_f = tmp / "auth.json"
            secret_f.write_text('{"token":"SUPER_SECRET"}', encoding="utf-8")
            plan_f = tmp / "plan.md"
            plan_f.write_text("# Plan\nseed=42\n", encoding="utf-8")
            prompt, skipped = ee.build_expert_prompt(
                kind="PLAN_REVIEW", title="Review Plan", question="Check fairness",
                attached_files=[str(secret_f), str(plan_f)], workdir=tmp,
            )
            self.assertNotIn("SUPER_SECRET", prompt)
            self.assertIn("seed=42", prompt)
            self.assertTrue(any("auth.json" in s for s in skipped))

            # 3. Real Codex JSONL parser (matches captured codex-cli 0.177.1 event schema)
            fake_jsonl = "\n".join([
                json.dumps({"type": "thread.started", "thread_id": "11111111-2222-3333-4444-555555555555"}),
                json.dumps({"type": "turn.started"}),
                json.dumps({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "发现 1 个隐患\nVERDICT: ADVISORY_CONCERNS", "phase": "final_answer"}}),
                json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1200, "cached_input_tokens": 800, "output_tokens": 150, "reasoning_output_tokens": 90}}),
            ])
            parsed = ee.parse_codex_jsonl(fake_jsonl)
            self.assertEqual(parsed["session_id"], "11111111-2222-3333-4444-555555555555")
            self.assertEqual(parsed["usage"]["output_tokens"], 150)
            self.assertEqual(ee.infer_advisory_verdict("PLAN_REVIEW", parsed["text"]), "ADVISORY_CONCERNS")
            self.assertEqual(ee.infer_advisory_verdict("IDEA_DISCUSSION", "思路有意思但缺乏反例分析"), "DISCUSSION_NOTE")

            # 4. live_runtime.consult_external_expert integrates cleanly, persists md+json, keeps state['audits'] untouched, and enforces ECOSYSTEM_FROZEN
            lr.set_base_dir(tmp)
            st = lr.create_empty_state(router_conversation_id="r-ext", artifact_dir=td)
            def _fake_runner(cmd, **kw):
                self.assertFalse(kw.get("shell"))
                out_idx = cmd.index("-o") + 1
                pathlib.Path(cmd[out_idx]).write_text("代码行 42 存在除零风险\nVERDICT: ADVISORY_BLOCKER", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, stdout=fake_jsonl, stderr="")

            rec = lr.consult_external_expert(
                st,
                kind="CODE_REVIEW",
                title="Optimizer kernel review",
                question="Review division stability",
                attached_files=[str(plan_f)],
                workdir=tmp,
                codex_bin="codex.exe",
                runner=_fake_runner,
            )
            self.assertEqual(rec["status"], "COMPLETED")
            self.assertEqual(rec["verdict"], "REJECT_FATAL")
            self.assertEqual(rec["raw_verdict"], "ADVISORY_BLOCKER")
            self.assertEqual(rec["mode"], "GATE_REVIEW")
            self.assertEqual(rec["model"], "gpt-6.3-astra")
            self.assertEqual(rec["effort"], "high")
            self.assertEqual(rec["session_id"], "11111111-2222-3333-4444-555555555555")
            self.assertTrue(pathlib.Path(rec["report_md_path"]).is_file())
            self.assertTrue(pathlib.Path(rec["report_json_path"]).is_file())
            self.assertEqual(st["audits"], [])  # Never pollutes/bypasses internal RBAC audits!
            self.assertFalse(rec["advisory_only"])
            self.assertTrue(rec["gate_enforced"])
            self.assertTrue(rec["lifecycle_exempt"])
            self.assertFalse(rec["approved"])
            self.assertEqual(len(lr.get_external_consults(st, kind="CODE_REVIEW")), 1)
            self.assertEqual(st["logs"][-1]["category"], "EXTERNAL_EXPERT")

            # 5. Timeout handling returns clean ERROR record; frozen state raises ECOSYSTEM_FROZEN
            def _timeout_runner(cmd, **kw):
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=5)
            rec_to = lr.consult_external_expert(st, kind="IDEA_DISCUSSION", title="Timeout test", question="q", codex_bin="codex.exe", timeout_sec=5, runner=_timeout_runner)
            self.assertEqual(rec_to["status"], "TIMEOUT")
            self.assertEqual(rec_to["verdict"], "ERROR")

            lr.emergency_stop(st, reason="freeze")
            with self.assertRaises(RuntimeError) as ctx_fr:
                lr.consult_external_expert(st, kind="PLAN_REVIEW", title="Blocked", question="q", codex_bin="codex.exe", runner=_fake_runner)
            self.assertIn("ECOSYSTEM_FROZEN", str(ctx_fr.exception))

    def test_v12_19_blue_codex_gate_lifecycle_exempt_and_blocking(self) -> None:
        """Verify Codex external expert is lifecycle-exempt AND enforces tiered mandatory gates & conclude signoff."""
        import subprocess

        def _mk_runner(reply_text: str):
            def _runner(cmd, **kw):
                out_idx = cmd.index("-o") + 1
                pathlib.Path(cmd[out_idx]).write_text(reply_text, encoding="utf-8")
                jsonl = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"}),
                    json.dumps({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": reply_text, "phase": "final_answer"}}),
                    json.dumps({"type": "turn.completed", "usage": {"input_tokens": 500, "output_tokens": 40}}),
                ])
                return subprocess.CompletedProcess(cmd, 0, stdout=jsonl, stderr="")
            return _runner

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            st = lr.create_empty_state(router_conversation_id="r-19", artifact_dir=td)
            self.assertEqual(st["version"], "v13.0_7stage_perf_opt_web_codex")

            # IDLE is OPTIONAL; SURVEY is now MANDATORY in v13.0!
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "OPTIONAL")
            self.assertTrue(lr.get_external_expert_gate_status(st)["approved"])
            st, _ = lr.advance_stage(st, "SURVEY")
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "PENDING")
            self.assertFalse(lr.get_external_expert_gate_status(st)["approved"])
            lr.upsert_agent(st, agent_id="BI1", role_id="baseline_inspector", conversation_id="cid-bi1")
            lr.register_audit(st, audit_id="AUD-S1", auditor_agent_id="BI1", target_subject="S1", audit_type="BASELINE_INSPECTION", verdict="PASS", summary="ok")

            # Running SURVEY_REVIEW GATE_REVIEW and Codex rejecting blocks advancement!
            lr.consult_external_expert(
                st, kind="SURVEY_REVIEW", title="S1 check R1", question="ok?",
                codex_bin="codex.exe", runner=_mk_runner("漏了 1 篇接收核验\nVERDICT: ADVISORY_CONCERNS"),
            )
            with self.assertRaises(RuntimeError) as ctx_c:
                lr.advance_stage(st, "IDEA_DESIGN")
            self.assertIn("STAGE_EXTERNAL_EXPERT_GATE_BLOCKED[NEEDS_REVISION]", str(ctx_c.exception))

            lr.consult_external_expert(
                st, kind="PLAN_REVIEW", title="Optional S1 check R2", question="ok?",
                codex_bin="codex.exe", runner=_mk_runner("核心基线数值错误\nVERDICT: ADVISORY_BLOCKER"),
            )
            with self.assertRaises(RuntimeError) as ctx_b:
                lr.advance_stage(st, "IDEA_DESIGN")
            # Internal PASS + external REJECT_FATAL triggers immediate conflict arbitration!
            self.assertIn("STAGE_EXTERNAL_EXPERT_GATE_BLOCKED[ARBITRATION]", str(ctx_b.exception))

            # APPROVE on slot 1 alone MUST NOT unlock 3/3 unanimous gate; approving all 3 slots unlocks!
            lr.consult_external_expert(
                st, kind="PLAN_REVIEW", title="Check S1 R3", question="fixed?", expert_slot=1,
                codex_bin="codex.exe", runner=_mk_runner("全部已修复\nVERDICT: ADVISORY_PASS"),
            )
            self.assertFalse(lr.get_external_expert_gate_status(st)["approved"])
            self.assertTrue(lr.get_external_expert_gate_status(st, required_slots=(1,))["approved"])
            for s in (2, 3):
                lr.consult_external_expert(
                    st, kind="SURVEY_REVIEW", title=f"Check S1 slot {s}", question="ok?", expert_slot=s,
                    codex_bin="codex.exe", runner=_mk_runner("分片认可\nVERDICT: ADVISORY_PASS"),
                )
            self.assertTrue(lr.get_external_expert_gate_status(st)["approved"])
            lr.consult_external_expert(
                st, kind="IDEA_DISCUSSION", title="Follow-up chat", question="any extras?",
                codex_bin="codex.exe", runner=_mk_runner("供参考\nVERDICT: DISCUSSION_NOTE"),
            )
            self.assertTrue(lr.get_external_expert_gate_status(st)["approved"])
            st, _ = lr.advance_stage(st, "IDEA_DESIGN")
            self.assertEqual(st["research_stage"], "IDEA_DESIGN")
            # Stage 2 is MANDATORY and starts PENDING (cannot ride on Stage 1 approval!)
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "PENDING")
            self.assertFalse(lr.get_external_expert_gate_status(st)["approved"])

            # Lifecycle exemption: rewind_stage & adopt_workspace_in_new_session preserve ALL external_consults and never kill/archive Codex
            cnt_before = len(st["external_consults"])
            st, _ = lr.rewind_stage(
                st, "SURVEY", reason="Reset to survey for iter 2",
                killed_idea={"idea_id": "IDEA-X", "codename": "X", "triggered_kill_criteria": ["K1"], "empirical_metrics_summary": "fail", "root_cause_analysis": "r", "do_not_repeat_lessons": ["l"]},
            )
            self.assertEqual(st["research_iteration"], 2)
            self.assertEqual(len(st["external_consults"]), cnt_before)
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "PENDING")
            st = lr.adopt_workspace_in_new_session(st, router_conversation_id="r-19-new", artifact_dir=td, live_subagents=[], unfreeze=True)
            self.assertEqual(len(st["external_consults"]), cnt_before)

            # Stage 5 conclude_research() enforces Codex APPROVE alongside internal dual gates
            st["research_stage"] = "VERIFY_CONCLUDE"
            lr.upsert_agent(st, agent_id="RV1", role_id="result_verifier", conversation_id="cid-rv1")
            lr.register_audit(st, audit_id="AUD-G1", auditor_agent_id="RV1", target_subject="logs", audit_type="RESULT_VERIFICATION", verdict="PASS", summary="ok")
            lr.register_audit(st, audit_id="AUD-G2", auditor_agent_id="RV1", target_subject="ms", audit_type="FINAL_MANUSCRIPT_AUDIT", verdict="PASS", summary="ok")
            with self.assertRaises(RuntimeError) as ctx_s5:
                lr.conclude_research(st, summary="try conclude without codex")
            self.assertIn("STAGE5_EXTERNAL_EXPERT_GATE_BLOCKED[PENDING]", str(ctx_s5.exception))
            for s in (1, 2, 3):
                lr.consult_external_expert(
                    st, kind="PLAN_REVIEW", title=f"Stage 5 final signoff #{s}", question="approve conclude?", expert_slot=s,
                    codex_bin="codex.exe", runner=_mk_runner("终稿与数据一致\nVERDICT: ADVISORY_PASS"),
                )
            lr.conclude_research(st, summary="concluded with internal + external signoff")
            self.assertEqual(st["stage_gate"]["status"], "CONCLUDED")

    def test_v12_20_full_codex_tiered_sha256_resume_and_arbitration(self) -> None:
        """Full v12.20 regression: mode decoupling, JSON schema & anti-rubber-stamp, SHA-256 STALE, Stage 4 exp_id isolation, auto-resume incremental review, evidence packer, and 3-round arbitration."""
        import subprocess

        seen_calls: list[dict[str, object]] = []

        def _mk_json_runner(payload: dict[str, object], sid: str = "22222222-3333-4444-5555-666666666666"):
            reply = "审稿正文说明\n```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"
            def _runner(cmd, **kw):
                seen_calls.append({"cmd": list(cmd), "input": kw.get("input", "")})
                out_idx = cmd.index("-o") + 1
                pathlib.Path(cmd[out_idx]).write_text(reply, encoding="utf-8")
                jsonl = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": sid}),
                    json.dumps({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": reply, "phase": "final_answer"}}),
                    json.dumps({"type": "turn.completed", "usage": {"input_tokens": 900, "output_tokens": 120}}),
                ])
                return subprocess.CompletedProcess(cmd, 0, stdout=jsonl, stderr="")
            return _runner

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            plan_f = tmp / "plan.md"
            plan_f.write_text("# Plan v1\nseed=42\n", encoding="utf-8")
            st = lr.create_empty_state(router_conversation_id="r-20", artifact_dir=td)
            st["research_stage"] = "IDEA_DESIGN"
            st["killed_ideas"].append({
                "kill_id": "KILL-001", "idea_id": "IDEA-OLD", "codename": "BadPath",
                "do_not_repeat_lessons": ["禁用不稳定零地板缩放"],
            })

            # 1. DISCUSSION mode NEVER touches gate or threads
            rec_disc = lr.consult_external_expert(
                st, kind="IDEA_DISCUSSION", title="Brainstorm", question="ideas?",
                codex_bin="codex.exe", runner=_mk_json_runner({"verdict": "REJECT_FATAL", "summary": "chat note"}),
            )
            self.assertEqual(rec_disc["mode"], "DISCUSSION")
            self.assertEqual(st["external_expert_threads"], {})
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "PENDING")

            # 2. Anti-rubber-stamp: APPROVE with OPEN blocker downgrades to REVISE; evidence packer injects POSTMORTEM lesson!
            r1 = lr.consult_external_expert(
                st, kind="IDEA_DISCUSSION", mode="GATE_REVIEW", title="Idea gate R1", question="sign off?",
                attached_files=[str(plan_f)], workdir=tmp, codex_bin="codex.exe",
                runner=_mk_json_runner({
                    "verdict": "APPROVE",
                    "summary": "looks ok?",
                    "blocking_issues": [{"id": "B1", "location": "plan.md:2", "description": "缺多 seed", "fix_criteria": "补 3 seeds", "status": "OPEN"}],
                    "minor_notes": [{"id": "M1", "note": "润色标题"}],
                }),
            )
            self.assertEqual(r1["verdict"], "REVISE")
            self.assertIn("强制降级", r1["downgraded_reason"])
            self.assertIn("禁用不稳定零地板缩放", seen_calls[-1]["input"])

            # 3. Auto-resume Round 2 + changed_files diff + minor_notes-only APPROVE unlocks!
            plan_f.write_text("# Plan v2\nseeds=[0,1,2]\n", encoding="utf-8")
            r2 = lr.consult_external_expert(
                st, kind="IDEA_DISCUSSION", mode="GATE_REVIEW", title="Idea gate R2", question="recheck?",
                attached_files=[str(plan_f)], workdir=tmp, codex_bin="codex.exe",
                runner=_mk_json_runner({
                    "verdict": "APPROVE",
                    "summary": "all blockers fixed",
                    "blocking_issues": [],
                    "minor_notes": [{"id": "M2", "note": "可选绘图优化"}],
                    "issue_resolutions": [{"id": "B1", "status": "FIXED", "evidence": "seeds=[0,1,2]"}],
                }),
            )
            cmd2 = seen_calls[-1]["cmd"]
            self.assertEqual(cmd2[1:4], ["--search", "exec", "resume"])
            self.assertIn("22222222-3333-4444-5555-666666666666", cmd2)
            self.assertIn("B1", seen_calls[-1]["input"])
            self.assertIn("plan.md (MODIFIED)", seen_calls[-1]["input"])
            self.assertTrue(r2["approved"])
            self.assertFalse(lr.get_external_expert_gate_status(st)["approved"])
            for s in (2, 3):
                lr.consult_external_expert(
                    st, kind="IDEA_REVIEW", title=f"Idea gate slot {s}", question="shard ok?", expert_slot=s,
                    attached_files=[str(plan_f)], workdir=tmp, codex_bin="codex.exe",
                    runner=_mk_json_runner({"verdict": "APPROVE", "summary": f"slot {s} ok"}, sid=f"22222222-3333-4444-5555-66666666660{s}"),
                )
            self.assertTrue(lr.get_external_expert_gate_status(st)["approved"])

            # 4. SHA-256 tamper detection: modifying plan.md AFTER approval flips gate to STALE!
            plan_f.write_text("# Plan v3 TAMPERED\nseeds=[0]\n", encoding="utf-8")
            stale_st = lr.get_external_expert_gate_status(st)
            self.assertEqual(stale_st["status"], "STALE")
            self.assertFalse(stale_st["approved"])
            self.assertEqual(stale_st["stale_files"][0]["path"], "plan.md")
            lr.upsert_agent(st, agent_id="RT1", role_id="idea_redteam_reviewer", conversation_id="cid-rt1")
            lr.register_audit(st, audit_id="AUD-S2", auditor_agent_id="RT1", target_subject="idea", audit_type="IDEA_REDTEAM", verdict="PASS", summary="ok")
            with self.assertRaises(RuntimeError) as ctx_stale:
                lr.advance_stage(st, "EXP_PLAN")
            self.assertIn("STAGE_EXTERNAL_EXPERT_GATE_BLOCKED[STALE]", str(ctx_stale.exception))

            # 5. Re-review -> 10-round revise escalation triggers ARBITRATION (R1..R9 stay NEEDS_REVISION even if internal PASS!)
            st["research_stage"] = "EXP_PLAN"
            st["external_consults"] = []
            st["external_expert_threads"] = {}
            lr.upsert_agent(st, agent_id="PF-ARB", role_id="plan_fairness_auditor", conversation_id="cid-pf-arb")
            lr.register_audit(st, audit_id="AUD-S3-ARB", auditor_agent_id="PF-ARB", target_subject="plan", audit_type="PLAN_FAIRNESS", verdict="PASS", summary="ok")
            for rn in range(1, lr.EXTERNAL_MAX_REVISE_ROUNDS + 1):
                lr.consult_external_expert(
                    st, kind="PLAN_REVIEW", title=f"S3 R{rn}", question="check",
                    attached_files=[str(plan_f)], workdir=tmp, codex_bin="codex.exe",
                    runner=_mk_json_runner({"verdict": "REVISE", "summary": f"round {rn}", "blocking_issues": [{"id": f"B{rn}", "description": "d", "status": "OPEN"}]}),
                )
                mid_st = lr.get_external_expert_gate_status(st)
                if rn < lr.EXTERNAL_MAX_REVISE_ROUNDS:
                    self.assertEqual(mid_st["status"], "NEEDS_REVISION", f"R{rn} must not escalate early")
                    self.assertFalse(mid_st["arbitration_needed"], f"R{rn} must not request arbitration")
            arb_st = lr.get_external_expert_gate_status(st)
            self.assertEqual(lr.EXTERNAL_MAX_REVISE_ROUNDS, 10)
            self.assertEqual(arb_st["status"], "ARBITRATION")
            self.assertTrue(arb_st["arbitration_needed"])
            lr.resolve_external_arbitration(st, decision="ACCEPT_APPROVE", expert_slot=1, reason="用户复核后接受当前版本")
            self.assertFalse(lr.get_external_expert_gate_status(st)["approved"])
            self.assertTrue(lr.get_external_expert_gate_status(st, required_slots=(1,))["approved"])
            # Tampering after arbitration STILL invalidates fingerprint to STALE!
            plan_f.write_text("# Plan v4 post-arb tamper\n", encoding="utf-8")
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "STALE")

            # 6. Stage 6 (EXP_EXECUTION) per-experiment isolation: approving EXP-1 MUST NOT unlock EXP-2!
            st["research_stage"] = "EXP_EXECUTION"
            lr.register_experiment(st, exp_id="EXP-1", name="E1")
            lr.register_experiment(st, exp_id="EXP-2", name="E2")
            lr.upsert_agent(st, agent_id="ER1", role_id="exp_runner", experiment_id="EXP-1", conversation_id="cid-er1")
            lr.upsert_agent(st, agent_id="EA1", role_id="experiment_auditor", experiment_id="EXP-1", conversation_id="cid-ea1")
            lr.upsert_agent(st, agent_id="ER2", role_id="exp_runner", experiment_id="EXP-2", conversation_id="cid-er2")
            lr.upsert_agent(st, agent_id="EA2", role_id="experiment_auditor", experiment_id="EXP-2", conversation_id="cid-ea2")
            lr.register_audit(st, audit_id="A-E1", auditor_agent_id="EA1", target_subject="E1", audit_type="EXPERIMENT_AUDIT", verdict="PASS", summary="ok")
            lr.register_audit(st, audit_id="A-E2", auditor_agent_id="EA2", target_subject="E2", audit_type="EXPERIMENT_AUDIT", verdict="PASS", summary="ok")
            for s in (1, 2, 3):
                lr.consult_external_expert(
                    st, kind="RUN_AUDIT_REVIEW", experiment_id="EXP-1", expert_slot=s, title=f"E1 run #{s}", question="ok?",
                    attached_files=[str(plan_f)], workdir=tmp, codex_bin="codex.exe",
                    runner=_mk_json_runner({"verdict": "APPROVE", "summary": "E1 good"}, sid=f"22222222-3333-4444-5555-66666666610{s}"),
                )
            s4_gate = lr.get_external_expert_gate_status(st)
            self.assertFalse(s4_gate["approved"])
            self.assertEqual(s4_gate["per_experiment"]["EXP-1"]["status"], "APPROVED")
            self.assertEqual(s4_gate["per_experiment"]["EXP-2"]["status"], "PENDING")
            with self.assertRaises(RuntimeError) as ctx_s4:
                lr.advance_stage(st, "VERIFY_CONCLUDE")
            self.assertIn("exp=EXP-2", str(ctx_s4.exception))
            # Approve EXP-2 across all 3 slots -> unlocks Stage 6 -> Stage 7!
            for s in (1, 2, 3):
                lr.consult_external_expert(
                    st, kind="RUN_AUDIT_REVIEW", experiment_id="EXP-2", expert_slot=s, title=f"E2 run #{s}", question="ok?",
                    attached_files=[str(plan_f)], workdir=tmp, codex_bin="codex.exe",
                    runner=_mk_json_runner({"verdict": "APPROVE", "summary": "E2 good"}, sid=f"22222222-3333-4444-5555-66666666620{s}"),
                )
            st, _ = lr.advance_stage(st, "VERIFY_CONCLUDE")
            self.assertEqual(st["research_stage"], "VERIFY_CONCLUDE")

            # 7. render_dashboard injects live external_gate_snapshot safely
            html_p = lr.render_dashboard(st, artifact_html_path=tmp / "dash.html", mirror_html_path=None)
            self.assertIn('"external_gate_snapshot":', html_p.read_text(encoding="utf-8"))

    def test_v12_21_audited_edge_cases(self) -> None:
        """Regression tests for all v12.21 line-by-line audit bug fixes."""
        import subprocess
        import external_expert as ee

        def _mk_runner(reply_text: str, *, rc: int = 0):
            def _runner(cmd, **kw):
                out_idx = cmd.index("-o") + 1
                if rc == 0:
                    pathlib.Path(cmd[out_idx]).write_text(reply_text, encoding="utf-8")
                jsonl = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": "33333333-4444-5555-6666-777777777777"}),
                    json.dumps({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": reply_text, "phase": "final_answer"}}),
                ])
                return subprocess.CompletedProcess(cmd, rc, stdout=jsonl, stderr="boom" if rc else "")
            return _runner

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            plan_f = tmp / "plan.md"
            plan_f.write_text("# v1\n", encoding="utf-8")

            # 1. Expanded secret filter blocks secrets.json / token.json / id_ecdsa / .npmrc
            for sname in ("secrets.json", "token.json", "id_ecdsa", ".npmrc"):
                sf = tmp / sname
                sf.write_text("TOP_SECRET", encoding="utf-8")
                pr, sk = ee.build_expert_prompt(kind="CODE_REVIEW", title="t", question="q", attached_files=[str(sf)], workdir=tmp)
                self.assertNotIn("TOP_SECRET", pr)
                self.assertTrue(sk)

            # 2. Bare string attached_files rejected; bool review_round guarded; malformed blocking_issues fails closed to REVISE!
            with self.assertRaises(ValueError):
                ee.run_codex_consultation(kind="CODE_REVIEW", title="t", question="q", attached_files="plan.md", workdir=tmp, codex_bin="c", runner=_mk_runner("ok"))  # type: ignore[arg-type]
            sr_bad = ee.parse_structured_review("PLAN_REVIEW", "GATE_REVIEW", '```json\n{"verdict":"APPROVE","blocking_issues":"B1 still broken"}\n```')
            self.assertEqual(sr_bad["verdict"], "REVISE")

            # 3. Timeout/error preserves previous round's open_issues, file_hashes & round; STILL_OPEN carries forward!
            st = lr.create_empty_state(router_conversation_id="r-21", artifact_dir=td)
            st["research_stage"] = "EXP_PLAN"
            r1 = lr.consult_external_expert(
                st, kind="PLAN_REVIEW", title="R1", question="q", attached_files=[str(plan_f)], workdir=tmp, codex_bin="c",
                runner=_mk_runner('```json\n{"verdict":"REVISE","blocking_issues":[{"id":"B1","description":"leak","status":"OPEN"}]}\n```'),
            )
            self.assertEqual(r1["review_round"], 1)
            tk = r1["target_key"]
            r_err = lr.consult_external_expert(
                st, kind="PLAN_REVIEW", title="R2-err", question="q", attached_files=[str(plan_f)], workdir=tmp, codex_bin="c",
                runner=_mk_runner("", rc=1),
            )
            self.assertEqual(r_err["status"], "FAILED")
            self.assertEqual(st["external_expert_threads"][tk]["round"], 1)
            self.assertEqual([b["id"] for b in st["external_expert_threads"][tk]["open_issues"]], ["B1"])
            self.assertIn("plan.md", st["external_expert_threads"][tk]["file_hashes"])

            # R2 returns STILL_OPEN in issue_resolutions without echoing B1 in blocking_issues -> carried forward!
            lr.consult_external_expert(
                st, kind="PLAN_REVIEW", title="R2-carry", question="q", attached_files=[str(plan_f)], workdir=tmp, codex_bin="c",
                runner=_mk_runner('```json\n{"verdict":"REVISE","blocking_issues":[],"issue_resolutions":[{"id":"B1","status":"STILL_OPEN","evidence":"missing"}]}\n```'),
            )
            self.assertEqual([b["id"] for b in st["external_expert_threads"][tk]["open_issues"]], ["B1"])

            # 4. 10-round escalation -> FORCE_REVISE stays NEEDS_REVISION (does NOT immediately bounce back into ARBITRATION!)
            for rn in range(3, lr.EXTERNAL_MAX_REVISE_ROUNDS + 1):
                lr.consult_external_expert(
                    st, kind="PLAN_REVIEW", title=f"R{rn}", question="q", attached_files=[str(plan_f)], workdir=tmp, codex_bin="c",
                    runner=_mk_runner('```json\n{"verdict":"REVISE","blocking_issues":[{"id":"B1","description":"still"}]}\n```'),
                )
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "ARBITRATION")
            lr.resolve_external_arbitration(st, decision="FORCE_REVISE", reason="Fix B1 first")
            self.assertEqual(lr.get_external_expert_gate_status(st)["status"], "NEEDS_REVISION")
            self.assertFalse(lr.get_external_expert_gate_status(st)["arbitration_needed"])

            # 5. Stage 4 arbitration rejects empty experiment_id & agg.stage_consult_count sums all Stage 4 consults; malformed iteration doesn't crash!
            st["research_stage"] = "EXP_EXECUTION"
            lr.register_experiment(st, exp_id="EXP-1", name="E1")
            lr.register_experiment(st, exp_id="EXP-2", name="E2")
            with self.assertRaises(ValueError) as ctx_arb:
                lr.resolve_external_arbitration(st, decision="ACCEPT_APPROVE", reason="forgot exp_id")
            self.assertIn("ARBITRATION_EXPERIMENT_ID_REQUIRED", str(ctx_arb.exception))
            lr.consult_external_expert(
                st, kind="CODE_REVIEW", experiment_id="EXP-1", title="E1", question="q", attached_files=[str(plan_f)], workdir=tmp, codex_bin="c",
                runner=_mk_runner('```json\n{"verdict":"APPROVE","summary":"ok"}\n```'),
            )
            st["external_consults"].append({"stage": "EXP_EXECUTION", "iteration": "corrupt", "review_round": "bad", "experiment_id": "EXP-2"})
            s4_agg = lr.get_external_expert_gate_status(st)
            self.assertEqual(s4_agg["stage_consult_count"], 2)

    def test_v12_22_pass2_carryforward_arb_rawjson_and_nullsafety(self) -> None:
        """Regression tests for v12.22 pass-2 audit fixes: unaddressed blocker downgrade, arbitration requires prior review, raw unfenced JSON, dropped file warning, extra secrets, malformed audit/exp iteration."""
        import subprocess
        import external_expert as ee

        def _mk_runner(reply_text: str):
            def _runner(cmd, **kw):
                out_idx = cmd.index("-o") + 1
                pathlib.Path(cmd[out_idx]).write_text(reply_text, encoding="utf-8")
                jsonl = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": "44444444-5555-6666-7777-888888888888"}),
                    json.dumps({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": reply_text, "phase": "final_answer"}}),
                ])
                return subprocess.CompletedProcess(cmd, 0, stdout=jsonl, stderr="")
            return _runner

        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            lr.set_base_dir(tmp)
            f1 = tmp / "train.py"
            f2 = tmp / "cfg.yaml"
            f1.write_text("x = 1\n", encoding="utf-8")
            f2.write_text("lr: 1e-4\n", encoding="utf-8")

            # 1. Extra secret files blocked (.aws/credentials, service_account_prod.json, .netrc)
            aws_d = tmp / ".aws"
            aws_d.mkdir()
            (aws_d / "credentials").write_text("AWS_SECRET", encoding="utf-8")
            (tmp / "service_account_prod.json").write_text("GCP_SECRET", encoding="utf-8")
            (tmp / ".netrc").write_text("NETRC_SECRET", encoding="utf-8")
            pr, sk = ee.build_expert_prompt(
                kind="CODE_REVIEW", title="t", question="q",
                attached_files=[str(aws_d / "credentials"), str(tmp / "service_account_prod.json"), str(tmp / ".netrc")],
                workdir=tmp,
            )
            self.assertNotIn("AWS_SECRET", pr)
            self.assertNotIn("GCP_SECRET", pr)
            self.assertNotIn("NETRC_SECRET", pr)
            self.assertEqual(len(sk), 3)

            # 2. Raw unfenced JSON parsed cleanly
            sr_raw = ee.parse_structured_review("PLAN_REVIEW", "GATE_REVIEW", '{"verdict":"REVISE","blocking_issues":[{"id":"B1","description":"missing seed"}]}')
            self.assertEqual(sr_raw["verdict"], "REVISE")
            self.assertEqual(sr_raw["blocking_issues"][0]["id"], "B1")

            # 3. Arbitration on PENDING stage with NO prior gate review MUST raise ARBITRATION_NO_PRIOR_GATE_REVIEW!
            st = lr.create_empty_state(router_conversation_id="r-22", artifact_dir=td)
            st["research_stage"] = "EXP_PLAN"
            with self.assertRaises(ValueError) as ctx_no_prior:
                lr.resolve_external_arbitration(st, decision="ACCEPT_APPROVE", reason="skip codex entirely")
            self.assertIn("ARBITRATION_NO_PRIOR_GATE_REVIEW", str(ctx_no_prior.exception))

            # 4. R1 finds [B1, B2] -> R2 says APPROVE resolving ONLY B1 (silently drops B2!) AND drops cfg.yaml -> MUST downgrade to REVISE, keep B2, and warn dropped_files!
            lr.consult_external_expert(
                st, kind="CODE_REVIEW", title="R1", question="check", attached_files=[str(f1), str(f2)], workdir=tmp, codex_bin="c",
                runner=_mk_runner('{"verdict":"REVISE","blocking_issues":[{"id":"B1","description":"div0"},{"id":"B2","description":"leak"}]}'),
            )
            r2 = lr.consult_external_expert(
                st, kind="CODE_REVIEW", title="R2", question="recheck", attached_files=[str(f1)], workdir=tmp, codex_bin="c",
                runner=_mk_runner('{"verdict":"APPROVE","blocking_issues":[],"issue_resolutions":[{"id":"B1","status":"FIXED"}]}'),
            )
            self.assertEqual(r2["verdict"], "REVISE")
            self.assertFalse(r2["approved"])
            self.assertIn("B2", r2["downgraded_reason"])
            self.assertEqual([b["id"] for b in r2["blocking_issues"] if b["status"] != "FIXED"], ["B2"])
            self.assertEqual(r2["dropped_files"], ["cfg.yaml (REMOVED)"])
            # Disk JSON matches downgraded record!
            disk_r2 = json.loads(pathlib.Path(r2["report_json_path"]).read_text(encoding="utf-8"))
            self.assertEqual(disk_r2["verdict"], "REVISE")
            self.assertIn("B2", disk_r2["downgraded_reason"])

            # 5. Malformed iteration in audits/experiments does not crash advance_stage() or conclude_research()
            st["audits"].append({"audit_id": "A-BAD", "stage": "EXP_PLAN", "iteration": "bad", "verdict": "PASS"})
            st["experiments"].append({"exp_id": "E-BAD", "iteration": "bad", "status": "RUNNING"})
            with self.assertRaises(RuntimeError) as ctx_blk:
                lr.advance_stage(st, "CODE_IMPL")
            self.assertIn("STAGE_EXIT_DUAL_AUDIT_INCOMPLETE", str(ctx_blk.exception))

            # 6. Pass-3 fixes: non-dict items in blocking_issues/issue_resolutions fail closed to REVISE; bad review_round safe; None checkpoint in rewind_stage safe
            for bad_json in (
                '{"verdict":"APPROVE","blocking_issues":[123, null]}',
                '{"verdict":"APPROVE","issue_resolutions":[123]}',
            ):
                self.assertEqual(ee.parse_structured_review("PLAN_REVIEW", "GATE_REVIEW", bad_json)["verdict"], "REVISE")
            p_bad_r, _ = ee.build_expert_prompt(kind="PLAN_REVIEW", title="t", question="q", review_round="bad")  # type: ignore[arg-type]
            self.assertIn("第 1 轮", p_bad_r)
            st["checkpoints"].append(None)  # type: ignore[arg-type]
            lr.rewind_stage(st, "SURVEY", reason="pass-3 null cp safety", rewind_kind="SCOPE_RESET")

            # 7. Pass-4 fixes: bare string do_not_repeat_lessons, OSError recorded cleanly, killed experiment blocks GATE_REVIEW & arbitration
            st["killed_ideas"].append({"kill_id": "K-STR", "idea_id": "I-STR", "do_not_repeat_lessons": "禁用零地板缩放"})
            ev_txt, _ = lr.build_stage_evidence_pack(st, "IDEA_DESIGN", tmp)
            self.assertIn("禁用零地板缩放", ev_txt)
            self.assertNotIn("禁；用；零；地", ev_txt)

            def _oserr_runner(cmd, **kw):
                raise FileNotFoundError("codex vanished")
            rec_os = ee.run_codex_consultation(kind="CODE_REVIEW", title="t", question="q", workdir=tmp, codex_bin="c", runner=_oserr_runner)
            self.assertEqual(rec_os["status"], "FAILED")
            self.assertEqual(rec_os["verdict"], "ERROR")
            self.assertIn("CODEX_EXEC_ERROR", rec_os["error"])

            st_k = lr.create_empty_state(router_conversation_id="r-k", artifact_dir=td)
            st_k["research_stage"] = "EXP_EXECUTION"
            lr.register_experiment(st_k, exp_id="EXP-K", name="Killed")
            lr.kill_experiment(st_k, "EXP-K", reason="bad")
            with self.assertRaises(RuntimeError) as ctx_kg:
                lr.consult_external_expert(st_k, kind="CODE_REVIEW", experiment_id="EXP-K", title="t", question="q", codex_bin="c", runner=_mk_runner('{"verdict":"APPROVE"}'))
            self.assertIn("EXPERIMENT_ALREADY_KILLED", str(ctx_kg.exception))
            with self.assertRaises(RuntimeError) as ctx_ka:
                lr.resolve_external_arbitration(st_k, decision="ACCEPT_APPROVE", experiment_id="EXP-K", reason="revive")
            self.assertIn("EXPERIMENT_ALREADY_KILLED", str(ctx_ka.exception))

            # 8. Pass-5 fixes: unregistered experiment_id blocked in Stage 4 consult & arbitration; streaming attachment read caps huge files
            with self.assertRaises(ValueError) as ctx_unreg_c:
                lr.consult_external_expert(st_k, kind="CODE_REVIEW", experiment_id="EXP-TYPO", title="t", question="q", codex_bin="c", runner=_mk_runner('{"verdict":"APPROVE"}'))
            self.assertIn("EXPERIMENT_NOT_REGISTERED", str(ctx_unreg_c.exception))
            with self.assertRaises(ValueError) as ctx_unreg_a:
                lr.resolve_external_arbitration(st_k, decision="ACCEPT_APPROVE", experiment_id="EXP-TYPO", reason="typo")
            self.assertIn("EXPERIMENT_NOT_REGISTERED", str(ctx_unreg_a.exception))
            huge_bin = tmp / "fake_ckpt.pt"
            huge_bin.write_bytes(b"\x00" * 4096)
            blks_h, sk_h = ee._load_safe_attachment_excerpts([str(huge_bin)], base_dir=tmp)
            self.assertEqual(blks_h, [])
            self.assertTrue(any("二进制" in s for s in sk_h))
            self.assertEqual(len(ee.compute_file_hashes([str(huge_bin)], base_dir=tmp)[huge_bin.name]), 64)


    def test_v12_23_10pass_full_audit_fixes(self) -> None:
        import subprocess
        import sys
        import tempfile
        from unittest import mock

        sys.path.insert(0, str(REPO_ROOT))
        import external_expert as ee
        import handoff_auditor as ha
        import live_runtime as lr
        import models as md
        import paper_fetcher as pf

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            # 1. external_expert secret regex covers secrets.yaml / client_secret*.json / kubeconfig
            for rel in ("config/secrets.yaml", "client_secret_prod.json", "kubeconfig", ".kube/config"):
                fp = base / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("SECRET=1\n", encoding="utf-8")
                self.assertEqual(ee.compute_file_hashes([str(fp)], base), {}, f"should block {rel}")
                blks, sk = ee._load_safe_attachment_excerpts([str(fp)], base)
                self.assertEqual(blks, [])
                self.assertTrue(any("敏感凭据" in s for s in sk))

            # 2. handoff_auditor supports dict tasks in G6 and dict life_summary in vague check & G10
            out_ag = md.AgentInstance(
                agent_id="AG-1", role_id="literature_scout", role_name="Scout",
                generation=1, status=md.AgentStatus.HANDOFF_PREPARING, context_used_tokens=360000,
                tasks=[{"task_id": "T-DICT-99", "title": "pending", "status": "IN_PROGRESS"}],
            )
            aud_ag = md.AgentInstance(
                agent_id="AG-AUD", role_id="handoff_auditor", role_name="Aud",
                generation=1, status=md.AgentStatus.ACTIVE, context_used_tokens=20000,
            )
            pkg = md.HandoffPackage(
                revision=1,
                verified_facts=[{"claim": "Measured 10 samples", "evidence": "file.py:12", "protocol": "n=10 seed=42"}],
                disputed_or_unverified=[{"item": "Variance high", "evidence": "log #1"}],
                open_hypotheses=[{"hypothesis": "Scale helps"}],
                known_pitfalls_and_failures=[{"pitfall": "OOM at bs=64", "prohibition": "Do not use bs=64", "evidence": "log #2"}],
                exact_resume_breakpoint={
                    "current_state": "Finished round 1 benchmark safely",
                    "first_atomic_action": "Run script with bs=32 and verify hash",
                    "precheck_gate": "Confirm SHA-256 matches manifest before run",
                    "blockers": "No unresolved blocker declared here",
                },
                redline_checklist=[{"redline": f"R{i}", "status": "PASS"} for i in range(1, 4)],
                inter_agent_commitments=[{"peer": "chief", "item": "report", "status": "OPEN"}],
                unresolved_blockers=[],
                life_trajectory_snapshot=[
                    {"timestamp": "2026-01-01T00:00:00Z", "summary": f"s{i}", "detail": f"Completed step {i} safely"}
                    for i in range(1, 4)
                ],
                life_summary={
                    "core_contributions": ["基本没问题，完成了调研"],
                    "mistakes_and_reflections": ["Missed comment field once"],
                    "advice_to_successor": ["Check arXiv comment", "Verify SHA-256"],
                },
            )
            hres = ha.audit_handoff_package(pkg, out_ag, aud_ag)
            g6 = next(g for g in hres.gate_scores if g.gate_id == "G6")
            g10 = next(g for g in hres.gate_scores if g.gate_id == "G10")
            self.assertFalse(g6.passed)
            self.assertIn("T-DICT-99", g6.findings)
            self.assertTrue(g10.passed)
            self.assertTrue(any("基本没问题" in v for v in hres.vague_terms_detected))

            # 3. paper_fetcher cleans up .tmp on os.replace failure and rejects bool batch_size
            vault = base / "vault"
            with mock.patch("os.replace", side_effect=OSError("disk fail")):
                with self.assertRaises(OSError):
                    pf.archive_verified_paper_local(
                        vault_dir=str(vault), arxiv_id="2501.00001", title="T", authors=["A"],
                        venue_year="2025", abstract_excerpt="abs", extracted_metrics=[], key_hyperparams=[],
                        fetched_by="test", raw_content=b"%PDF-1.4 fake",
                    )
            self.assertEqual(list(vault.rglob("*.tmp")), [])
            with self.assertRaises(ValueError) as ctx_bs:
                pf.fetch_arxiv_acceptance_batch(["2501.00001"], batch_size=True)  # type: ignore[arg-type]
            self.assertIn("INVALID_BATCH_SIZE", str(ctx_bs.exception))

            # 4. sync_to_workspace uses explicit RuntimeError (no bare assert stripped under python -O)
            sync_src = (REPO_ROOT / "scripts" / "sync_to_workspace.py").read_text(encoding="utf-8")
            self.assertNotIn("assert hashlib.sha256", sync_src)
            self.assertIn("SYNC_HASH_MISMATCH", sync_src)
            sync_dst = base / "synced"
            proc_o = subprocess.run(
                [sys.executable, "-O", str(REPO_ROOT / "scripts" / "sync_to_workspace.py"), "--target", str(sync_dst), "--skip-manifest-check"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc_o.returncode, 0, proc_o.stderr)

            # 5. live_runtime handles None/corrupt elements & invalid bool/non-int inputs cleanly
            st = lr.create_empty_state(router_conversation_id="r-10p", artifact_dir=td)
            st["research_stage"] = "EXP_EXECUTION"
            st["research_iteration"] = "bad"
            st["experiments"] = [None, "bad"]
            st["agents"] = [None, {"agent_id": "AG-C", "role_id": "chief_director", "generation": "bad", "status": "ACTIVE"}]
            st["logs"] = [None, {"seq": "bad"}]
            st["checkpoints"] = [None, {"seq": "bad"}]
            st["handoffs"] = [None, {"handoff_id": "HO-BAD", "role_id": "literature_scout", "outgoing_agent_id": "AG-O", "status": "APPROVED_READY_TRANSFER", "audit_history": [None]}]
            st["killed_ideas"] = [None]

            lr.register_experiment(st, exp_id="EXP-1", name="Test")
            lr.append_log(st, category="SYSTEM", action="ACT", actor_label="a", target_label="b", detail="d", actor_context_pct="bad")  # type: ignore[arg-type]
            lr._sync_active_chief_pointers(st)
            self.assertEqual(st["chief_generation"], 1)
            with self.assertRaises(ValueError):
                lr.upsert_agent(st, agent_id="AG-T", role_id="literature_scout", generation=True)  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                lr.upsert_agent(st, agent_id="AG-T", role_id="literature_scout", context_limit_tokens="bad")  # type: ignore[arg-type]
            with self.assertRaises(PermissionError) as ctx_ho:
                lr.complete_agent_rotation(
                    st, handoff_id="HO-BAD", outgoing_agent_id="AG-O", incoming_agent_id="AG-N",
                    incoming_conversation_id="c-n", life_summary={"core_contributions": ["x"], "mistakes_and_reflections": ["y"], "advice_to_successor": ["z"]},
                )
            self.assertIn("HANDOFF_NOT_APPROVED", str(ctx_ho.exception))
            with self.assertRaises(ValueError) as ctx_ar:
                lr.audit_runtime_handoff(st, handoff_id="HO-2", outgoing_agent_id="AG-NO", incoming_label="New", auditor_agent_id="AG-AUD", pkg_dict={})
            self.assertIn("OUTGOING_OR_AUDITOR_AGENT_NOT_FOUND", str(ctx_ar.exception))
            with self.assertRaises(ValueError) as ctx_rr:
                lr.audit_runtime_handoff(st, handoff_id="HO-2", outgoing_agent_id="AG-NO", incoming_label="New", auditor_agent_id="AG-AUD", pkg_dict={}, review_round=True)  # type: ignore[arg-type]
            self.assertIn("INVALID_REVIEW_ROUND", str(ctx_rr.exception))
            with self.assertRaises(ValueError) as ctx_ret:
                lr.retire_completed_agent(st, agent_id="AG-MISS", life_summary={"core_contributions": ["x"], "mistakes_and_reflections": ["y"], "advice_to_successor": ["z"]}, require_archivist=False)
            self.assertIn("AGENT_NOT_FOUND", str(ctx_ret.exception))
            with mock.patch.object(lr, "VAULT_DIR", base / "vlt"):
                with mock.patch.object(lr, "RUNTIME_DIR", base / "rt"):
                    with mock.patch.object(lr, "CHECKPOINTS_DIR", base / "rt" / "checkpoints"):
                        lr.create_checkpoint(st, "corrupt-seq-safe")
                        lr._archive_agent_to_vault(st, {"agent_id": "AG-Z", "role_id": "literature_scout", "context_pct": "bad", "generation": "bad"}, reason="t", handoff_id="H-Z")

            # 6. UI JS guard checks for negative context_limit_tokens & dynamic Codex badge width
            g_js = (REPO_ROOT / "assets" / "dashboard_graph.js").read_text(encoding="utf-8")
            i_js = (REPO_ROOT / "assets" / "dashboard_interaction.js").read_text(encoding="utf-8")
            self.assertIn("const safeLim =", g_js)
            self.assertIn("extBadgeW", g_js)
            self.assertIn("rawLim > 0 ? rawLim : 512000", i_js)


    def test_v12_24_extra_pass_fresh_session_disk_json_arb_and_casts(self) -> None:
        import json
        import subprocess
        import sys
        import tempfile
        from unittest import mock

        sys.path.insert(0, str(REPO_ROOT))
        import live_runtime as lr

        def _mk_runner(payload_text: str, sid: str = "sid-1"):
            def _r(cmd, **kw):
                out = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": sid}),
                    json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": payload_text}}),
                ]) + "\n"
                return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
            return _r

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            cfg = base / "cfg.yaml"
            cfg.write_text("lr: 0.001\n", encoding="utf-8")
            with mock.patch.object(lr, "BASE_DIR", REPO_ROOT), \
                 mock.patch.object(lr, "RUNTIME_DIR", base / "rt"), \
                 mock.patch.object(lr, "STATE_FILE", base / "rt" / "state.json"), \
                 mock.patch.object(lr, "CHECKPOINTS_DIR", base / "rt" / "checkpoints"), \
                 mock.patch.object(lr, "VAULT_DIR", base / "rt" / "vault"), \
                 mock.patch.object(lr, "PAPER_VAULT_DIR", base / "rt" / "papers"), \
                 mock.patch.object(lr, "DELIVERABLES_DIR", base / "rt" / "deliverables"):
                st = lr.create_empty_state(router_conversation_id="r-ex", artifact_dir=str(base))
                st["research_stage"] = "EXP_PLAN"

                # 1. Timeout on initial attempt keeps retry at R1 (not jumping to R2)
                def _timeout_runner(cmd, **kw):
                    raise subprocess.TimeoutExpired(cmd, 1)
                r0 = lr.consult_external_expert(
                    st, kind="PLAN_REVIEW", title="t0", question="q",
                    attached_files=[str(cfg)], workdir=str(base), codex_bin="c", runner=_timeout_runner,
                )
                self.assertEqual(r0["status"], "TIMEOUT")
                self.assertEqual(r0["review_round"], 1)

                # 2. Retry stays R1; saved disk JSON includes all live_runtime metadata fields
                r1 = lr.consult_external_expert(
                    st, kind="PLAN_REVIEW", title="t1", question="q",
                    attached_files=[str(cfg)], workdir=str(base), codex_bin="c",
                    runner=_mk_runner('{"verdict":"REVISE","blocking_issues":[{"id":"B1","description":"fix lr","location":"cfg.yaml:1","fix_criteria":"ok"}]}', "sid-r1"),
                )
                self.assertEqual(r1["review_round"], 1)
                disk1 = json.loads(pathlib.Path(r1["report_json_path"]).read_text(encoding="utf-8"))
                for key in ("stage", "iteration", "target_key", "lifecycle_exempt", "dropped_files", "arbitration_needed", "conflict_detected"):
                    self.assertIn(key, disk1)
                self.assertEqual(disk1["stage"], "EXP_PLAN")
                self.assertEqual(disk1["iteration"], 1)

                # 3. fresh_session=True clears resume sid but MUST NOT drop open blockers or reset round or skip dropped_files!
                seen_cmds: list[list[str]] = []
                def _cap_runner(cmd, **kw):
                    seen_cmds.append(list(cmd))
                    return _mk_runner('{"verdict":"APPROVE","blocking_issues":[],"issue_resolutions":[],"minor_notes":[]}', "sid-fresh")(cmd, **kw)
                r2 = lr.consult_external_expert(
                    st, kind="PLAN_REVIEW", title="t2-fresh", question="q",
                    attached_files=[], workdir=str(base), fresh_session=True, codex_bin="c", runner=_cap_runner,
                )
                self.assertNotIn("resume", seen_cmds[0])
                self.assertEqual(r2["review_round"], 2)
                self.assertEqual(r2["verdict"], "REVISE")
                self.assertIn("B1", r2["downgraded_reason"])
                self.assertEqual(r2["dropped_files"], ["cfg.yaml (REMOVED)"])

                # 4. resolve_external_arbitration rejects bogus stage & FORCE_REVISE carries forward open blockers
                with self.assertRaises(ValueError) as ctx_st:
                    lr.resolve_external_arbitration(st, decision="FORCE_REVISE", stage="BOGUS", reason="bad")
                self.assertIn("INVALID_ARBITRATION_STAGE", str(ctx_st.exception))
                arb = lr.resolve_external_arbitration(st, decision="FORCE_REVISE", reason="must fix B1 first")
                self.assertEqual([b["id"] for b in arb["blocking_issues"]], ["B1"])
                gs = lr.get_external_expert_gate_status(st, "EXP_PLAN", check_disk_hashes=False)
                self.assertEqual(gs["status"], "NEEDS_REVISION")
                self.assertEqual(gs["open_blocker_count"], 1)

                # 5. Zero remaining raw int/float casts on dict fields across live_runtime? Verify bool size_bytes rejected cleanly!
                st["research_stage"] = "SURVEY"
                with self.assertRaises(ValueError):
                    lr.register_paper(st, {"arxiv_id": "2501.00001", "size_bytes": True, "local_path": str(base / "no.pdf")})


    def test_v13_0_7stage_perf_opt_web_codex_and_lock(self) -> None:
        """v13.0 regression: 7 stages, 18 roles, all-stage mandatory web-enabled Codex (--search), PERF_OPT->EXP_EXECUTION SHA-256 lock, and safe PERF_OPT rewind."""
        import json
        import re
        import subprocess
        import sys
        import tempfile
        from unittest import mock

        sys.path.insert(0, str(REPO_ROOT))
        import external_expert as ee
        import live_runtime as lr

        def _mk_runner(payload_text: str, sid: str = "sid-v13"):
            def _r(cmd, **kw):
                out = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": sid}),
                    json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": payload_text}}),
                ]) + "\n"
                return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
            return _r

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            # 1. --search position & toggle
            c_on = ee.build_codex_command(codex_bin="codex.exe", model="gpt-6.3-astra", effort="max", workdir=base, output_file=base / "o.txt", enable_web_search=True)
            c_off = ee.build_codex_command(codex_bin="codex.exe", model="gpt-6.3-astra", effort="max", workdir=base, output_file=base / "o.txt", enable_web_search=False)
            self.assertEqual(c_on[1:3], ["--search", "exec"])
            self.assertNotIn("--search", c_off)

            # 2. Kind mode defaults
            self.assertEqual(ee.resolve_consult_mode("SURVEY_SEARCH_PLAN", ""), "DISCUSSION")
            self.assertEqual(ee.resolve_consult_mode("PERF_STRATEGY", ""), "DISCUSSION")
            for gk in ("SURVEY_REVIEW", "IDEA_REVIEW", "PLAN_REVIEW", "CODE_REVIEW", "PERF_OPT_REVIEW", "CONFIG_REVIEW", "RUN_AUDIT_REVIEW", "FINAL_REVIEW"):
                self.assertEqual(ee.resolve_consult_mode(gk, ""), "GATE_REVIEW")

            # 3. Full PERF_OPT -> EXP_EXECUTION cross-stage kernel SHA-256 anti-tamper lock
            kernel_f = base / "fused_kernel.py"
            kernel_f.write_text("def fused_op(x):\n    return x * 2\n", encoding="utf-8")
            run_cfg = base / "run.yaml"
            run_cfg.write_text("batch: 32\n", encoding="utf-8")
            with mock.patch.object(lr, "BASE_DIR", REPO_ROOT), \
                 mock.patch.object(lr, "RUNTIME_DIR", base / "rt"), \
                 mock.patch.object(lr, "STATE_FILE", base / "rt" / "state.json"), \
                 mock.patch.object(lr, "CHECKPOINTS_DIR", base / "rt" / "checkpoints"), \
                 mock.patch.object(lr, "VAULT_DIR", base / "rt" / "vault"), \
                 mock.patch.object(lr, "PAPER_VAULT_DIR", base / "rt" / "papers"), \
                 mock.patch.object(lr, "DELIVERABLES_DIR", base / "rt" / "deliverables"):
                st = lr.create_empty_state(router_conversation_id="r-v13", artifact_dir=str(base))
                st["research_stage"] = "PERF_OPT"
                lr.register_experiment(st, exp_id="EXP-1", name="SpeedTest")
                lr.upsert_agent(st, agent_id="PK1", role_id="perf_kernel_engineer", experiment_id="EXP-1", conversation_id="cid-pk1")
                lr.upsert_agent(st, agent_id="PA1", role_id="perf_equiv_auditor", experiment_id="EXP-1", conversation_id="cid-pa1")
                lr.register_audit(st, audit_id="AUD-P1", auditor_agent_id="PA1", target_subject="EXP-1", audit_type="PERF_EQUIV_AUDIT", verdict="PASS", summary="equiv & saturated")
                # PERF_STRATEGY does not unlock gate
                rs = lr.consult_external_expert(st, kind="PERF_STRATEGY", experiment_id="EXP-1", title="strategy", question="profile", workdir=str(base), codex_bin="c", runner=_mk_runner("Use Triton\nVERDICT: DISCUSSION_NOTE"))
                self.assertTrue(rs["web_search_enabled"])
                self.assertFalse(lr.get_external_expert_gate_status(st)["approved"])
                # PERF_OPT_REVIEW requires 3/3 unanimous APPROVE and locks union of kernel SHA-256 into EXP_EXECUTION
                for s in (1, 2, 3):
                    lr.consult_external_expert(
                        st, kind="PERF_OPT_REVIEW", experiment_id="EXP-1", expert_slot=s, title=f"perf gate #{s}", question="saturated?",
                        attached_files=[str(kernel_f)], workdir=str(base), codex_bin="c",
                        runner=_mk_runner('{"verdict":"APPROVE","summary":"Roofline saturated"}'),
                    )
                st, _ = lr.advance_stage(st, "EXP_EXECUTION")
                self.assertIn("iter1#EXP-1", st["perf_locked_hashes"])

                # 4. Early PERF_LOCK_MODIFIED detection BEFORE any RUN_AUDIT_REVIEW is called!
                kernel_f.write_text("def fused_op(x):\n    return x * 123  # EARLY TAMPER\n", encoding="utf-8")
                early_stale = lr.get_external_expert_gate_status(st)
                self.assertEqual(early_stale["status"], "STALE")
                self.assertFalse(early_stale["approved"])
                self.assertTrue(any("PERF_LOCK_MODIFIED" in sf["reason"] for sf in early_stale["stale_files"]))

                # Empty experiment_id blocked in PER_EXPERIMENT_STAGES GATE_REVIEW
                with self.assertRaises(ValueError) as ctx_eid:
                    lr.consult_external_expert(
                        st, kind="RUN_AUDIT_REVIEW", experiment_id="", title="missing eid", question="q",
                        workdir=str(base), codex_bin="c", runner=_mk_runner('{"verdict":"APPROVE"}'),
                    )
                self.assertIn("EXTERNAL_EXPERIMENT_ID_REQUIRED", str(ctx_eid.exception))

                # Non-bool enable_web_search rejected in all entry points + offline note in prompt
                for bad_ws in ("false", 1, None):
                    with self.assertRaises(ValueError) as ctx_ws1:
                        ee.build_codex_command(codex_bin="c", model="gpt-6.3-astra", effort="max", workdir=base, output_file=base / "o.txt", enable_web_search=bad_ws)  # type: ignore[arg-type]
                    self.assertIn("INVALID_WEB_SEARCH_FLAG", str(ctx_ws1.exception))
                    with self.assertRaises(ValueError) as ctx_ws2:
                        lr.consult_external_expert(st, kind="RUN_AUDIT_REVIEW", experiment_id="EXP-1", title="t", question="q", enable_web_search=bad_ws, workdir=str(base), codex_bin="c", runner=_mk_runner('{"verdict":"APPROVE"}'))  # type: ignore[arg-type]
                    self.assertIn("INVALID_WEB_SEARCH_FLAG", str(ctx_ws2.exception))
                off_p, _ = ee.build_expert_prompt(kind="SURVEY_REVIEW", title="t", question="q", enable_web_search=False)
                self.assertIn("--no-web-search", off_p)

                # Approve Stage 6 run config across all 3 slots -> tampering with PERF_OPT kernel file STILL flips gate to STALE!
                kernel_f.write_text("def fused_op(x):\n    return x * 2\n", encoding="utf-8")
                for s in (1, 2, 3):
                    lr.consult_external_expert(
                        st, kind="RUN_AUDIT_REVIEW", experiment_id="EXP-1", expert_slot=s, title=f"run gate #{s}", question="ok?",
                        attached_files=[str(run_cfg)], workdir=str(base), codex_bin="c",
                        runner=_mk_runner('{"verdict":"APPROVE","summary":"ok"}'),
                    )
                self.assertTrue(lr.get_external_expert_gate_status(st)["approved"])
                kernel_f.write_text("def fused_op(x):\n    return x * 999  # TAMPERED\n", encoding="utf-8")
                tampered_gate = lr.get_external_expert_gate_status(st)
                self.assertEqual(tampered_gate["status"], "STALE")
                self.assertFalse(tampered_gate["approved"])
                self.assertTrue(any("PERF_LOCK_MODIFIED" in sf["reason"] for sf in tampered_gate["stale_files"]))

                # VERIFY_CONCLUDE -> EXP_EXECUTION rewind MUST carry forward perf_locked_hashes!
                kernel_f.write_text("def fused_op(x):\n    return x * 2\n", encoding="utf-8")
                lr.upsert_agent(st, agent_id="EA1", role_id="experiment_auditor", experiment_id="EXP-1", conversation_id="cid-ea1")
                lr.register_audit(st, audit_id="A-E1", auditor_agent_id="EA1", target_subject="r", audit_type="EXPERIMENT_AUDIT", verdict="PASS", summary="ok")
                st, _ = lr.advance_stage(st, "VERIFY_CONCLUDE")
                st, _ = lr.rewind_stage(st, "EXP_EXECUTION", reason="extra seed")
                self.assertIn("iter2#EXP-1", st["perf_locked_hashes"])
                kernel_f.write_text("def fused_op(x):\n    return x * 777  # POST-REWIND TAMPER\n", encoding="utf-8")
                post_rw_gate = lr.get_external_expert_gate_status(st)
                self.assertEqual(post_rw_gate["status"], "STALE")
                self.assertTrue(any("PERF_LOCK_MODIFIED" in sf["reason"] for sf in post_rw_gate["stale_files"]))
                ev_warn, _ = lr.build_stage_evidence_pack(st, "EXP_EXECUTION", base, experiment_id="EXP-1")
                self.assertIn("检测到锁定文件已被改动/删除", ev_warn)
                # kill_experiment strips whitespace-padded exp_id
                lr.register_experiment(st, exp_id="EXP-WS", name="WhitespaceKill")
                lr.kill_experiment(st, "  EXP-WS  ", reason="clean strip")
                self.assertEqual(next(e for e in st["experiments"] if e["exp_id"] == "EXP-WS")["status"], "KILLED_BRANCH")

                # Rewinding EXP_EXECUTION -> PERF_OPT preserves active experiment group AND carries iteration forward (no split-brain!)
                st, _ = lr.rewind_stage(st, "PERF_OPT", reason="kernel regression, re-tune")
                self.assertEqual(st["research_iteration"], 3)
                self.assertEqual(st["experiments"][0]["status"], "DESIGNING")
                self.assertEqual(st["experiments"][0]["iteration"], 3)
                self.assertEqual(st["experiments"][0]["first_iteration"], 1)
                self.assertEqual(st["experiments"][0]["carried_from_iteration"], 2)
                # Carried experiment MUST be re-audited in iter=3 (cannot sneak back into EXP_EXECUTION!)
                with self.assertRaises(RuntimeError) as ctx_reaud:
                    lr.advance_stage(st, "EXP_EXECUTION")
                self.assertIn("STAGE_EXIT_AUDIT_PASS_REQUIRED", str(ctx_reaud.exception))
                # build_stage_evidence_pack includes exp metadata in PERF_OPT too
                ev_perf, _ = lr.build_stage_evidence_pack(st, "PERF_OPT", base, experiment_id="EXP-1")
                self.assertIn("EXP-1", ev_perf)
                self.assertIn("SpeedTest", ev_perf)

            # Expanded secret regex blocks cloud/infra secrets without false-positiving normal ML files
            for rel in (
                ".docker/config.json", ".pgpass", "terraform.tfstate", "terraform.tfstate.backup", ".envrc",
                "secrets/prod.yaml", "config/api_keys.json", "my_secret.yaml", "private_key.txt",
                "gcloud/application_default_credentials.json", "secrets_prod.yaml", "secret_tokens.json",
                "my_secret_prod.json", "aws_secret.txt", "db_password.env", "github_token.txt",
                "credentials.toml", "credentials.yaml", ".htpasswd",
            ):
                fp = base / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("S=1\n", encoding="utf-8")
                self.assertEqual(ee.compute_file_hashes([str(fp)], base), {}, f"should block {rel}")
            for rel in ("safe_model.py", "tokenizer.json", "token_stats.json", "model_config.yaml", "key_metrics.md", "train_key_ablation.py", "config/scheduler.yaml"):
                fp = base / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("ok=1\n", encoding="utf-8")
                self.assertEqual(len(ee.compute_file_hashes([str(fp)], base)), 1, f"should allow {rel}")

            # Malformed blocking_issues / issue_resolutions entries fail closed to REVISE
            for bad_bi in (
                '{"verdict":"APPROVE","blocking_issues":[{"id":"B1"}]}',
                '{"verdict":"APPROVE","blocking_issues":["   "]}',
                '{"verdict":"APPROVE","issue_resolutions":[{}]}',
                '{"verdict":"APPROVE","issue_resolutions":[{"id":"  ","status":"FIXED"}]}',
                '{"verdict":"APPROVE","issue_resolutions":[{"id":true,"status":"FIXED"}]}',
                '{"verdict":"APPROVE","issue_resolutions":[{"id":"B1","status":"MAYBE"}]}',
            ):
                self.assertEqual(ee.parse_structured_review("PERF_OPT_REVIEW", "GATE_REVIEW", bad_bi)["verdict"], "REVISE")

            # SESSION_ID / model reject traversal & path separators
            with self.assertRaises(ValueError):
                ee.build_codex_command(codex_bin="c", model="gpt-6.3-astra", effort="max", workdir=base, output_file=base / "o.txt", resume_session_id="../etc")
            with self.assertRaises(ValueError):
                ee.build_codex_command(codex_bin="c", model="gpt-6.3-astra", effort="max", workdir=base, output_file=base / "o.txt", resume_session_id="a/b")

            # Legacy _infer_auditor_role_id distinguishes RUN_FAIRNESS_AUDIT and RESULT_VERIFICATION
            self.assertEqual(lr._infer_auditor_role_id({"audit_type": "RUN_FAIRNESS_AUDIT", "auditor_role": "执行公平审核员"}), "experiment_auditor")
            self.assertEqual(lr._infer_auditor_role_id({"audit_type": "RESULT_VERIFICATION", "auditor_role": ""}), "result_verifier")

            # models.ResearchStage stays in exact parity with 7-stage v13.0 STAGE_ORDER
            import models as m
            self.assertEqual([s.value for s in m.ResearchStage], ["IDLE", *lr.STAGE_ORDER])
            # Early-stage upsert_agent error names the true target owner stage (PERF_OPT, not EXP_EXECUTION)
            st_early = lr.create_empty_state(router_conversation_id="router-owner", artifact_dir=str(base))
            st_early["research_stage"] = "IDEA_DESIGN"
            with self.assertRaises(RuntimeError) as ctx_owner:
                lr.upsert_agent(st_early, agent_id="PK-1", role_id="perf_kernel_engineer", conversation_id="cid-pk-1", experiment_id="EXP-1")
            self.assertIn("PERF_OPT", str(ctx_owner.exception))

            # Pass-5: PROVENANCE_PATTERN must be linear-time (no quadratic ReDoS) and reject '..py'
            import hashlib, time, handoff_auditor as ha, paper_fetcher as pf
            t0 = time.perf_counter()
            self.assertIsNone(ha.PROVENANCE_PATTERN.search("a.b" * 4000))
            self.assertLess((time.perf_counter() - t0), 0.5)
            self.assertIsNone(ha.PROVENANCE_PATTERN.search("..py"))
            self.assertIsNotNone(ha.PROVENANCE_PATTERN.search("a.b.py"))

            # Pass-5: G1 catches obfuscated speculative phrases (zero-width / spaces / uppercase)
            from models import AgentInstance, AgentStatus, HandoffPackage, LifeTrajectoryEvent
            out_ag = AgentInstance("A1", "chief_director", "Out", 1, AgentStatus.HANDOFF_AUDITING, 90000)
            aud_ag = AgentInstance("H1", "handoff_auditor", "Aud", 1, AgentStatus.ACTIVE, 1000)
            r_obf = ha.audit_handoff_package(
                HandoffPackage(
                    revision=1,
                    verified_facts=[{"claim": "未\u200b验证 单 SEED 稳赢 90%", "evidence": "a.py", "protocol": "seed=42"}],
                    disputed_or_unverified=[{"item": "risk", "evidence": "a.py"}],
                    open_hypotheses=[{"hypothesis": "h1"}],
                    known_pitfalls_and_failures=[{"pitfall": "p", "prohibition": "no", "evidence": "a.py"}],
                    exact_resume_breakpoint={"current_state": "1234567890", "first_atomic_action": "1234567890", "precheck_gate": "1234567890", "blockers": "1234567890"},
                    redline_checklist=[{"redline": "r1", "status": "OK"}, {"redline": "r2", "status": "OK"}, {"redline": "r3", "status": "OK"}],
                    inter_agent_commitments=[{"peer": "p", "item": "i", "status": "OPEN"}],
                    unresolved_blockers=[],
                    life_trajectory_snapshot=(
                        LifeTrajectoryEvent("2026-01-01", "P1", "s1", "detail one here", 10.0),
                        LifeTrajectoryEvent("2026-01-02", "P2", "s2", "detail two here", 30.0),
                        LifeTrajectoryEvent("2026-01-03", "P3", "s3", "detail three here", 70.0),
                    ),
                    life_summary={"core_contributions": ["c1"], "mistakes_and_reflections": ["m1"], "advice_to_successor": ["a1", "a2"]},
                ),
                out_ag,
                aud_ag,
            )
            self.assertFalse(next(g for g in r_obf.gate_scores if g.gate_id == "G1").passed)
            self.assertTrue(next(g for g in r_obf.gate_scores if g.gate_id == "G9").passed)

            # Pass-5: paper_fetcher rejects withdrawn/retracted comment overriding journal_ref, empty raw_content, embedded non-venue DOI
            self.assertEqual(
                pf.infer_acceptance_from_arxiv(journal_ref="ICML 2025", comment="Later withdrawn due to data error")["acceptance_status"],
                "PREPRINT_UNREVIEWED",
            )
            self.assertEqual(
                pf.infer_acceptance_from_arxiv(doi="10.9999/10.48550/fake")["acceptance_status"],
                "ACCEPTED",
            )
            with self.assertRaises(ValueError):
                pf.archive_verified_paper_local(
                    vault_dir=str(base / "pv"), arxiv_id="2501.00001", title="T", authors=["A"],
                    venue_year="2025", abstract_excerpt="x", extracted_metrics=[], key_hyperparams=[],
                    fetched_by="scout", raw_content=b"",
                )

            # Pass-5: external_expert blocks new secret variants & fails closed on exit-0 turn.failed JSONL
            for sec in ("aws_credentials.json", "gcp_credentials.yaml", "token.txt", "auth.yaml", ".git-credentials", ".aws/config"):
                self.assertIsNotNone(ee._SECRET_NAME_RE.search(f"/proj/{sec}"), sec)
            for ok_f in ("tokenizer.json", "tokens.txt", "secret_config.py"):
                self.assertIsNone(ee._SECRET_NAME_RE.search(f"/proj/{ok_f}"), ok_f)
            def _turn_failed_runner(cmd, **kw):
                import subprocess
                stdout = "\n".join([
                    json.dumps({"type": "thread.started", "thread_id": "tid-fail"}),
                    json.dumps({"type": "item.completed", "item": {"type": "agent_message", "phase": "final_answer", "text": '{"verdict":"APPROVE","blocking_issues":[]}'}}),
                    json.dumps({"type": "turn.failed", "error": {"message": "upstream reset"}}),
                ])
                return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")
            rec_tf = ee.run_codex_consultation(
                kind="PERF_OPT_REVIEW", mode="GATE_REVIEW", title="t", question="q",
                workdir=base, codex_bin="codex", runner=_turn_failed_runner,
            )
            self.assertEqual(rec_tf["status"], "FAILED")
            self.assertEqual(rec_tf["verdict"], "ERROR")
            self.assertIn("CODEX_TURN_FAILED", rec_tf["error"])

            # Pass-5: advance_stage PERF_OPT->EXP_EXECUTION falls back to external_consults when thread dict is missing
            st_fb = lr.create_empty_state(router_conversation_id="router-fb", artifact_dir=str(base))
            st_fb["research_stage"] = "PERF_OPT"
            lr.register_experiment(st_fb, exp_id="EXP-FB", name="FallbackLock", idea_id="IDEA-1", milestone="M1")
            lr.upsert_agent(st_fb, agent_id="PA-FB", role_id="perf_equiv_auditor", conversation_id="cid-pa-fb", experiment_id="EXP-FB")
            lr.register_audit(st_fb, audit_id="AUD-FB", audit_type="PERF_EQUIV_AUDIT", auditor_agent_id="PA-FB", target_subject="EXP-FB", target_label="EXP-FB", verdict="PASS", summary="ok", experiment_id="EXP-FB")
            kern = base / "fb_kernel.py"
            kern.write_text("x=1\n", encoding="utf-8")
            k_sha = hashlib.sha256(kern.read_bytes()).hexdigest()
            st_fb["external_consults"] = [
                {
                    "consult_id": "CODEX-FB1", "provider": "codex_cli", "mode": "GATE_REVIEW", "kind": "PERF_OPT_REVIEW",
                    "stage": "PERF_OPT", "iteration": 1, "experiment_id": "EXP-FB", "status": "COMPLETED",
                    "verdict": "APPROVE", "approved": True, "workdir": str(base),
                    "file_hashes": {"fb_kernel.py": k_sha}, "blocking_issues": [], "minor_notes": [],
                },
                {
                    "consult_id": "CODEX-FB2", "provider": "codex_cli", "mode": "GATE_REVIEW", "kind": "PERF_OPT_REVIEW",
                    "stage": "PERF_OPT", "iteration": 1, "experiment_id": "EXP-FB", "expert_slot": 2, "status": "COMPLETED",
                    "verdict": "APPROVE", "approved": True, "workdir": str(base),
                    "file_hashes": {"fb_kernel.py": k_sha}, "blocking_issues": [], "minor_notes": [],
                },
                {
                    "consult_id": "CODEX-FB3", "provider": "codex_cli", "mode": "GATE_REVIEW", "kind": "PERF_OPT_REVIEW",
                    "stage": "PERF_OPT", "iteration": 1, "experiment_id": "EXP-FB", "expert_slot": 3, "status": "COMPLETED",
                    "verdict": "APPROVE", "approved": True, "workdir": str(base),
                    "file_hashes": {"fb_kernel.py": k_sha}, "blocking_issues": [], "minor_notes": [],
                },
            ]
            st_fb["external_expert_threads"] = {}
            lr.advance_stage(st_fb, "EXP_EXECUTION", archive_previous_stage_agents=False)
            self.assertEqual(st_fb["perf_locked_hashes"]["iter1#EXP-FB"]["file_hashes"]["fb_kernel.py"], k_sha)

            # Pass-5: complete_agent_rotation rejects mismatched handoff scope BEFORE mutating state["agents"]
            st_rot = lr.create_empty_state(router_conversation_id="router-rot", artifact_dir=str(base))
            st_rot["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st_rot, exp_id="EXP-A", name="A", idea_id="I1", milestone="M1")
            lr.upsert_agent(st_rot, agent_id="ENG-A", role_id="research_engineer", conversation_id="cid-eng-a", experiment_id="EXP-A")
            st_rot["handoffs"] = [{
                "handoff_id": "HO-BADSCOPE", "outgoing_agent_id": "ENG-A", "role_id": "research_engineer",
                "experiment_id": "EXP-OTHER", "scope_tag": "", "status": "APPROVED_READY_TRANSFER",
                "audit_history": [{"verdict": "PASS"}],
            }]
            with self.assertRaises(PermissionError) as ctx_sc:
                lr.complete_agent_rotation(
                    st_rot, handoff_id="HO-BADSCOPE", outgoing_agent_id="ENG-A",
                    incoming_agent_id="ENG-A2", incoming_conversation_id="cid-eng-a2",
                    life_summary={"core_contributions": ["c1"], "mistakes_and_reflections": ["m1"], "advice_to_successor": ["a1", "a2"]},
                )
            self.assertIn("HANDOFF_SCOPE_MISMATCH", str(ctx_sc.exception))
            self.assertTrue(any(a["agent_id"] == "ENG-A" for a in st_rot["agents"]))
            self.assertEqual(len(st_rot["archived_agents"]), 0)

            # Pass-6: subagent_specs.json prompts contain zero stale v12 / stage-5 VERIFY_CONCLUDE / stage 2-5 strings
            specs_txt = (REPO_ROOT / "references" / "subagent_specs.json").read_text(encoding="utf-8")
            for stale_tok in ("v12.1", "v12.3", "【心泉科研生态系统 v12】", "阶段 5 (VERIFY_CONCLUDE)", "阶段 2–5"):
                self.assertNotIn(stale_tok, specs_txt, f"stale token in subagent_specs.json: {stale_tok}")

            # Pass-6: Track-scoped SUPREME_OVERRIDE must NOT swallow an untracked VETO_BLOCKER
            st_ov = lr.create_empty_state(router_conversation_id="router-ov", artifact_dir=str(base))
            st_ov["research_stage"] = "CODE_IMPL"
            st_ov["audits"] = [
                {"audit_id": "AUD-OV", "stage": "CODE_IMPL", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "track_B", "verdict": "SUPREME_OVERRIDE"},
                {"audit_id": "AUD-VT", "stage": "CODE_IMPL", "iteration": 1, "experiment_id": "EXP-1", "audit_track": "", "verdict": "VETO_BLOCKER", "findings": [{"resolved": False}]},
            ]
            unres = lr.get_unresolved_stage_vetoes(st_ov, "CODE_IMPL", iteration=1)
            self.assertEqual([a["audit_id"] for a in unres], ["AUD-VT"])

            # Dynamic domain-agnostic paper taxonomy & optional classification fields
            st_tax = lr.create_empty_state(router_conversation_id="router-tax", artifact_dir=str(base))
            tax = lr.set_paper_taxonomy(st_tax, [
                {"id": "reward_model", "label": "Reward Modeling", "desc": "RM papers"},
                {"id": "policy_opt", "label": "Policy Optimization", "desc": "PPO/GRPO"},
            ])
            self.assertEqual([t["id"] for t in tax], ["reward_model", "policy_opt"])
            with self.assertRaises(ValueError):
                lr.set_paper_taxonomy(st_tax, [{"id": "dup", "label": "A"}, {"id": "dup", "label": "B"}])
            p_cls = pf.archive_verified_paper_local(
                vault_dir=str(base / "pv_cls"), arxiv_id="2601.12345", title="Domain Agnostic Paper",
                authors=["Alice"], venue_year="ICLR 2026", abstract_excerpt="abs",
                extracted_metrics=["m1"], key_hyperparams=["h1"], fetched_by="scout_rm",
                raw_content=b"%PDF-1.4\n" + b"0" * 1200, acceptance_status="ACCEPTED",
                accepted_venue="ICLR 2026", acceptance_evidence="test",
            )
            p_dict = {**p_cls.__dict__, "topic": "reward_model", "tags": ["rl", " alignment "], "paper_role": "core_baseline", "origin_stage": "SURVEY", "classification_note": "main baseline"}
            saved_p = lr.register_paper(st_tax, p_dict)
            self.assertEqual(saved_p["topic"], "reward_model")
            self.assertEqual(saved_p["tags"], ["rl", "alignment"])
            self.assertEqual(saved_p["paper_role"], "CORE_BASELINE")
            self.assertEqual(saved_p["origin_stage"], "SURVEY")
            with self.assertRaises(ValueError):
                lr.register_paper(st_tax, {**p_cls.__dict__, "paper_role": "BOGUS_ROLE"})
            tabs_src = (REPO_ROOT / "assets" / "dashboard_tabs.js").read_text(encoding="utf-8")
            for kw in ("MXFP8", "MXFP4", "FP8", "FP4"):
                self.assertNotIn(kw, tabs_src, f"hardcoded domain keyword in dashboard_tabs.js: {kw}")

            # Unrestricted parallel multi-instance spawning for every non-singleton role (chief remains singleton)
            self.assertEqual(lr.SINGLETON_ROLES, {"chief_director"})
            st_par = lr.create_empty_state(router_conversation_id="router-par", artifact_dir=str(base))
            st_par["research_stage"] = "EXP_PLAN"
            lr.upsert_agent(st_par, agent_id="CH-1", role_id="chief_director", conversation_id="cid-ch1")
            with self.assertRaises(RuntimeError) as ctx_s:
                lr.upsert_agent(st_par, agent_id="CH-2", role_id="chief_director", conversation_id="cid-ch2")
            self.assertIn("SINGLETON_ROLE_VIOLATION", str(ctx_s.exception))
            for i, tag in enumerate(("matrix", "vram_ledger", "stats_power"), 1):
                lr.upsert_agent(st_par, agent_id=f"DES-{i}", role_id="experiment_designer", scope_tag=tag, conversation_id=f"cid-des-{i}")
            for i, tag in enumerate(("audit_cost", "audit_fairness"), 1):
                lr.upsert_agent(st_par, agent_id=f"PA-{i}", role_id="plan_fairness_auditor", scope_tag=tag, conversation_id=f"cid-pa-{i}")
            for i, tag in enumerate(("ho_a", "ho_b"), 1):
                lr.upsert_agent(st_par, agent_id=f"HO-{i}", role_id="handoff_auditor", scope_tag=tag, conversation_id=f"cid-ho-{i}")
            # One parallel auditor PASS must NOT erase the other parallel auditor's unresolved VETO_BLOCKER
            lr.register_audit(st_par, audit_id="AUD-PA1", auditor_agent_id="PA-1", target_subject="cost", audit_type="COST_AUDIT", verdict="VETO_BLOCKER", summary="over budget")
            lr.register_audit(st_par, audit_id="AUD-PA2", auditor_agent_id="PA-2", target_subject="fairness", audit_type="FAIRNESS_AUDIT", verdict="PASS", summary="fair")
            self.assertEqual([v["audit_id"] for v in lr.get_unresolved_stage_vetoes(st_par, "EXP_PLAN")], ["AUD-PA1"])

            # Default 3-pair governance pool (3 handoff_auditor + 3 archivist_scribe) and 3 concurrent Codex slots
            self.assertEqual(lr.GOVERNANCE_PAIR_POOL_SIZE, 3)
            self.assertEqual(lr.EXTERNAL_EXPERT_POOL_SIZE, 3)
            lr.upsert_agent(st_par, agent_id="HO-3", role_id="handoff_auditor", scope_tag="ho_c", conversation_id="cid-ho-3")
            for i, tag in enumerate(("ar_a", "ar_b", "ar_c"), 1):
                lr.upsert_agent(st_par, agent_id=f"AR-{i}", role_id="archivist_scribe", scope_tag=tag, conversation_id=f"cid-ar-{i}")
            def _ok_disc_runner(cmd, **kw):
                import subprocess
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout="\n".join([
                        json.dumps({"type": "thread.started", "thread_id": "tid-slot"}),
                        json.dumps({"type": "item.completed", "item": {"type": "agent_message", "phase": "final_answer", "text": "note\nVERDICT: DISCUSSION_NOTE"}}),
                    ]),
                    stderr="",
                )
            r_s1 = lr.consult_external_expert(st_par, kind="CUSTOM", mode="DISCUSSION", expert_slot=1, title="s1", question="q1", workdir=base, codex_bin="codex", runner=_ok_disc_runner)
            r_s2 = lr.consult_external_expert(st_par, kind="CUSTOM", mode="DISCUSSION", expert_slot=2, title="s2", question="q2", workdir=base, codex_bin="codex", runner=_ok_disc_runner)
            r_s3 = lr.consult_external_expert(st_par, kind="CUSTOM", mode="DISCUSSION", expert_slot=3, title="s3", question="q3", workdir=base, codex_bin="codex", runner=_ok_disc_runner)
            self.assertEqual([r_s1["expert_slot"], r_s2["expert_slot"], r_s3["expert_slot"]], [1, 2, 3])
            for bad_slot in (0, 4, True, "1"):
                with self.assertRaises(ValueError):
                    lr.consult_external_expert(st_par, kind="CUSTOM", mode="DISCUSSION", expert_slot=bad_slot, title="bad", question="q", workdir=base, codex_bin="codex", runner=_ok_disc_runner)
            pool_st = lr.get_external_expert_pool_status(st_par)
            self.assertEqual([p["slot"] for p in pool_st], [1, 2, 3])
            self.assertTrue(all(p["consult_count"] == 1 for p in pool_st))
            # Legacy records without expert_slot belong strictly to Slot #1 (never smeared onto idle #2/#3!)
            st_legacy_slot = lr.create_empty_state(router_conversation_id="router-ls", artifact_dir=str(base))
            st_legacy_slot["external_consults"] = [
                {"consult_id": "OLD-1", "verdict": "REVISE"},
                {"consult_id": "OLD-2", "verdict": "REVISE"},
                {"consult_id": "OLD-3", "verdict": "REVISE"},
            ]
            lp = lr.get_external_expert_pool_status(st_legacy_slot)
            self.assertEqual([p["consult_count"] for p in lp], [3, 0, 0])
            self.assertEqual(lp[1]["latest_verdict"], "")
            self.assertEqual(lp[2]["latest_verdict"], "")

            # paper_fetcher.normalize_arxiv_id rejects path traversal characters while keeping valid URLs
            import paper_fetcher as pf
            self.assertEqual(pf.normalize_arxiv_id("https://arxiv.org/abs/2501.00001v2"), "2501.00001v2")
            for bad_aid in ("2501.00001/../../evil", "2501.00001\\evil", None):
                with self.assertRaises(ValueError):
                    pf.normalize_arxiv_id(bad_aid)  # type: ignore[arg-type]

                # 5. UI STAGE_ALLOWED_UI exact parity + 3 new SVG icons
                g_js = (REPO_ROOT / "assets" / "dashboard_graph.js").read_text(encoding="utf-8")
                for role in ("perf_kernel_engineer", "perf_equiv_auditor", "exp_runner"):
                    self.assertIn(f"{role}:", g_js)
                m_ui = re.search(r"const STAGE_ALLOWED_UI = \{(.*?)\};", g_js, re.S)
                self.assertIsNotNone(m_ui)
                ui_map = {}
                for st_name, roles_raw in re.findall(r"(\w+):\s*new Set\(\[(.*?)\]\)", m_ui.group(1)):
                    ui_map[st_name] = set(re.findall(r'"([^"]+)"', roles_raw))
                self.assertEqual(ui_map, lr.STAGE_ALLOWED_ROLES)


    def test_v13_1_3slot_parallel_sharded_unanimous_gate_and_legacy_state(self) -> None:
        """v13.1 regression: 3-slot parallel sharded GATE_REVIEW, atomic merge, 3/3 unanimous hard lock, per-slot resume & STALE, PERF_OPT union lock, arbitration & legacy compatibility."""
        import subprocess
        import threading

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            lr.set_base_dir(base)
            f1 = base / "shard_math.md"
            f2 = base / "shard_code.py"
            f3 = base / "shard_budget.md"
            f1.write_text("# Math v1\n", encoding="utf-8")
            f2.write_text("def op(x): return x + 1\n", encoding="utf-8")
            f3.write_text("# Budget v1\n", encoding="utf-8")

            st = lr.create_empty_state(router_conversation_id="r-v131", artifact_dir=td)
            st["research_stage"] = "EXP_PLAN"
            lr.upsert_agent(st, agent_id="PF1", role_id="plan_fairness_auditor", conversation_id="cid-pf1")
            lr.register_audit(st, audit_id="AUD-S3-OK", auditor_agent_id="PF1", target_subject="plan", audit_type="PLAN_FAIRNESS", verdict="PASS", summary="ok")

            # 1. Truly concurrent 3-slot parallel execution verified with Barrier(3)!
            barrier = threading.Barrier(3, timeout=5.0)
            seen_lock = threading.Lock()
            seen_cmds: list[dict[str, object]] = []

            def _mk_barrier_runner(payload: dict[str, object], sid: str, *, wait_barrier: bool = True):
                reply = "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"

                def _runner(cmd, **kw):
                    if wait_barrier:
                        barrier.wait()
                    with seen_lock:
                        seen_cmds.append({"cmd": list(cmd), "input": kw.get("input", ""), "sid": sid})
                    out_idx = cmd.index("-o") + 1
                    pathlib.Path(cmd[out_idx]).write_text(reply, encoding="utf-8")
                    jsonl = "\n".join([
                        json.dumps({"type": "thread.started", "thread_id": sid}),
                        json.dumps({"type": "item.completed", "item": {"type": "agent_message", "phase": "final_answer", "text": reply}}),
                    ])
                    return subprocess.CompletedProcess(cmd, 0, stdout=jsonl, stderr="")

                return _runner

            recs = lr.consult_external_expert_parallel(
                st,
                [
                    {
                        "kind": "PLAN_REVIEW", "expert_slot": 1, "shard_scope": "B1/B4/B5 量化数学",
                        "title": "Math shard R1", "question": "check math", "attached_files": [str(f1)], "workdir": base,
                        "codex_bin": "codex",
                        "runner": _mk_barrier_runner({"verdict": "APPROVE", "summary": "math ok"}, "11111111-1111-1111-1111-111111111111"),
                    },
                    {
                        "kind": "PLAN_REVIEW", "expert_slot": 2, "shard_scope": "代码边界与数值精度",
                        "title": "Code shard R1", "question": "check code", "attached_files": [str(f2)], "workdir": base,
                        "codex_bin": "codex",
                        "runner": _mk_barrier_runner(
                            {"verdict": "REVISE", "summary": "fix edge case", "blocking_issues": [{"id": "B2", "location": "shard_code.py:1", "description": "overflow", "status": "OPEN"}]},
                            "22222222-2222-2222-2222-222222222222",
                        ),
                    },
                    {
                        "kind": "PLAN_REVIEW", "expert_slot": 3, "shard_scope": "卡时预算与显著性",
                        "title": "Budget shard R1", "question": "check budget", "attached_files": [str(f3)], "workdir": base,
                        "codex_bin": "codex",
                        "runner": _mk_barrier_runner({"verdict": "APPROVE", "summary": "budget ok"}, "33333333-3333-3333-3333-333333333333"),
                    },
                ],
                max_workers=3,
            )
            self.assertEqual(len(recs), 3)
            self.assertEqual(len(st["external_consults"]), 3)
            self.assertEqual(len(st["external_expert_threads"]), 3)
            self.assertEqual(
                set(st["external_expert_threads"].keys()),
                {"EXP_PLAN#iter1#STAGE#slot1", "EXP_PLAN#iter1#STAGE#slot2", "EXP_PLAN#iter1#STAGE#slot3"},
            )
            self.assertEqual(st["external_expert_running"], {})
            self.assertEqual(st["external_expert_threads"]["EXP_PLAN#iter1#STAGE#slot2"]["shard_scope"], "代码边界与数值精度")

            # Duplicate slot in same parallel batch MUST fail fast!
            with self.assertRaises(ValueError) as ctx_dup:
                lr.consult_external_expert_parallel(
                    st,
                    [
                        {"kind": "PLAN_REVIEW", "expert_slot": 1, "title": "a", "question": "q", "workdir": base, "codex_bin": "codex"},
                        {"kind": "PLAN_REVIEW", "expert_slot": 1, "title": "b", "question": "q", "workdir": base, "codex_bin": "codex"},
                    ],
                )
            self.assertIn("DUPLICATE_PARALLEL_EXTERNAL_SLOT", str(ctx_dup.exception))

            # 2. 2/3 APPROVE (slot 2 REVISE) MUST block advance_stage() and expose per_slot_status!
            g_2of3 = lr.get_external_expert_gate_status(st)
            self.assertFalse(g_2of3["approved"])
            pss = g_2of3["per_slot_status"]
            self.assertEqual(pss["approved_slots"], [1, 3])
            self.assertEqual(pss["revise_slots"], [2])
            self.assertEqual(pss["approved_count"], 2)
            self.assertEqual(pss["required_count"], 3)
            with self.assertRaises(RuntimeError) as ctx_2of3:
                lr.advance_stage(st, "CODE_IMPL")
            self.assertIn("票数=2/3", str(ctx_2of3.exception))
            self.assertIn("approved=[1, 3]", str(ctx_2of3.exception))
            self.assertIn("revise=[2]", str(ctx_2of3.exception))

            # Also verify 1/3 APPROVE blocks cleanly
            st_1of3 = lr.create_empty_state(router_conversation_id="r-1of3", artifact_dir=td)
            st_1of3["research_stage"] = "EXP_PLAN"
            lr.upsert_agent(st_1of3, agent_id="PFX", role_id="plan_fairness_auditor", conversation_id="cid-pfx")
            lr.register_audit(st_1of3, audit_id="AUD-1OF3", auditor_agent_id="PFX", target_subject="plan", audit_type="PLAN_FAIRNESS", verdict="PASS", summary="ok")
            lr.consult_external_expert(
                st_1of3, kind="PLAN_REVIEW", expert_slot=1, title="only slot 1", question="q", attached_files=[str(f1)], workdir=base,
                codex_bin="codex", runner=_mk_barrier_runner({"verdict": "APPROVE", "summary": "ok"}, "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", wait_barrier=False),
            )
            with self.assertRaises(RuntimeError) as ctx_1of3:
                lr.advance_stage(st_1of3, "CODE_IMPL")
            self.assertIn("票数=1/3", str(ctx_1of3.exception))
            self.assertIn("pending=[2, 3]", str(ctx_1of3.exception))

            # 3. Round 2 on slot 2 ONLY resumes slot 2's own session & open_issues (does NOT touch slot 1/3 threads!)
            f2.write_text("def op(x): return float(x) + 1.0\n", encoding="utf-8")
            seen_cmds.clear()
            r2_s2 = lr.consult_external_expert(
                st, kind="PLAN_REVIEW", expert_slot=2, title="Code shard R2", question="recheck B2",
                attached_files=[str(f2)], workdir=base, codex_bin="codex",
                runner=_mk_barrier_runner(
                    {"verdict": "APPROVE", "summary": "B2 fixed", "blocking_issues": [], "issue_resolutions": [{"id": "B2", "status": "FIXED", "evidence": "cast float"}]},
                    "22222222-2222-2222-2222-222222222222", wait_barrier=False,
                ),
            )
            self.assertEqual(r2_s2["review_round"], 2)
            self.assertIn("22222222-2222-2222-2222-222222222222", seen_cmds[-1]["cmd"])
            self.assertIn("B2", str(seen_cmds[-1]["input"]))
            self.assertEqual(st["external_expert_threads"]["EXP_PLAN#iter1#STAGE#slot1"]["round"], 1)
            self.assertEqual(st["external_expert_threads"]["EXP_PLAN#iter1#STAGE#slot3"]["round"], 1)

            # 4. All 3/3 APPROVE, then tamper slot 3's file -> STALE blocks advance_stage()!
            self.assertTrue(lr.get_external_expert_gate_status(st)["approved"])
            f3.write_text("# Budget v2 TAMPERED\n", encoding="utf-8")
            g_stale = lr.get_external_expert_gate_status(st)
            self.assertFalse(g_stale["approved"])
            self.assertEqual(g_stale["status"], "STALE")
            self.assertEqual(g_stale["per_slot_status"]["stale_slots"], [3])
            with self.assertRaises(RuntimeError) as ctx_st:
                lr.advance_stage(st, "CODE_IMPL")
            self.assertIn("stale=[3]", str(ctx_st.exception))

            # Re-approve slot 3 -> 3/3 clean APPROVE advances stage!
            lr.consult_external_expert(
                st, kind="PLAN_REVIEW", expert_slot=3, title="Budget shard R2", question="recheck budget",
                attached_files=[str(f3)], workdir=base, codex_bin="codex",
                runner=_mk_barrier_runner({"verdict": "APPROVE", "summary": "budget v2 ok"}, "33333333-3333-3333-3333-333333333333", wait_barrier=False),
            )
            st, _ = lr.advance_stage(st, "CODE_IMPL")
            self.assertEqual(st["research_stage"], "CODE_IMPL")

            # 5. PERF_OPT -> EXP_EXECUTION locks UNION of all 3 slots' file_hashes (slot 3 tamper caught!)
            st["research_stage"] = "PERF_OPT"
            lr.register_experiment(st, exp_id="EXP-U", name="UnionLock")
            lr.upsert_agent(st, agent_id="PAU", role_id="perf_equiv_auditor", experiment_id="EXP-U", conversation_id="cid-pau")
            lr.register_audit(st, audit_id="AUD-PU", auditor_agent_id="PAU", target_subject="EXP-U", audit_type="PERF_EQUIV_AUDIT", verdict="PASS", summary="ok")
            k1 = base / "k1.py"
            k2 = base / "k2.py"
            k3 = base / "k3.py"
            for kf in (k1, k2, k3):
                kf.write_text("# kernel\n", encoding="utf-8")
            lr.consult_external_expert_parallel(
                st,
                [
                    {"kind": "PERF_OPT_REVIEW", "experiment_id": "EXP-U", "expert_slot": s, "shard_scope": f"核#{s}", "title": f"k{s}", "question": "q", "attached_files": [str(kf)], "workdir": base, "codex_bin": "codex", "runner": _mk_barrier_runner({"verdict": "APPROVE", "summary": "ok"}, f"44444444-4444-4444-4444-44444444440{s}")}
                    for s, kf in ((1, k1), (2, k2), (3, k3))
                ],
            )
            st, _ = lr.advance_stage(st, "EXP_EXECUTION")
            self.assertEqual(set(st["perf_locked_hashes"]["iter1#EXP-U"]["file_hashes"].keys()), {"k1.py", "k2.py", "k3.py"})
            k3.write_text("# kernel TAMPERED\n", encoding="utf-8")
            g_perf_tamper = lr.get_external_expert_gate_status(st)
            self.assertEqual(g_perf_tamper["status"], "STALE")
            self.assertTrue(any(sf["path"] == "k3.py" and "PERF_LOCK_MODIFIED" in sf["reason"] for sf in g_perf_tamper["stale_files"]))

            # 6. Running marker shows ONLY active slot running; record_external_consult_result clears it atomically!
            lr.mark_external_expert_slot_running(st, expert_slot=2, stage="EXP_EXECUTION", experiment_id="EXP-U", mode="GATE_REVIEW", shard_scope="核#2", title="running test", persist=False)
            g_run = lr.get_external_expert_gate_status(st, experiment_id="EXP-U")
            self.assertEqual(g_run["per_slot"]["2"]["status"], "RUNNING")
            self.assertTrue(g_run["per_slot"]["2"]["running"])
            self.assertFalse(g_run["per_slot"]["1"]["running"])
            self.assertFalse(g_run["per_slot"]["3"]["running"])
            lr.clear_external_expert_slot_running(st, expert_slot=2, persist=False)

            # 7. Legacy un-slotted state.json compatibility + single-slot arbitration isolation
            st_leg = lr.create_empty_state(router_conversation_id="r-leg", artifact_dir=td)
            st_leg["research_stage"] = "IDEA_DESIGN"
            st_leg["external_consults"] = [
                {
                    "consult_id": "OLD-CODEX-1", "stage": "IDEA_DESIGN", "iteration": 1, "experiment_id": "",
                    "mode": "GATE_REVIEW", "kind": "IDEA_REVIEW", "verdict": "REVISE", "status": "COMPLETED",
                    "blocking_issues": [{"id": "B5", "description": "legacy issue", "status": "OPEN"}],
                    "file_hashes": {},
                }
            ]
            st_leg["external_expert_threads"] = {"IDEA_DESIGN#iter1#STAGE": {"round": 2, "open_issues": [{"id": "B5", "status": "OPEN"}], "file_hashes": {}}}
            gl = lr.get_external_expert_gate_status(st_leg)
            self.assertEqual(gl["per_slot"]["1"]["status"], "NEEDS_REVISION")
            self.assertEqual(gl["per_slot"]["2"]["status"], "PENDING")
            self.assertEqual(gl["per_slot"]["3"]["status"], "PENDING")
            self.assertEqual(gl["per_slot_status"]["approved_count"], 0)
            # Single-slot arbitration approves ONLY slot 1 (never fabricates slot 2/3 approvals!)
            arb_leg = lr.resolve_external_arbitration(st_leg, decision="ACCEPT_APPROVE", expert_slot=1, reason="legacy slot 1 ok")
            self.assertEqual(arb_leg["expert_slot"], 1)
            gl_after = lr.get_external_expert_gate_status(st_leg)
            self.assertEqual(gl_after["per_slot"]["1"]["status"], "APPROVED")
            self.assertEqual(gl_after["per_slot"]["2"]["status"], "PENDING")
            self.assertFalse(gl_after["approved"])
            # Rendering legacy state works cleanly and exposes unanimous progress bar
            leg_html = pathlib.Path(lr.render_dashboard(st_leg, artifact_html_path=base / "leg.html", mirror_html_path=None)).read_text(encoding="utf-8")
            self.assertIn("外援全票门控：", leg_html)
            self.assertIn("per_slot_status", leg_html)

            # 8. Audit bugfix regressions:
            # (a) Round 2 omitting shard_scope MUST still inherit prev_thread shard_scope into prompt header!
            st_inh = lr.create_empty_state(router_conversation_id="r-inh", artifact_dir=td)
            st_inh["research_stage"] = "EXP_PLAN"
            inh_inputs: list[str] = []
            def _cap_runner(payload, sid):
                reply = "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"
                def _r(cmd, **kw):
                    inh_inputs.append(str(kw.get("input", "")))
                    pathlib.Path(cmd[cmd.index("-o") + 1]).write_text(reply, encoding="utf-8")
                    return subprocess.CompletedProcess(cmd, 0, stdout="\n".join([
                        json.dumps({"type": "thread.started", "thread_id": sid}),
                        json.dumps({"type": "item.completed", "item": {"type": "agent_message", "phase": "final_answer", "text": reply}}),
                    ]), stderr="")
                return _r
            lr.consult_external_expert(st_inh, kind="PLAN_REVIEW", expert_slot=2, shard_scope="显存与通信开销", title="R1", question="q1", workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "REVISE", "summary": "r1"}, "55555555-5555-5555-5555-555555555555"))
            lr.consult_external_expert(st_inh, kind="PLAN_REVIEW", expert_slot=2, title="R2", question="q2", workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "APPROVE", "summary": "r2"}, "55555555-5555-5555-5555-555555555555"))
            self.assertIn("显存与通信开销", inh_inputs[-1])

            # (b) Two-pass parallel slot allocation: [None, 1] assigns task 0 to slot 2 without false collision!
            par_mix = lr.consult_external_expert_parallel(
                st_inh,
                [
                    {"kind": "PLAN_REVIEW", "expert_slot": None, "title": "auto slot", "question": "q", "workdir": base, "codex_bin": "codex", "runner": _cap_runner({"verdict": "APPROVE", "summary": "auto"}, "66666666-6666-6666-6666-666666666661")},
                    {"kind": "PLAN_REVIEW", "expert_slot": 1, "title": "explicit slot 1", "question": "q", "workdir": base, "codex_bin": "codex", "runner": _cap_runner({"verdict": "APPROVE", "summary": "s1"}, "66666666-6666-6666-6666-666666666662")},
                ],
                max_workers=2,
            )
            self.assertEqual([r["expert_slot"] for r in par_mix], [2, 1])

            # (c) Lifecycle hooks clear stuck external_expert_running markers
            lr.mark_external_expert_slot_running(st_inh, expert_slot=1, stage="EXP_PLAN", mode="GATE_REVIEW", title="stuck", persist=False)
            lr.emergency_stop(st_inh, reason="stop clears running")
            self.assertEqual(st_inh["external_expert_running"], {})
            st_inh = lr.resume_ecosystem(st_inh, note="resume")
            lr.mark_external_expert_slot_running(st_inh, expert_slot=3, stage="EXP_PLAN", mode="GATE_REVIEW", title="stuck2", persist=False)
            st_inh, _ = lr.rewind_stage(st_inh, "SURVEY", reason="reset", rewind_kind="SCOPE_RESET")
            self.assertEqual(st_inh["external_expert_running"], {})
            lr.mark_external_expert_slot_running(st_inh, expert_slot=2, stage="SURVEY", mode="GATE_REVIEW", title="stuck3", persist=False)
            st_inh = lr.adopt_workspace_in_new_session(st_inh, router_conversation_id="r-adopt-clear", artifact_dir=td, live_subagents=[])
            self.assertEqual(st_inh["external_expert_running"], {})

            # (d) PERF_OPT -> EXP_EXECUTION override lock MUST ignore rejected (REVISE) thread hashes
            st_ov = lr.create_empty_state(router_conversation_id="r-ov", artifact_dir=td)
            st_ov["research_stage"] = "PERF_OPT"
            lr.register_experiment(st_ov, exp_id="EXP-OV", name="OverrideLock")
            bad_f = base / "rejected_draft.py"
            ok_f = base / "approved_op.py"
            bad_f.write_text("# rejected\n", encoding="utf-8")
            ok_f.write_text("# approved\n", encoding="utf-8")
            lr.consult_external_expert(st_ov, kind="PERF_OPT_REVIEW", experiment_id="EXP-OV", expert_slot=1, title="ok1", question="q", attached_files=[str(ok_f)], workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "APPROVE", "summary": "ok"}, "77777777-7777-7777-7777-777777777771"))
            lr.consult_external_expert(st_ov, kind="PERF_OPT_REVIEW", experiment_id="EXP-OV", expert_slot=2, title="rej2", question="q", attached_files=[str(bad_f)], workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "REVISE", "summary": "bad", "blocking_issues": [{"id": "B9", "description": "slow", "status": "OPEN"}]}, "77777777-7777-7777-7777-777777777772"))
            st_ov, _ = lr.advance_stage(st_ov, "EXP_EXECUTION", supreme_override_reason="test lock skips rejected")
            self.assertEqual(set(st_ov["perf_locked_hashes"]["iter1#EXP-OV"]["file_hashes"].keys()), {"approved_op.py"})

            # (e) Multi-experiment aggregate tags experiment_id on stale_files & open_blockers
            bad_f.write_text("# changed\n", encoding="utf-8")
            st_me = lr.create_empty_state(router_conversation_id="r-me", artifact_dir=td)
            st_me["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st_me, exp_id="EXP-A", name="A")
            lr.register_experiment(st_me, exp_id="EXP-B", name="B")
            lr.consult_external_expert(st_me, kind="CODE_REVIEW", experiment_id="EXP-A", expert_slot=1, title="a1", question="q", attached_files=[str(bad_f)], workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "REVISE", "summary": "bad", "blocking_issues": [{"id": "BA", "description": "bug A", "status": "OPEN"}]}, "88888888-8888-8888-8888-888888888881"))
            g_me = lr.get_external_expert_gate_status(st_me)
            self.assertEqual(g_me["open_blockers"][0]["experiment_id"], "EXP-A")

            # (f) Pass-2 audit regressions:
            # - _resolve_live_log_path blocks traversal in consult_id
            self.assertEqual(lr._resolve_live_log_path({"consult_id": "../../secret", "report_md_path": str(base / "r.md")}), "")
            # - record_external_consult_result accepts explicit expert_slot=None as legacy slot 1
            st_none = lr.create_empty_state(router_conversation_id="r-none", artifact_dir=td)
            st_none["research_stage"] = "EXP_PLAN"
            merged_none = lr.record_external_consult_result(
                st_none,
                {"consult_id": "LEG-NONE", "mode": "GATE_REVIEW", "kind": "PLAN_REVIEW", "stage": "EXP_PLAN", "iteration": 1, "expert_slot": None, "status": "COMPLETED", "verdict": "APPROVE", "approved": True, "summary": "ok", "file_hashes": {}},
                persist=False,
            )
            self.assertEqual(merged_none["expert_slot"], 1)
            # - FORCE_REVISE updates thread last_verdict so PERF_OPT override lock never locks revoked hashes
            st_rev = lr.create_empty_state(router_conversation_id="r-rev", artifact_dir=td)
            st_rev["research_stage"] = "PERF_OPT"
            lr.register_experiment(st_rev, exp_id="EXP-REV", name="RevLock")
            lr.consult_external_expert(st_rev, kind="PERF_OPT_REVIEW", experiment_id="EXP-REV", expert_slot=1, title="ok", question="q", attached_files=[str(ok_f)], workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "APPROVE", "summary": "ok"}, "99999999-9999-9999-9999-999999999991"))
            lr.resolve_external_arbitration(st_rev, decision="FORCE_REVISE", experiment_id="EXP-REV", expert_slot=1, reason="rework slot 1")
            self.assertEqual(st_rev["external_expert_threads"]["PERF_OPT#iter1#EXP-REV#slot1"]["last_verdict"], "REVISE")
            st_rev, _ = lr.advance_stage(st_rev, "EXP_EXECUTION", supreme_override_reason="skip revoked lock")
            self.assertNotIn("iter1#EXP-REV", st_rev["perf_locked_hashes"])
            # - consult_external_expert_parallel ignores stray reserved_slots key safely
            lr.consult_external_expert_parallel(
                st_none,
                [{"kind": "PLAN_REVIEW", "expert_slot": 2, "reserved_slots": {1}, "title": "safe", "question": "q", "workdir": base, "codex_bin": "codex", "runner": _cap_runner({"verdict": "APPROVE", "summary": "ok"}, "99999999-9999-9999-9999-999999999992")}],
            )
            # - Conflict (internal VETO_BLOCKER + external APPROVE) logs non-approval note
            st_conf = lr.create_empty_state(router_conversation_id="r-conf", artifact_dir=td)
            st_conf["research_stage"] = "EXP_PLAN"
            lr.upsert_agent(st_conf, agent_id="PFC", role_id="plan_fairness_auditor", conversation_id="cid-pfc")
            lr.register_audit(st_conf, audit_id="AUD-V", auditor_agent_id="PFC", target_subject="plan", audit_type="PLAN_FAIRNESS", verdict="VETO_BLOCKER", summary="veto")
            rc = lr.consult_external_expert(st_conf, kind="PLAN_REVIEW", expert_slot=1, title="c", question="q", workdir=base, codex_bin="codex", runner=_cap_runner({"verdict": "APPROVE", "summary": "approve?"}, "99999999-9999-9999-9999-999999999993"))
            self.assertTrue(rc["conflict_detected"])
            self.assertNotIn("已认可·等待其余槽位", st_conf["logs"][-1]["detail"])
            # - rollback_checkpoint & resume_ecosystem clear any mid-run ghost RUNNING markers
            lr.mark_external_expert_slot_running(st_conf, expert_slot=1, stage="EXP_PLAN", mode="GATE_REVIEW", title="mid-run", persist=False)
            cp_mid = lr.create_checkpoint(st_conf, label="mid-run")
            st_rb, _ = lr.rollback_checkpoint(st_conf, cp_mid["checkpoint_id"])
            self.assertEqual(st_rb["external_expert_running"], {})
            lr.mark_external_expert_slot_running(st_rb, expert_slot=2, stage="EXP_PLAN", mode="GATE_REVIEW", title="ghost", persist=False)
            st_rs = lr.resume_ecosystem(st_rb, note="clear ghost")
            self.assertEqual(st_rs["external_expert_running"], {})

    def test_v13_2_governance_pool_auto_load_balancing(self) -> None:
        """Governance pool (handoff_auditor & archivist_scribe) MUST auto-balance idle-first, lowest-context, fewest-tasks, and round-robin across all seats."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            st = lr.create_empty_state(router_conversation_id="r-govbal", artifact_dir=td)
            st["research_stage"] = "SURVEY"
            lr.upsert_agent(st, agent_id="CH1", role_id="chief_director", conversation_id="cid-ch1")
            # Mirror real skewed pool: slot 1 heavy (48%), slot 2 & 3 fresh (1.4%), all idle
            for aid, rid, sc, cid, pct in (
                ("HO-1", "handoff_auditor", "slot_1", "cid-ho1", 48.1),
                ("HO-2", "handoff_auditor", "slot_2", "cid-ho2", 1.4),
                ("HO-3", "handoff_auditor", "slot_3", "cid-ho3", 1.4),
                ("AR-1", "archivist_scribe", "slot_1", "cid-ar1", 47.2),
                ("AR-2", "archivist_scribe", "slot_2", "cid-ar2", 1.4),
                ("AR-3", "archivist_scribe", "slot_3", "cid-ar3", 1.4),
                ("SC-1", "literature_scout", "t1", "cid-sc1", 20.0),
                ("SC-2", "literature_scout", "t2", "cid-sc2", 20.0),
                ("SC-3", "literature_scout", "t3", "cid-sc3", 20.0),
            ):
                lr.upsert_agent(st, agent_id=aid, role_id=rid, scope_tag=sc, conversation_id=cid, live_state="idle")["context_pct"] = pct

            # 1. Idle beats running even when running has lower context_pct; >=70% skipped
            next(a for a in st["agents"] if a["agent_id"] == "HO-2")["live_state"] = "running"
            self.assertEqual(lr.pick_governance_agent(st, "handoff_auditor")["agent_id"], "HO-3")
            next(a for a in st["agents"] if a["agent_id"] == "HO-2")["live_state"] = "idle"
            next(a for a in st["agents"] if a["agent_id"] == "HO-2")["context_pct"] = 72.0
            self.assertEqual(lr.pick_governance_agent(st, "handoff_auditor")["agent_id"], "HO-3")
            next(a for a in st["agents"] if a["agent_id"] == "HO-2")["context_pct"] = 1.4

            # 2. audit_runtime_handoff with omitted auditor_agent_id round-robins HO-2 -> HO-3 (skips 48% HO-1!)
            r1 = lr.audit_runtime_handoff(st, handoff_id="HO-BAL-1", outgoing_agent_id="SC-1", incoming_label="Gen-2", pkg_dict=_good_handoff_pkg())
            r2 = lr.audit_runtime_handoff(st, handoff_id="HO-BAL-2", outgoing_agent_id="SC-2", incoming_label="Gen-2", pkg_dict=_good_handoff_pkg())
            self.assertIn("slot_2", r1["auditor_label"])
            self.assertIn("slot_3", r2["auditor_label"])
            # 3rd call picks HO-2 again (1.4%, 1 dispatch) rather than HO-1 (48.1%)
            self.assertEqual(lr.pick_governance_agent(st, "handoff_auditor")["agent_id"], "HO-2")

            # 3. retire_completed_agent with omitted archivist_agent_id balances AR-2 -> AR-3 (skips 47.2% AR-1!)
            real_ls = _good_handoff_pkg()["life_summary"]
            st, _ = lr.retire_completed_agent(st, agent_id="SC-1", life_summary=real_ls, reason="wave1", require_external_approval=False)
            st, _ = lr.retire_completed_agent(st, agent_id="SC-2", life_summary=real_ls, reason="wave2", require_external_approval=False)
            by_ret = {a["agent_id"]: a["archived_by"] for a in st["archived_agents"]}
            self.assertIn("slot_2", by_ret["SC-1"])
            self.assertIn("slot_3", by_ret["SC-2"])

            # 4. complete_agent_rotation with omitted archivist_agent_id auto-attributes to least-loaded AR-2
            r3 = lr.audit_runtime_handoff(st, handoff_id="HO-BAL-3", outgoing_agent_id="SC-3", incoming_label="Gen-2", pkg_dict=_good_handoff_pkg())
            self.assertEqual(r3["verdict"], "PASS")
            lr.complete_agent_rotation(
                st, handoff_id="HO-BAL-3", outgoing_agent_id="SC-3",
                incoming_agent_id="SC-3-G2", incoming_conversation_id="cid-sc3-g2", life_summary=real_ls,
            )
            sc3_arch = next(a for a in st["archived_agents"] if a["agent_id"] == "SC-3")
            self.assertIn("slot_2", sc3_arch["archived_by"])

            # 5. Pool status API sorted best-first + exclude_ids supports parallel fan-out + hard lock when empty
            st_pool = lr.get_governance_pool_status(st, "archivist_scribe")
            self.assertEqual([p["agent_id"] for p in st_pool], ["AR-3", "AR-2", "AR-1"])
            picked_excl = lr.pick_governance_agent(st, "archivist_scribe", exclude_ids={"AR-3"})
            self.assertEqual(picked_excl["agent_id"], "AR-2")
            st_no_ar = lr.create_empty_state(router_conversation_id="r-noar", artifact_dir=td)
            st_no_ar["research_stage"] = "SURVEY"
            lr.upsert_agent(st_no_ar, agent_id="SC-LONELY", role_id="literature_scout", conversation_id="cid-lonely")
            with self.assertRaises(PermissionError) as ctx_noar:
                lr.retire_completed_agent(st_no_ar, agent_id="SC-LONELY", life_summary=real_ls, require_external_approval=False)
            self.assertIn("ARCHIVIST_SCRIBE_REQUIRED", str(ctx_noar.exception))

    def test_v13_3_stream_async_filelock_handoff_lock_and_bootstrap(self) -> None:
        """v13.3: cross-process file-locked async slot write-back, exclusive-shard zero cross-STALE, ERROR isolation + 3/3 lock, OVER70/MODULE handoff locks, successor bootstrap prompt, and sync extra file."""
        import hashlib
        from pathlib import Path
        import subprocess
        import sys
        import time

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            lr.set_base_dir(base)
            fa = base / "shard_a.py"
            fb = base / "shard_b.py"
            fc = base / "shard_c.py"
            fa.write_text("# shard a v1\n", encoding="utf-8")
            fb.write_text("# shard b v1\n", encoding="utf-8")
            fc.write_text("# shard c v1\n", encoding="utf-8")

            st = lr.create_empty_state(project_name="v13.3 Stream Async", router_conversation_id="r-v133", artifact_dir=td)
            st["research_stage"] = "SURVEY"
            lr.upsert_agent(st, agent_id="CHIEF-1", role_id="chief_director", conversation_id="cid-c1")
            lr.upsert_agent(st, agent_id="HO-1", role_id="handoff_auditor", scope_tag="slot_1", conversation_id="cid-ho1", live_state="idle")
            lr.upsert_agent(st, agent_id="AR-1", role_id="archivist_scribe", scope_tag="slot_1", conversation_id="cid-ar1", live_state="idle")
            lr.save_state(st)

            # 1. Concurrent TWO-SUBPROCESS async write-back under real state.json.lock -> zero lost updates!
            tok1, req1, out1 = lr.prepare_and_mark_slot_async(
                st,
                expert_slot=1,
                kind="SURVEY_REVIEW",
                title="Shard-A Review",
                question="Verify shard A math invariants",
                shard_scope="A: shard_a.py",
                attached_files=[str(fa)],
                auto_pack_evidence=False,
                workdir=base,
                codex_bin="codex",
                render_now=False,
            )
            tok2, req2, out2 = lr.prepare_and_mark_slot_async(
                st,
                expert_slot=2,
                kind="SURVEY_REVIEW",
                title="Shard-B Review",
                question="Verify shard B unit boundary checks",
                shard_scope="B: shard_b.py",
                attached_files=[str(fb)],
                auto_pack_evidence=False,
                workdir=base,
                codex_bin="codex",
                render_now=False,
            )
            # Both slots must remain RUNNING simultaneously after sequential marks!
            st_both_run = lr.load_state(auto_sanitize=False)
            self.assertIn("1", st_both_run["external_expert_running"])
            self.assertIn("2", st_both_run["external_expert_running"])

            def _mk_cli_runner(payload: dict[str, object], sid: str, rc: int = 0):
                reply = "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"

                def _r(cmd, **kw):
                    out_idx = cmd.index("-o") + 1
                    Path(cmd[out_idx]).write_text(reply, encoding="utf-8")
                    jsonl = "\n".join([
                        json.dumps({"type": "thread.started", "thread_id": sid}),
                        json.dumps({"type": "item.completed", "item": {"type": "agent_message", "phase": "final_answer", "text": reply}}),
                    ])
                    return subprocess.CompletedProcess(cmd, rc, stdout=jsonl, stderr="" if rc == 0 else "upstream timeout")

                return _r

            go_flag = base / "go.flag"
            worker_code = (
                "import json, pathlib, subprocess, sys, time\n"
                "repo, req_p, out_p, slot_id, go_p = sys.argv[1:6]\n"
                "sys.path.insert(0, str(pathlib.Path(repo) / 'scripts'))\n"
                "import run_external_slot_async as mod\n"
                "while not pathlib.Path(go_p).exists():\n"
                "    time.sleep(0.01)\n"
                "reply = '```json\\n' + json.dumps({'verdict': 'APPROVE', 'summary': f'slot {slot_id} approved', 'blocking_issues': []}) + '\\n```'\n"
                "sid = f'11111111-2222-3333-4444-55555555550{slot_id}'\n"
                "def fake_runner(cmd, **kw):\n"
                "    time.sleep(0.05)\n"
                "    out_idx = cmd.index('-o') + 1\n"
                "    pathlib.Path(cmd[out_idx]).write_text(reply, encoding='utf-8')\n"
                "    jsonl = '\\n'.join([\n"
                "        json.dumps({'type': 'thread.started', 'thread_id': sid}),\n"
                "        json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'phase': 'final_answer', 'text': reply}}),\n"
                "    ])\n"
                "    return subprocess.CompletedProcess(cmd, 0, stdout=jsonl, stderr='')\n"
                "rc = mod.run_async_job(pathlib.Path(req_p), pathlib.Path(out_p), runner=fake_runner)\n"
                "raise SystemExit(rc)\n"
            )
            p1 = subprocess.Popen([sys.executable, "-c", worker_code, str(REPO_ROOT), str(req1), str(out1), "1", str(go_flag)])
            p2 = subprocess.Popen([sys.executable, "-c", worker_code, str(REPO_ROOT), str(req2), str(out2), "2", str(go_flag)])
            try:
                time.sleep(0.15)
                go_flag.write_text("go", encoding="utf-8")
                rc1 = p1.wait(timeout=20)
                rc2 = p2.wait(timeout=20)
            finally:
                for proc in (p1, p2):
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait(timeout=5)
            self.assertEqual(rc1, 0)
            self.assertEqual(rc2, 0)
            st_after = lr.load_state(auto_sanitize=False)
            self.assertEqual(len(st_after["external_consults"]), 2)
            self.assertEqual(st_after["external_expert_running"], {})
            self.assertIn("SURVEY#iter1#STAGE#slot1", st_after["external_expert_threads"])
            self.assertIn("SURVEY#iter1#STAGE#slot2", st_after["external_expert_threads"])
            self.assertEqual(json.loads(out1.read_text(encoding="utf-8"))["verdict"], "APPROVE")
            self.assertEqual(json.loads(out2.read_text(encoding="utf-8"))["verdict"], "APPROVE")

            # 2. Exclusive-shard zero cross-shard STALE + allow_shard_narrowing=True
            sys.path.insert(0, str(REPO_ROOT / "scripts"))
            import run_external_slot_async as async_mod

            _, req3, out3 = lr.prepare_and_mark_slot_async(
                st_after,
                expert_slot=3,
                kind="SURVEY_REVIEW",
                title="Shard-C Review",
                question="Verify shard C consistency",
                shard_scope="C: shard_c.py",
                attached_files=[str(fc)],
                auto_pack_evidence=False,
                workdir=base,
                codex_bin="codex",
                render_now=False,
            )
            rc3 = async_mod.run_async_job(
                req3, out3,
                runner=_mk_cli_runner({"verdict": "APPROVE", "summary": "ok c", "blocking_issues": []}, "11111111-2222-3333-4444-555555555503"),
            )
            self.assertEqual(rc3, 0)
            st_all3 = lr.load_state(auto_sanitize=False)
            gate_ok = lr.get_external_expert_gate_status(st_all3)
            self.assertTrue(gate_ok["approved"])

            # Mutate ONLY shard_b.py -> ONLY slot 2 turns STALE, slots 1 & 3 stay APPROVED!
            fb.write_text("# shard b v2 mutated\n", encoding="utf-8")
            gate_b_stale = lr.get_external_expert_gate_status(st_all3)
            self.assertFalse(gate_b_stale["approved"])
            pss_b = gate_b_stale["per_slot_status"]
            self.assertEqual(pss_b["stale_slots"], [2])
            self.assertEqual(sorted(pss_b["approved_slots"]), [1, 3])

            # Round-2 narrowing with allow_shard_narrowing=True produces NO dropped_files warning while keeping declared SHA-256 lock!
            st_all3["external_expert_threads"]["SURVEY#iter1#STAGE#slot1"]["file_hashes"] = {
                "shard_a.py": hashlib.sha256(fa.read_bytes()).hexdigest(),
                "shard_b.py": hashlib.sha256(fb.read_bytes()).hexdigest(),
            }
            req_n = lr._prepare_external_consult_request(
                st_all3,
                kind="SURVEY_REVIEW",
                title="Shard-A Narrowed R2",
                question="Re-check only shard A",
                expert_slot=1,
                shard_scope="A: shard_a.py",
                attached_files=[str(fa)],
                auto_pack_evidence=False,
                allow_shard_narrowing=True,
                workdir=base,
                codex_bin="codex",
            )
            self.assertEqual(req_n["dropped_files"], [])
            self.assertNotIn("REMOVED", req_n["question"])

            # 3. Single-slot ERROR does NOT pollute prior valid gate state AND 3/3 unanimous hard lock still blocks advance!
            _, req2_err, out2_err = lr.prepare_and_mark_slot_async(
                st_all3,
                expert_slot=2,
                kind="SURVEY_REVIEW",
                title="Shard-B Network Drop",
                question="Re-check shard B",
                shard_scope="B: shard_b.py",
                attached_files=[str(fb)],
                auto_pack_evidence=False,
                workdir=base,
                codex_bin="codex",
                render_now=False,
            )
            rc_err = async_mod.run_async_job(
                req2_err, out2_err,
                runner=_mk_cli_runner({"verdict": "ERROR", "summary": "timeout"}, "", rc=1),
            )
            self.assertEqual(rc_err, 2)
            out2_err_obj = json.loads(out2_err.read_text(encoding="utf-8"))
            self.assertFalse(out2_err_obj["merged_to_state"])
            self.assertTrue(Path(out2_err_obj["error_log_path"]).is_file())
            st_post_err = lr.load_state(auto_sanitize=False)
            self.assertNotIn("2", st_post_err["external_expert_running"])
            # Slot 2's prior valid thread verdict remains APPROVE (not overwritten with ERROR), yet fb mutation keeps it STALE!
            self.assertEqual(st_post_err["external_expert_threads"]["SURVEY#iter1#STAGE#slot2"]["last_verdict"], "APPROVE")
            self.assertEqual(len(st_post_err["external_consults"]), 3)
            # Satisfy internal SURVEY auditor so advance_stage specifically hits the 3/3 external unanimous hard lock!
            lr.upsert_agent(st_post_err, agent_id="BI-1", role_id="baseline_inspector", conversation_id="cid-bi1", live_state="idle")
            lr.register_audit(
                st_post_err,
                audit_id="AUD-BI-V133",
                auditor_agent_id="BI-1",
                target_subject="SURVEY",
                audit_type="BASELINE_INSPECTION",
                verdict="PASS",
                summary="internal survey ok",
            )
            with self.assertRaises((RuntimeError, PermissionError)) as ctx_adv:
                lr.advance_stage(st_post_err, "IDEA_DESIGN")
            self.assertIn("STAGE_EXTERNAL_EXPERT_GATE_BLOCKED[STALE]", str(ctx_adv.exception))
            self.assertIn("票数=2/3", str(ctx_adv.exception))
            self.assertIn("stale=[2]", str(ctx_adv.exception))

            # 4. OVER70_HANDOFF_AUDIT_REQUIRED + MODULE_HANDOFF_AUDIT_REQUIRED locks
            lr.upsert_agent(st_post_err, agent_id="SC-70", role_id="literature_scout", scope_tag="ov70", module_target="mod_x", conversation_id="cid-sc70", live_state="idle")["context_pct"] = 72.5
            real_ls = _good_handoff_pkg()["life_summary"]
            with self.assertRaises(PermissionError) as ctx_o70:
                lr.retire_completed_agent(st_post_err, agent_id="SC-70", life_summary=real_ls, archivist_agent_id="AR-1")
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED", str(ctx_o70.exception))

            # <70% with module_target retired directly (after its approved_slot=1 external APPROVE) -> re-spinning same module_target MUST raise MODULE_HANDOFF_AUDIT_REQUIRED!
            lr.upsert_agent(st_post_err, agent_id="SC-MOD1", role_id="literature_scout", scope_tag="m1", module_target="replay_and_scorer.py", conversation_id="cid-m1", live_state="idle")["context_pct"] = 35.0
            lr.retire_completed_agent(st_post_err, agent_id="SC-MOD1", life_summary=real_ls, archivist_agent_id="AR-1", approved_slot=1)
            with self.assertRaises(PermissionError) as ctx_mod:
                lr.upsert_agent(st_post_err, agent_id="SC-MOD2", role_id="literature_scout", scope_tag="m2", module_target="replay_and_scorer.py", conversation_id="cid-m2", live_state="idle")
            self.assertIn("MODULE_HANDOFF_AUDIT_REQUIRED", str(ctx_mod.exception))

            # 5. build_successor_bootstrap_prompt injects handoff path, file bytes/SHA-256[:12], vault reflections & advice
            deliv = base / "replay_and_scorer.py"
            deliv_bytes = b"def score():\n    return 42\n"
            deliv.write_bytes(deliv_bytes)
            deliv_sha12 = hashlib.sha256(deliv_bytes).hexdigest()[:12]
            pkg_boot = _good_handoff_pkg()
            pkg_boot["artifact_files"] = [str(deliv)]
            ho_res = lr.audit_runtime_handoff(
                st_post_err,
                handoff_id="HO-BOOT-70",
                outgoing_agent_id="SC-70",
                incoming_label="SC-70 Gen-2",
                auditor_agent_id="HO-1",
                pkg_dict=pkg_boot,
            )
            self.assertEqual(ho_res["verdict"], "PASS")
            lr.complete_agent_rotation(
                st_post_err,
                handoff_id="HO-BOOT-70",
                outgoing_agent_id="SC-70",
                incoming_agent_id="SC-70-G2",
                incoming_conversation_id="cid-sc70-g2",
                life_summary=real_ls,
                archivist_agent_id="AR-1",
            )
            boot_prompt = lr.build_successor_bootstrap_prompt(
                st_post_err,
                handoff_id="HO-BOOT-70",
                new_task_brief="继续完成 mod_x 的单元测试回归。",
            )
            self.assertIn("HO-BOOT-70", boot_prompt)
            self.assertIn(f"{len(deliv_bytes)} B", boot_prompt)
            self.assertIn(deliv_sha12, boot_prompt)
            self.assertIn("首轮未显式列出硬件带宽约束，二轮已补全", boot_prompt)
            self.assertIn("严格遵守 70% 硬锁，严禁拖延交接", boot_prompt)
            self.assertIn("继续完成 mod_x 的单元测试回归。", boot_prompt)

            # 6. sync_to_workspace.py syncs all 10 CORE_FILES + scripts/run_external_slot_async.py without touching runtime_state/
            sync_dst = base / "ws_sync_target"
            sentinel = sync_dst / "runtime_state" / "state.json"
            sentinel.parent.mkdir(parents=True, exist_ok=True)
            sentinel.write_text('{"keep": true}', encoding="utf-8")
            sync_proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "sync_to_workspace.py"), "--target", str(sync_dst), "--skip-manifest-check"],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("scripts/run_external_slot_async.py", sync_proc.stdout)
            self.assertTrue((sync_dst / "scripts" / "run_external_slot_async.py").is_file())
            self.assertEqual(sentinel.read_text(encoding="utf-8"), '{"keep": true}')

    def test_v13_4_premature_retire_lock_monotonic_gen_and_windows_sandbox_guard(self) -> None:
        """v13.4: PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL, allow_shard_narrowing default True, OVER70 exact lock, scope_tag/module_target + generation monotonicity, unresolved_blockers bootstrap, and Windows sandbox Python guardrail."""
        import hashlib
        import inspect
        import sys
        from pathlib import Path

        # 0. prepare_and_mark_slot_async defaults: auto_pack_evidence=False, allow_shard_narrowing=True
        sig = inspect.signature(lr.prepare_and_mark_slot_async)
        self.assertIs(sig.parameters["auto_pack_evidence"].default, False)
        self.assertIs(sig.parameters["allow_shard_narrowing"].default, True)

        # 1. external_expert.build_expert_prompt injects exact sys.executable and DLL blind-scan prohibition
        import external_expert as ee
        prompt_text, _ = ee.build_expert_prompt(
            kind="CODE_REVIEW",
            title="Unit check",
            question="Verify atomic dual-file consistency and data split isolation",
            mode="GATE_REVIEW",
        )
        self.assertIn(sys.executable, prompt_text)
        self.assertIn("conda/venv", prompt_text)
        self.assertIn("PyTorch", prompt_text)
        self.assertIn("0xC0000005", prompt_text)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            lr.set_base_dir(base)
            mod_file = base / "replay_and_scorer.py"
            mod_bytes = b"def replay():\n    return 1\n"
            mod_file.write_bytes(mod_bytes)
            mod_sha12 = hashlib.sha256(mod_bytes).hexdigest()[:12]

            st = lr.create_empty_state(project_name="v13.4 Hard Locks", router_conversation_id="r-v134", artifact_dir=td)
            st["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st, exp_id="EXP-1", name="Exp-1")
            lr.upsert_agent(st, agent_id="CHIEF-1", role_id="chief_director", conversation_id="cid-c1")
            lr.upsert_agent(st, agent_id="HO-1", role_id="handoff_auditor", scope_tag="slot_1", conversation_id="cid-ho1", live_state="idle")
            lr.upsert_agent(st, agent_id="AR-1", role_id="archivist_scribe", scope_tag="slot_1", conversation_id="cid-ar1", live_state="idle")
            re1 = lr.upsert_agent(
                st, agent_id="RE-1", role_id="research_engineer",
                experiment_id="EXP-1", scope_tag="replay", module_target="replay_and_scorer.py",
                conversation_id="cid-re1", live_state="idle",
            )
            re1["context_pct"] = 28.0
            real_ls = _good_handoff_pkg()["life_summary"]

            # 2. Hard Lock A: <70% before external APPROVE MUST raise PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL (both full 3/3 and specific approved_slot)
            with self.assertRaises(PermissionError) as ctx_pre_all:
                lr.retire_completed_agent(st, agent_id="RE-1", archivist_agent_id="AR-1", life_summary=real_ls)
            self.assertIn("PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL", str(ctx_pre_all.exception))
            with self.assertRaises(PermissionError) as ctx_pre_s1:
                lr.retire_completed_agent(st, agent_id="RE-1", archivist_agent_id="AR-1", life_summary=real_ls, approved_slot=1)
            self.assertIn("PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL", str(ctx_pre_s1.exception))
            with self.assertRaises(ValueError) as ctx_bad_slot:
                lr.retire_completed_agent(st, agent_id="RE-1", archivist_agent_id="AR-1", life_summary=real_ls, approved_slot=4)
            self.assertIn("INVALID_EXTERNAL_SLOT", str(ctx_bad_slot.exception))
            with self.assertRaises(ValueError) as ctx_bool_slot:
                lr.retire_completed_agent(st, agent_id="RE-1", archivist_agent_id="AR-1", life_summary=real_ls, approved_slot=True)  # type: ignore[arg-type]
            self.assertIn("INVALID_EXTERNAL_SLOT", str(ctx_bool_slot.exception))

            # Approve slot 1 ONLY (with file hash pinned) -> approved_slot=1 succeeds, while full 3/3 still blocks another <70% worker!
            lr.record_external_consult_result(
                st,
                {
                    "consult_id": "CODEX-V134-S1",
                    "mode": "GATE_REVIEW",
                    "kind": "CODE_REVIEW",
                    "stage": "CODE_IMPL",
                    "iteration": 1,
                    "experiment_id": "EXP-1",
                    "expert_slot": 1,
                    "shard_scope": "replay_and_scorer.py",
                    "review_round": 1,
                    "status": "COMPLETED",
                    "verdict": "APPROVE",
                    "approved": True,
                    "session_id": "11111111-1111-1111-1111-111111111101",
                    "summary": "slot 1 approved",
                    "blocking_issues": [],
                    "non_blocking_notes": [],
                    "file_hashes": {"replay_and_scorer.py": hashlib.sha256(mod_bytes).hexdigest()},
                    "workdir": str(base),
                },
                persist=False,
            )
            ca1 = lr.upsert_agent(
                st, agent_id="CA-1", role_id="code_auditor",
                experiment_id="EXP-1", scope_tag="audit_all", conversation_id="cid-ca1", live_state="idle",
            )
            ca1["context_pct"] = 32.0
            with self.assertRaises(PermissionError) as ctx_ca_pre:
                lr.retire_completed_agent(st, agent_id="CA-1", archivist_agent_id="AR-1", life_summary=real_ls)
            self.assertIn("PREMATURE_RETIRE_BEFORE_EXTERNAL_APPROVAL", str(ctx_ca_pre.exception))

            # Slot 1 APPROVE allows retiring RE-1 with approved_slot=1
            lr.retire_completed_agent(st, agent_id="RE-1", archivist_agent_id="AR-1", life_summary=real_ls, approved_slot=1)

            # 3. Hard Lock C: same scope_tag (empty module_target) & module_target without PASS handoff blocked, AND generation must be >= prev_gen + 1
            re_sc1 = lr.upsert_agent(
                st, agent_id="RE-SC1", role_id="research_engineer",
                experiment_id="EXP-1", scope_tag="shared_track", conversation_id="cid-resc1", live_state="idle",
            )
            re_sc1["context_pct"] = 22.0
            lr.retire_completed_agent(st, agent_id="RE-SC1", archivist_agent_id="AR-1", life_summary=real_ls, approved_slot=1)
            with self.assertRaises(PermissionError) as ctx_sc_blk:
                lr.upsert_agent(
                    st, agent_id="RE-SC2", role_id="research_engineer",
                    experiment_id="EXP-1", scope_tag="shared_track", conversation_id="cid-resc2", live_state="idle",
                )
            self.assertIn("MODULE_HANDOFF_AUDIT_REQUIRED", str(ctx_sc_blk.exception))

            # Retroactive PASS handoff for RE-1 -> generation=1 MUST fail with GENERATION_MONOTONIC_VIOLATION, generation=2 succeeds!
            pkg_boot = _good_handoff_pkg(extra_blockers=["BLK-77: 验证边界零溢出"])
            pkg_boot["artifact_files"] = [str(mod_file)]
            ho_re = lr.audit_runtime_handoff(
                st, handoff_id="HO-RE1-RETRO", outgoing_agent_id="RE-1", incoming_label="RE Gen-2",
                auditor_agent_id="HO-1", pkg_dict=pkg_boot, auto_inject_blockers=False,
            )
            self.assertEqual(ho_re["verdict"], "PASS")
            with self.assertRaises(ValueError) as ctx_gen:
                lr.upsert_agent(
                    st, agent_id="RE-2-BADGEN", role_id="research_engineer", generation=1,
                    experiment_id="EXP-1", scope_tag="replay", module_target="replay_and_scorer.py",
                    conversation_id="cid-re2b", handoff_id="HO-RE1-RETRO", live_state="idle",
                )
            self.assertIn("GENERATION_MONOTONIC_VIOLATION", str(ctx_gen.exception))
            lr.upsert_agent(
                st, agent_id="RE-2", role_id="research_engineer", generation=2,
                experiment_id="EXP-1", scope_tag="replay", module_target="replay_and_scorer.py",
                conversation_id="cid-re2", handoff_id="HO-RE1-RETRO", live_state="idle",
            )

            # 4. Hard Lock B exact wording + build_successor_bootstrap_prompt includes unresolved_blockers & exact_resume_breakpoint
            ca1["context_pct"] = 74.0
            with self.assertRaises(PermissionError) as ctx_o70_msg:
                lr.retire_completed_agent(st, agent_id="CA-1", archivist_agent_id="AR-1", life_summary=real_ls)
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED: 超70%红线工位严禁跳过10闸交接审核直接退役！", str(ctx_o70_msg.exception))

            boot = lr.build_successor_bootstrap_prompt(st, handoff_id="HO-RE1-RETRO", new_task_brief="继续完成 replay 模块修复")
            self.assertIn("HO-RE1-RETRO", boot)
            self.assertIn(f"{len(mod_bytes)} B", boot)
            self.assertIn(mod_sha12, boot)
            self.assertIn("冷启动断点：", boot)
            self.assertIn("unresolved_blockers", boot)
            self.assertIn("BLK-77: 验证边界零溢出", boot)
            self.assertIn("首轮未显式列出硬件带宽约束，二轮已补全", boot)
            self.assertIn("严格遵守 70% 硬锁，严禁拖延交接", boot)

    def test_v13_5_full_self_audit_regression_suite(self) -> None:
        """v13.5 complete self-audit regressions: stale-state external merge, out-of-order round guard, non-assert invalid slots, module_target normalization, unconsumed PASS handoff bypass, fake/wrong-role handoff_id at Gen-1, consumed handoff replay in retire, custom threshold lock, and dict/string bootstrap fields."""
        import copy
        import hashlib
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            lr.set_base_dir(base)
            fa = base / "src" / "a.py"
            fa.parent.mkdir(parents=True, exist_ok=True)
            fa.write_text("# a\n", encoding="utf-8")

            st_main = lr.create_empty_state(project_name="v13.5 Audit", router_conversation_id="r-v135", artifact_dir=td)
            st_main["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st_main, exp_id="EXP-1", name="E1")
            lr.upsert_agent(st_main, agent_id="HO-1", role_id="handoff_auditor", scope_tag="slot_1", conversation_id="cid-ho1", live_state="idle")
            lr.upsert_agent(st_main, agent_id="AR-1", role_id="archivist_scribe", scope_tag="slot_1", conversation_id="cid-ar1", live_state="idle")
            lr.save_state(st_main)

            # Clone a STALE in-memory state representing main session before async slot #1 finishes
            st_stale = copy.deepcopy(st_main)

            # 1. Async slot #1 completes Round 2 on disk!
            lr.record_external_consult_result(
                st_main,
                {
                    "consult_id": "CODEX-DISK-R2",
                    "mode": "GATE_REVIEW",
                    "kind": "CODE_REVIEW",
                    "stage": "CODE_IMPL",
                    "iteration": 1,
                    "experiment_id": "EXP-1",
                    "expert_slot": 1,
                    "review_round": 2,
                    "status": "COMPLETED",
                    "verdict": "APPROVE",
                    "approved": True,
                    "session_id": "11111111-1111-1111-1111-111111111101",
                    "summary": "disk r2 approve",
                    "blocking_issues": [],
                    "non_blocking_notes": [],
                    "file_hashes": {"src/a.py": hashlib.sha256(fa.read_bytes()).hexdigest()},
                    "workdir": str(base),
                    "created_at": "2026-12-21 13:05:00",
                },
                persist=True,
                run_token="ASYNC-S1-R2",
            )

            # 2. Stale main session marks slot #2 RUNNING -> MUST merge disk's slot #1 APPROVE (zero loss)!
            lr.mark_external_expert_slot_running(st_stale, expert_slot=2, experiment_id="EXP-1", run_token="ASYNC-S2", persist=True)
            disk_after_mark = lr.load_state(auto_sanitize=False)
            self.assertIn("CODEX-DISK-R2", [c["consult_id"] for c in disk_after_mark["external_consults"]])
            self.assertEqual(disk_after_mark["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"]["round"], 2)
            self.assertIn("2", disk_after_mark["external_expert_running"])

            # 3. Stale clear on slot #2 MUST preserve disk's slot #1 consult & thread; newer run_token on slot #2 NOT cleared by old token!
            lr.clear_external_expert_slot_running(st_stale, expert_slot=2, run_token="ASYNC-S2", persist=True)
            disk_after_clear = lr.load_state(auto_sanitize=False)
            self.assertNotIn("2", disk_after_clear["external_expert_running"])
            self.assertIn("CODEX-DISK-R2", [c["consult_id"] for c in disk_after_clear["external_consults"]])

            # 4. Out-of-order stale Round 1 consult MUST NOT regress Round 2 thread state!
            lr.record_external_consult_result(
                disk_after_clear,
                {
                    "consult_id": "CODEX-STALE-R1",
                    "mode": "GATE_REVIEW",
                    "kind": "CODE_REVIEW",
                    "stage": "CODE_IMPL",
                    "iteration": 1,
                    "experiment_id": "EXP-1",
                    "expert_slot": 1,
                    "review_round": 1,
                    "status": "COMPLETED",
                    "verdict": "REVISE",
                    "approved": False,
                    "session_id": "11111111-1111-1111-1111-111111111101",
                    "summary": "late r1 revise",
                    "blocking_issues": [{"id": "B-OLD", "description": "stale", "status": "OPEN"}],
                    "non_blocking_notes": [],
                    "file_hashes": {"src/a.py": hashlib.sha256(fa.read_bytes()).hexdigest()},
                    "workdir": str(base),
                    "created_at": "2026-12-21 13:04:00",
                },
                persist=True,
                run_token="ASYNC-S1-R1",
            )
            disk_after_ooo = lr.load_state(auto_sanitize=False)
            self.assertEqual(disk_after_ooo["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"]["round"], 2)
            self.assertEqual(disk_after_ooo["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"]["last_verdict"], "APPROVE")

            # 5. Invalid expert_slot raises ValueError (NOT AssertionError) across running/clear/record/async
            for bad_s in (None, 0, 4, True):
                with self.assertRaises(ValueError):
                    lr.mark_external_expert_slot_running(disk_after_ooo, expert_slot=bad_s, persist=False)  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    lr.clear_external_expert_slot_running(disk_after_ooo, expert_slot=bad_s, persist=False)  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    lr.prepare_and_mark_slot_async(disk_after_ooo, expert_slot=bad_s, kind="CODE_REVIEW", title="t", question="q", experiment_id="EXP-1", render_now=False)  # type: ignore[arg-type]

            # 6. module_target path normalization (\ vs / vs ./) + unconsumed PASS handoff cannot be skipped + omitted module_target cannot bypass scope_tag lock!
            re_a = lr.upsert_agent(
                disk_after_ooo, agent_id="RE-NORM-1", role_id="research_engineer",
                experiment_id="EXP-1", scope_tag="norm_track", module_target=r".\src\\a.py",
                conversation_id="cid-renorm1", live_state="idle",
            )
            self.assertEqual(re_a["module_target"], "src/a.py")
            re_a["context_pct"] = 25.0
            lr.retire_completed_agent(disk_after_ooo, agent_id="RE-NORM-1", archivist_agent_id="AR-1", life_summary=_good_handoff_pkg()["life_summary"], approved_slot=1)

            # Different separator style MUST still hit MODULE_HANDOFF_AUDIT_REQUIRED
            with self.assertRaises(PermissionError) as ctx_sep:
                lr.upsert_agent(
                    disk_after_ooo, agent_id="RE-NORM-2", role_id="research_engineer",
                    experiment_id="EXP-1", scope_tag="other_track", module_target="src/a.py",
                    conversation_id="cid-renorm2", live_state="idle",
                )
            self.assertIn("MODULE_HANDOFF_AUDIT_REQUIRED", str(ctx_sep.exception))

            # Dropping module_target while reusing scope_tag MUST still hit MODULE_HANDOFF_AUDIT_REQUIRED
            with self.assertRaises(PermissionError) as ctx_dropmod:
                lr.upsert_agent(
                    disk_after_ooo, agent_id="RE-NORM-3", role_id="research_engineer",
                    experiment_id="EXP-1", scope_tag="norm_track", module_target="",
                    conversation_id="cid-renorm3", live_state="idle",
                )
            self.assertIn("MODULE_HANDOFF_AUDIT_REQUIRED", str(ctx_dropmod.exception))

            # Fake / nonexistent handoff_id at generation=1 MUST raise HANDOFF_NOT_APPROVED (never silently ignored!)
            with self.assertRaises(PermissionError) as ctx_fake_ho:
                lr.upsert_agent(
                    disk_after_ooo, agent_id="RE-FAKE-HO", role_id="research_engineer",
                    experiment_id="EXP-1", scope_tag="fresh_track", module_target="src/b.py",
                    conversation_id="cid-refakeho", handoff_id="HO-NONEXISTENT", live_state="idle",
                )
            self.assertIn("HANDOFF_NOT_APPROVED", str(ctx_fake_ho.exception))

            # Retroactive PASS handoff (UNCONSUMED) -> omitting handoff_id as Gen-1 MUST STILL be blocked!
            pkg_u = _good_handoff_pkg()
            ho_u = lr.audit_runtime_handoff(
                disk_after_ooo, handoff_id="HO-UNCONSUMED", outgoing_agent_id="RE-NORM-1",
                incoming_label="Gen-2", auditor_agent_id="HO-1", pkg_dict=pkg_u, auto_inject_blockers=False,
            )
            self.assertEqual(ho_u["verdict"], "PASS")
            ho_u_rec = next(h for h in disk_after_ooo["handoffs"] if h["handoff_id"] == "HO-UNCONSUMED")
            ho_u_rec["revisions"][-1]["known_pitfalls_and_failures"].append("纯字符串踩坑条目也应被注包")
            ho_u_rec["revisions"][-1]["unresolved_blockers"] = [{"id": "U-1", "description": "dict blocker"}]
            with self.assertRaises(PermissionError) as ctx_uncons:
                lr.upsert_agent(
                    disk_after_ooo, agent_id="RE-BYPASS", role_id="research_engineer",
                    experiment_id="EXP-1", scope_tag="other_track", module_target="src/a.py",
                    conversation_id="cid-rebypass", live_state="idle",
                )
            self.assertIn("MODULE_HANDOFF_AUDIT_REQUIRED", str(ctx_uncons.exception))

            # 7. Consumed handoff CANNOT be replayed in retire_completed_agent, and custom handoff_threshold_pct=60 locks at 62%!
            re_thr = lr.upsert_agent(
                disk_after_ooo, agent_id="RE-THR", role_id="research_engineer",
                experiment_id="EXP-1", scope_tag="thr_track", conversation_id="cid-rethr", live_state="idle",
            )
            re_thr["handoff_threshold_pct"] = 60.0
            re_thr["context_pct"] = 62.0
            with self.assertRaises(PermissionError) as ctx_thr:
                lr.retire_completed_agent(disk_after_ooo, agent_id="RE-THR", archivist_agent_id="AR-1", life_summary=_good_handoff_pkg()["life_summary"], approved_slot=1)
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED", str(ctx_thr.exception))

            ho_thr = lr.audit_runtime_handoff(
                disk_after_ooo, handoff_id="HO-THR-USED", outgoing_agent_id="RE-THR",
                incoming_label="Gen-2", auditor_agent_id="HO-1", pkg_dict=_good_handoff_pkg(), auto_inject_blockers=False,
            )
            self.assertEqual(ho_thr["verdict"], "PASS")
            next(h for h in disk_after_ooo["handoffs"] if h["handoff_id"] == "HO-THR-USED")["status"] = "APPROVED_TRANSFERRED"
            with self.assertRaises(PermissionError) as ctx_ret_rep:
                lr.retire_completed_agent(disk_after_ooo, agent_id="RE-THR", archivist_agent_id="AR-1", life_summary=_good_handoff_pkg()["life_summary"], handoff_id="HO-THR-USED")
            self.assertIn("OVER70_HANDOFF_AUDIT_REQUIRED", str(ctx_ret_rep.exception))

            # 8. build_successor_bootstrap_prompt handles dict unresolved_blockers + plain-string pitfalls + streaming sha256!
            boot_u = lr.build_successor_bootstrap_prompt(disk_after_ooo, handoff_id="HO-UNCONSUMED", new_task_brief="Resume src/a.py")
            self.assertIn("U-1: dict blocker", boot_u)
            self.assertIn("纯字符串踩坑条目也应被注包", boot_u)

    def test_v13_6_live_watcher_model_tiering_and_cross_shard_blocker_prune(self) -> None:
        """v13.6: _infer_effort_from_model, global external_expert_effort/model inheritance, cross-shard blocker prune preserving unowned blockers, read-only live_context_watcher HTTP telemetry, CODE_REVIEW scope guardrail, and sync_to_workspace extra scripts."""
        import hashlib
        import subprocess
        import sys
        import urllib.request
        from pathlib import Path

        # 1. CODE_REVIEW template contains scope-convergence guardrail
        import external_expert as ee
        p_txt, _ = ee.build_expert_prompt(kind="CODE_REVIEW", title="Scope", question="check", mode="GATE_REVIEW")
        self.assertIn("核心算法与实验主路径文件", p_txt)
        self.assertIn("离线单线程静态辅助脚本", p_txt)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            lr.set_base_dir(base)
            fa = base / "src" / "a.py"
            fb = base / "src" / "b.py"
            cfg = base / "src" / "config.py"
            fa.parent.mkdir(parents=True, exist_ok=True)
            fa.write_text("# a\n", encoding="utf-8")
            fb.write_text("# b\n", encoding="utf-8")
            cfg.write_text("# cfg\n", encoding="utf-8")

            st = lr.create_empty_state(project_name="v13.6 Upgrades", router_conversation_id="r-v136", artifact_dir=td)
            self.assertEqual(st["external_expert_model"], "gpt-6.3-astra")
            self.assertEqual(st["external_expert_effort"], "high")
            st["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st, exp_id="EXP-1", name="E1")

            # 2. _infer_effort_from_model on create AND update
            ag = lr.upsert_agent(
                st, agent_id="RE-H1", role_id="research_engineer",
                experiment_id="EXP-1", model="Gemini Helium (XHigh)",
                conversation_id="cid-reh1", live_state="running",
            )
            self.assertEqual(ag["thinking_effort"], "xhigh")
            lr.upsert_agent(
                st, agent_id="RE-H1", role_id="research_engineer",
                experiment_id="EXP-1", model="Gemini Carbon (Medium)",
                live_state="idle",
            )
            self.assertEqual(ag["thinking_effort"], "medium")
            # Switching model without effort suffix must reset fallback to role default (NOT stick old "medium"!)
            lr.upsert_agent(
                st, agent_id="RE-H1", role_id="research_engineer",
                experiment_id="EXP-1", model="minimax-flow-highlight",
                live_state="idle",
            )
            self.assertEqual(ag["thinking_effort"], "high")
            # Invalid external_expert_effort rejected in prepare and sanitized in _normalize_state_containers
            st["external_expert_effort"] = "turbo"
            with self.assertRaises(ValueError) as ctx_bad_eff:
                lr._prepare_external_consult_request(
                    st, kind="CODE_REVIEW", title="Bad effort", question="q",
                    experiment_id="EXP-1", expert_slot=1, attached_files=[str(fa)],
                    auto_pack_evidence=False, workdir=base, codex_bin="codex",
                )
            self.assertIn("INVALID_EXTERNAL_EFFORT", str(ctx_bad_eff.exception))
            lr._normalize_state_containers(st)
            self.assertEqual(st["external_expert_effort"], "high")

            # 3. Global external_expert_effort / model inheritance + switching to max + running slot records model/effort
            req_def = lr._prepare_external_consult_request(
                st, kind="CODE_REVIEW", title="Default effort", question="q",
                experiment_id="EXP-1", expert_slot=1, attached_files=[str(fa)],
                auto_pack_evidence=False, workdir=base, codex_bin="codex",
            )
            self.assertEqual(req_def["model"], "gpt-6.3-astra")
            self.assertEqual(req_def["effort"], "high")
            st["external_expert_effort"] = "max"
            st["external_expert_model"] = "gpt-6.3-astra-custom"
            tok, req_p, _ = lr.prepare_and_mark_slot_async(
                st, expert_slot=1, kind="CODE_REVIEW", title="Custom global",
                question="q", experiment_id="EXP-1", attached_files=[str(fa)],
                auto_pack_evidence=False, workdir=base, codex_bin="codex", render_now=False,
            )
            self.assertEqual(json.loads(req_p.read_text(encoding="utf-8"))["req"]["effort"], "max")
            self.assertEqual(st["external_expert_running"]["1"]["effort"], "max")
            self.assertEqual(st["external_expert_running"]["1"]["model"], "gpt-6.3-astra-custom")
            lr.clear_external_expert_slot_running(st, expert_slot=1, run_token=tok, persist=False)

            # Restore defaults & verify cross-shard blocker prune preserves unowned & single-letter-prefix blockers!
            st["external_expert_effort"] = "high"
            st["external_expert_model"] = "gpt-6.3-astra"
            ha = hashlib.sha256(fa.read_bytes()).hexdigest()
            hb = hashlib.sha256(fb.read_bytes()).hexdigest()
            hc = hashlib.sha256(cfg.read_bytes()).hexdigest()
            st["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"] = {
                "session_id": "11111111-1111-1111-1111-111111111101",
                "expert_slot": 1,
                "shard_scope": "a.py",
                "round": 1,
                "open_issues": [
                    {"id": "S1-1", "location": "src/a.py:1", "description": "belongs to slot 1"},
                    {"id": "S2-1", "location": "src/b.py:1", "description": "moved to slot 2"},
                    {"id": "B-1", "location": "", "description": "single-letter family without file MUST stay"},
                    {"id": "ORPHAN-9", "location": "src/unassigned.py:5", "description": "unowned MUST stay"},
                    {"id": "CFG-1", "location": "src/config.py:1", "description": "shared config MUST stay"},
                    {"id": "MIX-2", "location": "src/a.py:1, src/b.py:1", "description": "touches slot 1 MUST stay"},
                    {"id": "S2-1", "location": "tests/test_a.py:10", "description": "touches slot 1 test file MUST stay"},
                ],
                "file_hashes": {"src/a.py": ha, "src/b.py": hb, "src/config.py": hc, "tests/test_a.py": ha},
                "last_verdict": "REVISE",
                "last_consult_id": "CODEX-R1-S1",
                "updated_at": "2026-12-21 17:00:00",
            }
            st["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot2"] = {
                "session_id": "22222222-2222-2222-2222-222222222202",
                "expert_slot": 2,
                "shard_scope": "b.py",
                "round": 1,
                "open_issues": [
                    {"id": "B-2", "location": "src/b.py:1", "description": "slot 2 single-letter family"},
                    {"id": "S2-1", "location": "src/b.py:1", "description": "slot 2 owned"},
                ],
                "file_hashes": {"src/b.py": hb, "src/config.py": hc},
                "last_verdict": "REVISE",
                "last_consult_id": "CODEX-R1-S2",
                "updated_at": "2026-12-21 17:01:00",
            }
            ta = base / "tests" / "test_a.py"
            ta.parent.mkdir(parents=True, exist_ok=True)
            ta.write_text("# test a\n", encoding="utf-8")
            req_pruned = lr._prepare_external_consult_request(
                st, kind="CODE_REVIEW", title="R2 narrowed slot 1", question="re-check a.py",
                experiment_id="EXP-1", expert_slot=1, attached_files=[str(fa), str(cfg), str(ta)],
                auto_pack_evidence=False, allow_shard_narrowing=True, workdir=base, codex_bin="codex",
            )
            kept_ids = [b["id"] for b in req_pruned["prev_open_issues"]]
            self.assertEqual(kept_ids, ["S1-1", "B-1", "ORPHAN-9", "CFG-1", "MIX-2", "S2-1"])
            # Now verify S2-1 referencing ONLY src/b.py IS pruned!
            st["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"]["open_issues"].append(
                {"id": "S2-1", "location": "src/b.py:1", "description": "moved to slot 2"}
            )
            st["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"]["open_issues"] = [
                b for b in st["external_expert_threads"]["CODE_IMPL#iter1#EXP-1#slot1"]["open_issues"]
                if not (b["id"] == "S2-1" and "test_a.py" in b["location"])
            ]
            req_pruned2 = lr._prepare_external_consult_request(
                st, kind="CODE_REVIEW", title="R2 narrowed slot 1 b", question="re-check a.py",
                experiment_id="EXP-1", expert_slot=1, attached_files=[str(fa), str(cfg), str(ta)],
                auto_pack_evidence=False, allow_shard_narrowing=True, workdir=base, codex_bin="codex",
            )
            self.assertEqual([b["id"] for b in req_pruned2["prev_open_issues"]], ["S1-1", "B-1", "ORPHAN-9", "CFG-1", "MIX-2"])
            self.assertEqual(req_pruned["dropped_files"], [])

            # 4. live_context_watcher.py pure READ-ONLY HTTP server + port fallback + render_dashboard endpoint injection
            tr_file = base / "ag_transcript.jsonl"
            tr_file.write_text(
                json.dumps({"type": "PLANNER_RESPONSE", "model": "Gemini Helium (XHigh)", "input_tokens": 120000, "cache_read_tokens": 5000, "output_tokens": 3000}) + "\n",
                encoding="utf-8",
            )
            ag["transcript_uri"] = str(tr_file)
            lr.save_state(st)
            state_path = base / "runtime_state" / "state.json"
            lock_path = base / "runtime_state" / "state.json.lock"
            if lock_path.exists():
                lock_path.unlink()
            orig_state_bytes = state_path.read_bytes()
            orig_state_sha = hashlib.sha256(orig_state_bytes).hexdigest()

            sys.path.insert(0, str(REPO_ROOT / "scripts"))
            import live_context_watcher as lcw

            httpd1, _, _, ep1, _ = lcw.start_watcher_server(base, lr, port=0, write_discovery_files=True, quiet=True)
            try:
                bound_port = int(httpd1.server_address[1])
                # Second server trying occupied port MUST fall back to a distinct free port!
                httpd2, _, _, ep2, _ = lcw.start_watcher_server(base, lr, port=bound_port, fallback_free_port=True, write_discovery_files=False, quiet=True)
                try:
                    self.assertNotEqual(ep1, ep2)
                    with urllib.request.urlopen(ep1, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
                        payload = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(payload["agents"]["RE-H1"]["context_used_tokens"], 128000)
                    # Strictly read-only: state.json untouched and no state.json.lock created!
                    self.assertEqual(hashlib.sha256(state_path.read_bytes()).hexdigest(), orig_state_sha)
                    self.assertFalse(lock_path.exists())
                finally:
                    httpd2.shutdown()
                    httpd2.server_close()

                html_out = lr.render_dashboard(st, artifact_html_path=base / "dash.html", mirror_html_path=None)
                html_txt = html_out.read_text(encoding="utf-8")
                self.assertIn(ep1, html_txt)
                self.assertIn("data-ctx-ring=", html_txt)
                self.assertIn("startLiveContextPoller", html_txt)
                self.assertIn("Gemini Helium", html_txt)
                self.assertNotIn("gpt-6.3-astra / max", html_txt)
                with self.assertRaises(ValueError):
                    lcw.start_watcher_server(base, lr, port=99999, write_discovery_files=False, quiet=True)
            finally:
                httpd1.shutdown()
                httpd1.server_close()

            # 5. sync_to_workspace.py syncs scripts/live_context_watcher.py & keeps runtime_state/ untouched
            sync_dst = base / "ws_sync_v136"
            sentinel = sync_dst / "runtime_state" / "state.json"
            sentinel.parent.mkdir(parents=True, exist_ok=True)
            sentinel.write_text('{"keep_v136": true}', encoding="utf-8")
            sync_proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "sync_to_workspace.py"), "--target", str(sync_dst)],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("scripts/live_context_watcher.py", sync_proc.stdout)
            self.assertTrue((sync_dst / "scripts" / "live_context_watcher.py").is_file())
            self.assertTrue((sync_dst / "scripts" / "run_external_slot_async.py").is_file())
            self.assertEqual(sentinel.read_text(encoding="utf-8"), '{"keep_v136": true}')

    def test_v13_8_nonblocking_dag_and_stall_watchdog(self) -> None:
        """v13.8: read-only live_context_watcher stall watchdog (idle_sec/stalled), non-blocking DAG Iron Law 6, SSH keepalive prompts, and JS stall highlight."""
        import hashlib
        import os
        import sys
        from pathlib import Path

        # 1. SKILL.md & subagent_specs.json contain Iron Law 6 + SSH anti-hang rules on exact 6 roles
        skill_txt = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for kw in ("最高优先级铁律 6", "Two-Phase Unblock", "Audit-on-Shard-Ready", "Stream-on-RedTeam-PASS", "Retire-on-Slot-Approve", "ServerAliveInterval=15", "NotificationTimeoutSeconds", "stalled"):
            self.assertIn(kw, skill_txt)

        specs = json.loads((REPO_ROOT / "references" / "subagent_specs.json").read_text(encoding="utf-8"))
        by_name = {s["name"]: s["system_prompt"] for s in specs["subagents"]}
        chief_p = by_name["xq_chief_session"]
        for kw in ("Two-Phase Unblock", "Audit-on-Shard-Ready", "Stream-on-RedTeam-PASS", "Retire-on-Slot-Approve", "manage_subagents(list)"):
            self.assertIn(kw, chief_p)
        ssh_roles = {"xq_research_engineer", "xq_code_auditor", "xq_perf_kernel_engineer", "xq_perf_equiv_auditor", "xq_exp_runner", "xq_experiment_auditor"}
        for name, prompt in by_name.items():
            if name in ssh_roles:
                self.assertIn("-o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3", prompt, name)
                self.assertIn("python -u", prompt, name)
                self.assertIn("NotificationTimeoutSeconds", prompt, name)
            elif name in ("xq_handoff_auditor", "xq_archivist_scribe", "xq_literature_scout"):
                self.assertNotIn("ServerAliveInterval", prompt, name)

        # 2. live_context_watcher.py computes idle_sec & stalled strictly read-only
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import live_context_watcher as lcw

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            lr.set_base_dir(base)
            tr_run = base / "run.jsonl"
            tr_idle = base / "idle.jsonl"
            line_tok = json.dumps({"type": "PLANNER_RESPONSE", "model": "Gemini Helium (XHigh)", "input_tokens": 50000, "output_tokens": 1000}) + "\n"
            tr_run.write_text(line_tok, encoding="utf-8")
            tr_idle.write_text(line_tok, encoding="utf-8")
            old_mtime = 1_700_000_000.0
            os.utime(tr_run, (old_mtime, old_mtime))
            os.utime(tr_idle, (old_mtime, old_mtime))

            st = lr.create_empty_state(project_name="v13.8 Watchdog", router_conversation_id="r-v138", artifact_dir=td)
            st["research_stage"] = "CODE_IMPL"
            lr.register_experiment(st, exp_id="EXP-1", name="E1")
            a_run = lr.upsert_agent(st, agent_id="RE-STALL", role_id="research_engineer", experiment_id="EXP-1", scope_tag="s1", conversation_id="cid-rs", live_state="running")
            a_idle = lr.upsert_agent(st, agent_id="RE-IDLE", role_id="research_engineer", experiment_id="EXP-1", scope_tag="s2", conversation_id="cid-ri", live_state="idle")
            a_run["transcript_uri"] = str(tr_run)
            a_idle["transcript_uri"] = str(tr_idle)
            lr.save_state(st)
            state_path = base / "runtime_state" / "state.json"
            lock_path = base / "runtime_state" / "state.json.lock"
            if lock_path.exists():
                lock_path.unlink()
            orig_sha = hashlib.sha256(state_path.read_bytes()).hexdigest()

            rows = lcw._read_agent_rows(state_path, lr)
            # Before 600s -> stalled=False
            raw_ok, _, _ = lcw.build_telemetry_payload(rows, lr, now_ts=old_mtime + 120.0)
            p_ok = json.loads(raw_ok.decode("utf-8"))["agents"]
            self.assertFalse(p_ok["RE-STALL"]["stalled"])
            self.assertEqual(p_ok["RE-STALL"]["idle_sec"], 120)
            self.assertFalse(p_ok["RE-IDLE"]["stalled"])

            # At 725s -> running node stalled=True, idle node stays stalled=False!
            raw_st, ch_st, msgs_st = lcw.build_telemetry_payload(rows, lr, now_ts=old_mtime + 725.0, reharvest=False)
            p_st = json.loads(raw_st.decode("utf-8"))["agents"]
            self.assertTrue(ch_st)
            self.assertTrue(any("STALLED" in m for m in msgs_st))
            self.assertTrue(p_st["RE-STALL"]["stalled"])
            self.assertEqual(p_st["RE-STALL"]["idle_sec"], 725)
            self.assertFalse(p_st["RE-IDLE"]["stalled"])

            # Resuming transcript (newer mtime) -> stalled flips back to False!
            os.utime(tr_run, (old_mtime + 730.0, old_mtime + 730.0))
            raw_res, ch_res, msgs_res = lcw.build_telemetry_payload(rows, lr, now_ts=old_mtime + 735.0, reharvest=False)
            p_res = json.loads(raw_res.decode("utf-8"))["agents"]
            self.assertTrue(ch_res)
            self.assertTrue(any("RESUMED" in m for m in msgs_res))
            self.assertFalse(p_res["RE-STALL"]["stalled"])
            self.assertEqual(p_res["RE-STALL"]["idle_sec"], 5)

            # Strictly read-only: state.json untouched & no state.json.lock created!
            self.assertEqual(hashlib.sha256(state_path.read_bytes()).hexdigest(), orig_sha)
            self.assertFalse(lock_path.exists())

            # 3. Dashboard HTML includes data-ctx-sub & stall highlight text logic
            html_txt = lr.render_dashboard(st, artifact_html_path=base / "d138.html", mirror_html_path=None).read_text(encoding="utf-8")
            self.assertIn("data-ctx-sub=", html_txt)
            self.assertIn("data-ctx-sub-default=", html_txt)
            self.assertIn("⚠ 停滞 ", html_txt)


if __name__ == "__main__":
    unittest.main()
