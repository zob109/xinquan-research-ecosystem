"""Standalone portable verification suite for xinquan-research-ecosystem v12."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import live_runtime as lr  # noqa: E402
import paper_fetcher as pf  # noqa: E402


class TestPortableEcosystemBundle(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_base_dir = lr.BASE_DIR

    def tearDown(self) -> None:
        lr.set_base_dir(self._orig_base_dir)

    def test_acceptance_inference_and_strict_grounding_gate(self) -> None:
        # 1. Under review must NEVER be misclassified as ACCEPTED
        u = pf.infer_acceptance_from_arxiv(comment="Submitted to NeurIPS 2026, 18 pages")
        self.assertEqual(u["acceptance_status"], "UNDER_REVIEW")

        # 2. Explicit journal_ref -> ACCEPTED
        a = pf.infer_acceptance_from_arxiv(journal_ref="ICML 2026 (PMLR Vol. 306)")
        self.assertEqual(a["acceptance_status"], "ACCEPTED")
        self.assertIn("ICML 2026", a["accepted_venue"])

        # 3. Empty comment/journal_ref -> PREPRINT_UNREVIEWED
        p = pf.infer_acceptance_from_arxiv(comment="14 pages, 12 figures")
        self.assertEqual(p["acceptance_status"], "PREPRINT_UNREVIEWED")

        # 4. Strict grounding gate enforces acceptance status
        with tempfile.TemporaryDirectory() as td:
            paper_unverified = pf.archive_verified_paper_local(
                vault_dir=td,
                arxiv_id="2612.99999",
                title="Test Unverified Paper",
                authors=["Alice"],
                venue_year="arXiv 2026",
                abstract_excerpt="test",
                extracted_metrics=["m1"],
                key_hyperparams=["h1"],
                fetched_by="test_scout",
                raw_content=b"%PDF-1.4\n" + b"0" * 2048,
            )
            ok, reason = pf.verify_paper_grounding(paper_unverified, require_acceptance_verified=True)
            self.assertFalse(ok)
            self.assertIn("接收状态", reason)

            paper_preprint = pf.archive_verified_paper_local(
                vault_dir=td,
                arxiv_id="2612.99998",
                title="Test Preprint Paper",
                authors=["Bob"],
                venue_year="arXiv 2026",
                abstract_excerpt="test",
                extracted_metrics=["m1"],
                key_hyperparams=["h1"],
                fetched_by="test_scout",
                raw_content=b"%PDF-1.4\n" + b"1" * 2048,
                acceptance_status="PREPRINT_UNREVIEWED",
                accepted_venue="未接收（仅 arXiv 预印本）",
                acceptance_evidence="arXiv 无 journal_ref 且无录用 comment",
            )
            ok2, _ = pf.verify_paper_grounding(paper_preprint, require_acceptance_verified=True)
            self.assertTrue(ok2)

    def test_empty_state_sibling_pool_and_dashboard_render(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(
                project_name="测试空生态",
                default_model="Gemini 4 Neon",
                router_conversation_id="router-test",
                artifact_dir=td,
            )
            lr.upsert_agent(
                state,
                agent_id="AGT-CHIEF-1",
                role_id="chief_director",
                conversation_id="cid-chief-1",
                generation=1,
            )
            lr.record_dispatch_started(
                state,
                agent_id="AGT-CHIEF-1",
                title="阶段 1 调研",
                input_from="最高权限用户",
                input_prompt="调研最新低比特训练进展",
            )
            out_path = lr.render_dashboard(state)
            html = pathlib.Path(out_path).read_text(encoding="utf-8")
            self.assertIn("renderAcceptanceBadge", html)
            self.assertIn("论文实证库", html)
            self.assertIn("experiment_designer", html)
            self.assertIn("plan_fairness_auditor", html)
            self.assertNotIn("\u7a20\u5bc6", html)

    def test_strict_per_stage_role_isolation_matrix(self) -> None:
        """Every dedicated specialist role MUST only work in its own exclusive stage (zero cross-stage mixing)."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            all_stages = ["IDLE", *lr.STAGE_ORDER]
            dedicated_roles = [r for roles in lr.STAGE_DEDICATED_ROLES.values() for r in roles]
            self.assertEqual(len(dedicated_roles), 12)
            self.assertEqual(len(set(dedicated_roles)), 12)  # zero overlap between stages!
            self.assertEqual(len(lr.ROLE_META), 15)  # 3 governance + 12 stage-dedicated

            # Verify subagent_specs.json matches ROLE_META 1-to-1
            specs = json.loads((REPO_ROOT / "references" / "subagent_specs.json").read_text(encoding="utf-8"))
            spec_roles = {s["role_id"] for s in specs["subagents"]}
            self.assertEqual(spec_roles, set(lr.ROLE_META.keys()))

            for stage in all_stages:
                state = lr.create_empty_state(router_conversation_id="router-iso", artifact_dir=td)
                state["research_stage"] = stage
                # Governance roles allowed in every stage
                for gov in lr.GOVERNANCE_ROLES:
                    ag = lr.upsert_agent(state, agent_id=f"AGT-{gov}", role_id=gov, conversation_id=f"cid-{gov}")
                    self.assertEqual(ag["role_id"], gov)

                for rid in dedicated_roles:
                    owner = lr.ROLE_OWNER_STAGE[rid]
                    if owner == stage:
                        if stage == "EXP_EXECUTION":
                            # Stage 4 specialist must require experiment_id
                            with self.assertRaises(ValueError):
                                lr.upsert_agent(state, agent_id=f"AGT-BAD-{rid}", role_id=rid, conversation_id="cid-bad")
                            ag = lr.upsert_agent(
                                state,
                                agent_id=f"AGT-{rid}",
                                role_id=rid,
                                conversation_id=f"cid-{rid}",
                                experiment_id="EXP-001",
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
                                experiment_id="EXP-001" if owner == "EXP_EXECUTION" else "",
                            )
                        self.assertTrue(
                            "STAGE_ROLE_ISOLATION_VIOLATION" in str(ctx.exception)
                            or "STAGE_GATE_BLOCKED" in str(ctx.exception),
                            f"Unexpected error for {rid} in {stage}: {ctx.exception}",
                        )

    def test_advance_stage_and_idea_kill_rewind_mechanism(self) -> None:
        """Full lifecycle: advance Stage 1->2->3->4, kill Idea in Stage 4, rewind to Stage 2 & 3 & 1 cleanly."""
        with tempfile.TemporaryDirectory() as td:
            lr.set_base_dir(td)
            state = lr.create_empty_state(
                project_name="阶段隔离与斩杀回退全链路测试",
                router_conversation_id="router-main",
                artifact_dir=td,
            )
            lr.upsert_agent(state, agent_id="AGT-CHIEF-1", role_id="chief_director", conversation_id="cid-chief-1")

            # Cannot skip stages (IDLE -> IDEA_DESIGN must fail)
            with self.assertRaises(RuntimeError):
                lr.advance_stage(state, "IDEA_DESIGN")

            # Advance IDLE -> SURVEY & spawn Stage 1 specialists
            state, kills = lr.advance_stage(state, "SURVEY")
            self.assertEqual(kills, [])
            lr.upsert_agent(state, agent_id="AGT-SCOUT-1", role_id="literature_scout", conversation_id="cid-scout-1")
            lr.upsert_agent(state, agent_id="AGT-SYN-1", role_id="survey_synthesizer", conversation_id="cid-syn-1")
            lr.upsert_agent(state, agent_id="AGT-BASE-1", role_id="baseline_inspector", conversation_id="cid-base-1")
            state["papers"].append({"paper_id": "PAPER-001", "arxiv_id": "2607.10611", "title": "M+Adam", "acceptance_status": "ACCEPTED", "accepted_venue": "ICML 2026"})

            # Advance SURVEY -> IDEA_DESIGN: Stage 1 specialists auto-archived & returned in cids_to_kill; Chief survives!
            state, kills_s1 = lr.advance_stage(state, "IDEA_DESIGN")
            self.assertEqual(set(kills_s1), {"cid-scout-1", "cid-syn-1", "cid-base-1"})
            self.assertEqual([a["agent_id"] for a in state["agents"]], ["AGT-CHIEF-1"])
            self.assertEqual(len(state["archived_agents"]), 3)
            lr.upsert_agent(state, agent_id="AGT-TH-1", role_id="theory_architect", conversation_id="cid-th-1")
            lr.upsert_agent(state, agent_id="AGT-RT-1", role_id="idea_redteam_reviewer", conversation_id="cid-rt-1")

            # Advance IDEA_DESIGN -> EXP_PLAN: Stage 2 specialists retired; only Stage 3 dedicated roles allowed!
            state, kills_s2 = lr.advance_stage(state, "EXP_PLAN")
            self.assertEqual(set(kills_s2), {"cid-th-1", "cid-rt-1"})
            with self.assertRaises(RuntimeError):
                lr.upsert_agent(state, agent_id="AGT-TH-ILLEGAL", role_id="theory_architect", conversation_id="cid-ill")
            lr.upsert_agent(state, agent_id="AGT-DES-1", role_id="experiment_designer", conversation_id="cid-des-1")
            lr.upsert_agent(state, agent_id="AGT-FAUD-1", role_id="plan_fairness_auditor", conversation_id="cid-faud-1")

            # Advance EXP_PLAN -> EXP_EXECUTION: Stage 4 cluster created
            state, kills_s3 = lr.advance_stage(state, "EXP_EXECUTION")
            self.assertEqual(set(kills_s3), {"cid-des-1", "cid-faud-1"})
            state["experiments"].append({"exp_id": "EXP-001", "name": "IDEA-02 1B 主测", "status": "RUNNING"})
            lr.upsert_agent(state, agent_id="AGT-ENG-1", role_id="research_engineer", conversation_id="cid-eng-1", experiment_id="EXP-001")
            lr.upsert_agent(state, agent_id="AGT-CAUD-1", role_id="code_auditor", conversation_id="cid-caud-1", experiment_id="EXP-001")
            lr.upsert_agent(state, agent_id="AGT-EAUD-1", role_id="experiment_auditor", conversation_id="cid-eaud-1", experiment_id="EXP-001")

            # Trigger IDEA KILL in Stage 4 -> Rewind to Stage 2 (IDEA_DESIGN)!
            state, kills_rew = lr.rewind_stage(
                state,
                "IDEA_DESIGN",
                reason="Exp-2 1B 实测 Val PPL 较基线退化 +0.62，触发硬证伪判据 K2.1，斩杀当前 Idea 并退回阶段 2 转向！",
                triggered_by="最高权限用户 + 科研主管 Gen-1",
                killed_idea={
                    "idea_id": "IDEA-02",
                    "codename": "GHR-M+Adam-v1",
                    "triggered_kill_criteria": ["K2.1 (+0.62 PPL > +0.40)"],
                    "empirical_metrics_summary": "1B 20B tokens Val PPL 14.76 vs M+Adam 14.14 (+0.62)",
                    "root_cause_analysis": "低秩离群层在无兜底下 4-bit 量化方差累积超出界限",
                    "do_not_repeat_lessons": ["严禁对 Embedding/LM-Head 使用无分层 4-bit 二阶矩码本"],
                    "reusable_assets": ["已验证的 28 篇 PDF 论文实证库", "1B 统一训练与评测管线"],
                    "evidence_refs": ["EXP-001"],
                },
            )
            self.assertEqual(state["research_stage"], "IDEA_DESIGN")
            self.assertEqual(state["research_iteration"], 2)
            self.assertEqual(set(kills_rew), {"cid-eng-1", "cid-caud-1", "cid-eaud-1"})
            # Chief survives, papers preserved, experiment marked KILLED_BY_REWIND, postmortem saved on disk!
            self.assertEqual([a["agent_id"] for a in state["agents"]], ["AGT-CHIEF-1"])
            self.assertEqual(len(state["papers"]), 1)
            self.assertEqual(state["experiments"][0]["status"], "KILLED_BY_REWIND")
            self.assertEqual(len(state["killed_ideas"]), 1)
            self.assertEqual(len(state["stage_rewinds"]), 1)
            pm_file = pathlib.Path(state["killed_ideas"][0]["vault_file"])
            self.assertTrue(pm_file.is_file())
            self.assertIn("K2.1", pm_file.read_text(encoding="utf-8"))

            # Stage 4 roles are strictly blocked again after rewind, while fresh Stage 2 specialists unlock!
            with self.assertRaises(RuntimeError):
                lr.upsert_agent(state, agent_id="AGT-ENG-2", role_id="research_engineer", conversation_id="cid-eng-2", experiment_id="EXP-002")
            lr.upsert_agent(state, agent_id="AGT-TH-2", role_id="theory_architect", conversation_id="cid-th-2", generation=2)
            lr.upsert_agent(state, agent_id="AGT-RT-2", role_id="idea_redteam_reviewer", conversation_id="cid-rt-2", generation=2)

            # Render dashboard and verify killed-idea postmortem & new roles appear cleanly with zero forbidden terms
            html_path = lr.render_dashboard(state)
            html = pathlib.Path(html_path).read_text(encoding="utf-8")
            self.assertIn("已斩杀 Idea 尸检档案", html)
            self.assertIn("GHR-M+Adam-v1", html)
            self.assertIn("idea_redteam_reviewer", html)
            self.assertNotIn("\u7a20\u5bc6", html)

            # Rewind Stage 2 -> Stage 1 (SURVEY) also works and cannot rewind forward
            state, kills_s2_to_s1 = lr.rewind_stage(state, "SURVEY", reason="补充最新顶会文献调研")
            self.assertEqual(state["research_stage"], "SURVEY")
            self.assertEqual(state["research_iteration"], 3)
            self.assertEqual(set(kills_s2_to_s1), {"cid-th-2", "cid-rt-2"})
            with self.assertRaises(RuntimeError):
                lr.rewind_stage(state, "EXP_PLAN", reason="非法前向回退")

    def test_skill_md_sha256_manifest_parity(self) -> None:
        """Ensure all 9 core files match exact byte sizes and SHA-256 prefixes declared in SKILL.md."""
        skill_md = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
        rows = re.findall(r"\|\s*`([^`]+)`\s*\|[^|]+\|\s*(\d+)\s*\|\s*`([0-9a-f]{12})`\s*\|", skill_md)
        self.assertEqual(len(rows), 9, f"Expected 9 core asset rows in SKILL.md, got {len(rows)}")
        for rel, size_str, expected_sha in rows:
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing core file: {rel}")
            raw = p.read_bytes()
            self.assertEqual(len(raw), int(size_str), f"Byte size mismatch for {rel}: actual={len(raw)} vs SKILL.md={size_str}")
            actual_sha = hashlib.sha256(raw).hexdigest()[:12]
            self.assertEqual(actual_sha, expected_sha, f"SHA-256 mismatch for {rel}: actual={actual_sha} vs SKILL.md={expected_sha}")


if __name__ == "__main__":
    unittest.main()
