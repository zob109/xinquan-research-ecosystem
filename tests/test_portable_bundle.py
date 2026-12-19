"""Standalone portable verification suite for xinquan-research-ecosystem."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import live_runtime as lr  # noqa: E402
import paper_fetcher as pf  # noqa: E402


class TestPortableEcosystemBundle(unittest.TestCase):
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
            self.assertNotIn("\u7a20\u5bc6", html)


if __name__ == "__main__":
    unittest.main()
