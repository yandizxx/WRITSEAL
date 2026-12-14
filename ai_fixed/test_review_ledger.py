#!/usr/bin/env python3
"""Unit tests for Reproducible Review Manifests & Human Arbitration Loop (v2.4.0)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import contextlib
import io
import json
from unittest import mock
from ai_fixed import evaluator, evidence_aggregator, pipeline, review_ledger


class TestReviewManifestAndArbitrationLoop(unittest.TestCase):
    def _sample_aggregated(self):
        src = "林深推开木门，掏出那只发黄的怀表。空气仿佛在这一刻凝固了，她眼底闪过一丝悲伤。"
        models = [
            {
                "model_id": "openai:gpt-4o",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "空气仿佛在这一刻凝固了",
                        "diagnosis": "高频 AI 套话",
                        "fix": "删去套话，改为具体动作",
                    },
                    {
                        "category": "continuity_ledger_conflict",
                        "quote": "她眼底闪过一丝悲伤",
                        "diagnosis": "情绪直白贴标签",
                        "fix": "改为身体动作细节",
                    },
                ],
            },
            {
                "model_id": "anthropic:claude-3-5-sonnet",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "空气仿佛在这一刻凝固了",
                        "diagnosis": "典型套话",
                        "fix": "删除",
                    },
                ],
            },
        ]
        return src, evidence_aggregator.aggregate_reviews(src, models)

    def test_01_reproducible_manifest_roundtrip_and_deterministic_ids(self):
        src, agg = self._sample_aggregated()
        m1 = review_ledger.build_review_manifest(src, agg, prompt_text="system prompt v1")
        m2 = review_ledger.build_review_manifest(src, agg, prompt_text="system prompt v1")
        self.assertEqual(m1["manifest_id"], m2["manifest_id"])
        self.assertEqual(m1["source_sha256"], m2["source_sha256"])
        self.assertEqual(len(m1["confirmed_issues"]), 1)
        self.assertIn("issue_id", m1["confirmed_issues"][0])

        with tempfile.TemporaryDirectory(prefix="writseal_manifest_") as td:
            out_p = str(Path(td) / "manifest.json")
            review_ledger.save_review_manifest(m1, out_p)
            loaded = review_ledger.load_review_manifest(out_p)
            self.assertEqual(loaded["manifest_id"], m1["manifest_id"])

    def test_02_arbitration_loop_exempts_intentional_and_computes_calibration(self):
        src, agg = self._sample_aggregated()
        manifest = review_ledger.build_review_manifest(src, agg)
        id_confirmed = manifest["confirmed_issues"][0]["issue_id"]
        id_potential = manifest["potential_issues"][0]["issue_id"]

        with tempfile.TemporaryDirectory(prefix="writseal_arb_") as td:
            ledger_p = str(Path(td) / "arbitration.json")
            review_ledger.record_arbitration(
                ledger_p, id_confirmed, "intentional", quote="空气仿佛在这一刻凝固了", category="intrusive_narration", reason="反讽语境刻意保留"
            )
            review_ledger.record_arbitration(
                ledger_p, id_potential, "dismiss", quote="她眼底闪过一丝悲伤", category="continuity_ledger_conflict", reason="审校误判"
            )
            ledger = review_ledger.load_arbitration_ledger(ledger_p)
            replayed = review_ledger.apply_arbitration_ledger(agg, ledger)
            self.assertEqual(replayed["verdict"], "PASS")
            self.assertTrue(replayed["verdict_adjusted_by_arbitration"])
            self.assertEqual(replayed["confirmed_issues"], [])
            self.assertEqual(replayed["potential_issues"], [])
            self.assertEqual(replayed["exempted_count"], 2)
            stats = replayed["calibration_stats"]
            self.assertEqual(stats["intentional"], 1)
            self.assertEqual(stats["dismissed"], 1)
            self.assertEqual(stats["precision_estimate"], 0.0)

    def test_03_invalid_decision_rejected_and_accepted_stays_active(self):
        src, agg = self._sample_aggregated()
        manifest = review_ledger.build_review_manifest(src, agg)
        id_confirmed = manifest["confirmed_issues"][0]["issue_id"]

        with tempfile.TemporaryDirectory(prefix="writseal_arb2_") as td:
            ledger_p = str(Path(td) / "arbitration.json")
            with self.assertRaises(ValueError):
                review_ledger.record_arbitration(ledger_p, id_confirmed, "ignore_forever")

            review_ledger.record_arbitration(ledger_p, id_confirmed, "accept", reason="确认为 AI 套话")
            ledger = review_ledger.load_arbitration_ledger(ledger_p)
            replayed = review_ledger.apply_arbitration_ledger(agg, ledger)
            self.assertEqual(replayed["verdict"], "REVISE")
            self.assertEqual(replayed["confirmed_issues"][0]["arbitration_decision"], "accept")
            self.assertEqual(replayed["calibration_stats"]["precision_estimate"], 1.0)



    def test_04_v241_inconclusive_never_flipped_to_pass_and_manifest_binds_providers(self):
        src, agg = self._sample_aggregated()
        agg_inc = dict(agg, verdict="REVISE", inconclusive=True, inconclusive_reason="quorum_not_met")
        manifest = review_ledger.build_review_manifest(src, agg)
        id_c = manifest["confirmed_issues"][0]["issue_id"]
        id_p = manifest["potential_issues"][0]["issue_id"]
        with tempfile.TemporaryDirectory(prefix="writseal_inc_") as td:
            lp = str(Path(td) / "ledger.json")
            review_ledger.record_arbitration(lp, f"  {id_c.upper()}  ", "dismiss")
            review_ledger.record_arbitration(lp, id_p, "intentional")
            ledger = review_ledger.load_arbitration_ledger(lp)
            replayed = review_ledger.apply_arbitration_ledger(agg_inc, ledger)
            self.assertEqual(replayed["verdict"], "REVISE")
            self.assertFalse(replayed["verdict_adjusted_by_arbitration"])

        agg_alt = dict(agg, provider_statuses=[{"model_id": "openai:gpt-4o", "status": "error"}])
        m_a = review_ledger.build_review_manifest(src, agg)
        m_b = review_ledger.build_review_manifest(src, agg_alt)
        self.assertNotEqual(m_a["manifest_id"], m_b["manifest_id"])

    def test_05_v241_evaluator_manifest_ledger_cli_and_writseal_arbitrate(self):
        src = "林深推开木门，空气仿佛在这一刻凝固了，她转身离去。"
        with tempfile.TemporaryDirectory(prefix="writseal_ev_cli_") as td:
            man_p = str(Path(td) / "m.json")
            led_p = str(Path(td) / "l.json")
            # 1. Dry-run evaluate with --save-manifest
            from ai_fixed import sepia_lint
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = sepia_lint.main(["evaluate", "--text", src, "--dry-run", "--save-manifest", man_p, "--json"])
            self.assertEqual(rc, 0)
            out_json = json.loads(buf.getvalue())
            self.assertIn("manifest_id", out_json)
            self.assertTrue(Path(man_p).is_file())

            # 2. writseal arbitrate records decision and prints stats
            iid = review_ledger.compute_issue_id("intrusive_narration", "空气仿佛在这一刻凝固了")
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = pipeline.main(["arbitrate", "--ledger", led_p, "--issue-id", iid, "--decision", "dismiss", "--json"])
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(buf2.getvalue())["stats"]["dismissed"], 1)

            # 3. Multi-provider deterministic_backed recognizes continuity_ledger_conflict & Chinese alias
            fake_reply = json.dumps({
                "verdict": "REVISE",
                "is_transition_chapter": False,
                "findings": [
                    {
                        "category": "台账自相矛盾",
                        "quote": "林深推开木门，空气仿佛在这一刻凝固了",
                        "diagnosis": "台账时间线冲突",
                        "fix": "修正时间线",
                    }
                ],
                "summary": "test",
            }, ensure_ascii=False)
            mem_issues = [{"detail": "林深推开木门，空气仿佛在这一刻凝固了"}]
            with mock.patch.object(evaluator, "_call_provider_api", return_value=fake_reply),                  mock.patch.object(evaluator, "_load_memory_issues", return_value=mem_issues):
                res = evaluator.evaluate_multi_provider(src, providers="openai:gpt-4o,anthropic:claude-3-5-sonnet")
            self.assertEqual(len(res["confirmed_issues"]), 1)
            self.assertTrue(res["confirmed_issues"][0]["deterministic_backed"])


if __name__ == "__main__":
    unittest.main()
