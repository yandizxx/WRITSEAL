#!/usr/bin/env python3
"""Unit tests for Offline Multi-Model Reliability & Cost-Accuracy Analyzer (v2.5.0)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import evidence_aggregator, model_reliability, pipeline, review_ledger


class TestModelReliabilityAnalyzer(unittest.TestCase):
    def test_01_correlated_models_trigger_redundancy_and_collapse_n_eff(self):
        # Model A and Model B make the EXACT same errors on cases 1 and 2 -> phi = 1.0, N_eff = 1.0
        records = [
            {
                "case_id": f"c{i}",
                "gold_verdict": "REVISE" if i <= 4 else "PASS",
                "models": {
                    "mA": {"verdict": "PASS" if i in {1, 2} else ("REVISE" if i <= 4 else "PASS"), "cost_usd": 0.01},
                    "mB": {"verdict": "PASS" if i in {1, 2} else ("REVISE" if i <= 4 else "PASS"), "cost_usd": 0.02},
                },
            }
            for i in range(1, 9)
        ]
        rep = model_reliability.analyze_model_reliability(records)
        self.assertEqual(rep["case_count"], 8)
        self.assertEqual(len(rep["pairwise_error_correlation"]), 1)
        pair = rep["pairwise_error_correlation"][0]
        self.assertEqual(pair["phi_correlation"], 1.0)
        self.assertEqual(pair["error_jaccard"], 1.0)
        self.assertTrue(pair["correlated_error_warning"])
        self.assertEqual(rep["independence"]["effective_independent_models"], 1.0)
        self.assertEqual(rep["independence"]["status"], "high_redundancy")

        # mB is strictly dominated by mA (same F1, 2x cost)
        by_strat = {s["strategy"]: s for s in rep["cost_accuracy_comparison"]}
        self.assertTrue(by_strat["single:mA"]["pareto_optimal"])
        self.assertFalse(by_strat["single:mB"]["pareto_optimal"])

    def test_02_independent_complementary_models_boost_majority_vote_on_pareto_frontier(self):
        # 6 cases (3 REVISE, 3 PASS): each of 3 models errs on a DIFFERENT single case -> negative phi, N_eff = 3.0
        # Majority vote gets 6/6 (F1=1.0), beating every single model (F1 < 1.0) and landing on Pareto frontier!
        err_map = {"m1": {1}, "m2": {2}, "m3": {3}}
        records = []
        for i in range(1, 7):
            gold = "REVISE" if i <= 3 else "PASS"
            flipped = "PASS" if gold == "REVISE" else "REVISE"
            records.append({
                "case_id": f"c{i}",
                "gold_verdict": gold,
                "models": {
                    mid: {
                        "verdict": flipped if i in errs else gold,
                        "input_tokens": 1000,
                        "output_tokens": 200,
                    }
                    for mid, errs in err_map.items()
                },
            })
        pricing = {
            "m1": {"input_per_1m": 1.0, "output_per_1m": 2.0},
            "m2": {"input_per_1m": 2.0, "output_per_1m": 4.0},
            "m3": {"input_per_1m": 3.0, "output_per_1m": 6.0},
        }
        rep = model_reliability.analyze_model_reliability(records, pricing_table=pricing)
        self.assertEqual(rep["independence"]["effective_independent_models"], 3.0)
        self.assertEqual(rep["independence"]["status"], "high_independence")

        by_strat = {s["strategy"]: s for s in rep["cost_accuracy_comparison"]}
        maj = by_strat["ensemble:majority_vote"]
        self.assertEqual(maj["f1"], 1.0)
        self.assertEqual(maj["accuracy"], 1.0)
        self.assertTrue(maj["pareto_optimal"])
        self.assertGreater(maj["f1_gain_vs_best_single"], 0.0)
        self.assertIsNotNone(maj["cost_per_0_01_f1_gain_usd"])
        # Verify token pricing calculation for m1: (1000*1 + 200*2)/1e6 = 0.0014 per case
        self.assertAlmostEqual(rep["models"]["m1"]["avg_cost_per_case_usd"], 0.0014, places=6)

    def test_03_zero_error_variance_reports_none_phi_honestly(self):
        records = [
            {
                "case_id": "c1",
                "gold_verdict": "REVISE",
                "models": {
                    "m1": {"verdict": "REVISE", "cost_usd": 0.005},
                    "m2": {"verdict": "REVISE", "cost_usd": 0.005},
                },
            },
            {
                "case_id": "c2",
                "gold_verdict": "PASS",
                "models": {
                    "m1": {"verdict": "PASS", "cost_usd": 0.005},
                    "m2": {"verdict": "PASS", "cost_usd": 0.005},
                },
            },
        ]
        rep = model_reliability.analyze_model_reliability(records)
        self.assertIsNone(rep["pairwise_error_correlation"][0]["phi_correlation"])
        self.assertEqual(rep["independence"]["status"], "insufficient_error_variance")

    def test_04_manifest_and_arbitration_ledger_bridge_computes_issue_level_f1(self):
        src = "林深推开木门，掏出那只发黄的怀表。空气仿佛在这一刻凝固了，她眼底闪过一丝悲伤。"
        models = [
            {
                "model_id": "openai:gpt-4o",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {"category": "intrusive_narration", "quote": "空气仿佛在这一刻凝固了", "diagnosis": "套话", "fix": "删"},
                    {"category": "intrusive_narration", "quote": "她眼底闪过一丝悲伤", "diagnosis": "直白", "fix": "改"},
                ],
            },
            {
                "model_id": "anthropic:claude-3-5-sonnet",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {"category": "intrusive_narration", "quote": "空气仿佛在这一刻凝固了", "diagnosis": "套话", "fix": "删"},
                ],
            },
        ]
        agg = evidence_aggregator.aggregate_reviews(src, models)
        man = review_ledger.build_review_manifest(src, agg)
        id_true = man["confirmed_issues"][0]["issue_id"]
        id_fp = man["potential_issues"][0]["issue_id"]

        with tempfile.TemporaryDirectory(prefix="writseal_rel_bridge_") as td:
            lp = str(Path(td) / "arb.json")
            review_ledger.record_arbitration(lp, id_true, "accept")
            review_ledger.record_arbitration(lp, id_fp, "dismiss")
            ledger = review_ledger.load_arbitration_ledger(lp)
            recs = model_reliability.build_records_from_manifests([man], ledger)
            rep = model_reliability.analyze_model_reliability(recs)
            self.assertEqual(rep["models"]["anthropic:claude-3-5-sonnet"]["issue_level"]["f1"], 1.0)
            self.assertLess(rep["models"]["openai:gpt-4o"]["issue_level"]["precision"], 1.0)

    def test_05_cli_writseal_reliability_json_text_and_error_exit_code(self):
        sample = [
            {
                "case_id": "c1",
                "gold_verdict": "REVISE",
                "models": {
                    "m1": {"verdict": "REVISE", "cost_usd": 0.01},
                    "m2": {"verdict": "PASS", "cost_usd": 0.02},
                },
            },
            {
                "case_id": "c2",
                "gold_verdict": "PASS",
                "models": {
                    "m1": {"verdict": "PASS", "cost_usd": 0.01},
                    "m2": {"verdict": "PASS", "cost_usd": 0.02},
                },
            },
        ]
        with tempfile.TemporaryDirectory(prefix="writseal_rel_cli_") as td:
            in_p = Path(td) / "runs.json"
            in_p.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")

            buf_json = io.StringIO()
            with contextlib.redirect_stdout(buf_json):
                rc = pipeline.main(["reliability", "--input", str(in_p), "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf_json.getvalue())
            self.assertEqual(parsed["case_count"], 2)
            self.assertIn("single:m1", parsed["pareto_frontier"])

            buf_txt = io.StringIO()
            with contextlib.redirect_stdout(buf_txt):
                rc2 = pipeline.main(["reliability", "--input", str(in_p)])
            self.assertEqual(rc2, 0)
            self.assertIn("MULTI-MODEL RELIABILITY", buf_txt.getvalue())

            # Missing input returns exit code 2
            rc_err = pipeline.main(["reliability", "--input", str(Path(td) / "nope.json")])
            self.assertEqual(rc_err, 2)



    def test_06_v261_zero_evaluated_model_never_dominates_pareto_and_rejects_nan_neg(self):
        records = [
            {
                "case_id": "c1",
                "gold_verdict": "REVISE",
                "models": {
                    "m_real": {"verdict": "REVISE", "cost_usd": 0.01},
                    "m_dead": {"verdict": "ERROR"},
                },
            }
        ]
        rep = model_reliability.analyze_model_reliability(records)
        self.assertEqual(rep["best_single_model"], "single:m_real")
        by_s = {s["strategy"]: s for s in rep["cost_accuracy_comparison"]}
        self.assertEqual(by_s["single:m_dead"]["f1"], 0.0)
        self.assertFalse(by_s["single:m_dead"]["pareto_optimal"])
        self.assertTrue(by_s["single:m_real"]["pareto_optimal"])

        # Reject NaN/Inf/negative values
        for bad in (float("nan"), float("inf"), -1.0):
            bad_recs = [{"case_id": "c1", "gold_verdict": "REVISE", "models": {"m1": {"verdict": "REVISE", "cost_usd": bad}}}]
            with self.assertRaises(ValueError):
                model_reliability.analyze_model_reliability(bad_recs)

    def test_07_v261_unarbitrated_intentional_manifests_and_cli_manifests_flag(self):
        src = "林深推开木门，掏出那只发黄的怀表。空气仿佛在这一刻凝固了，她眼底闪过一丝悲伤。"
        models = [
            {
                "model_id": "m1",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {"category": "intrusive_narration", "quote": "空气仿佛在这一刻凝固了", "diagnosis": "套话", "fix": "删"},
                    {"category": "intrusive_narration", "quote": "她眼底闪过一丝悲伤", "diagnosis": "直白", "fix": "改"},
                ],
            },
            {
                "model_id": "m2",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {"category": "intrusive_narration", "quote": "空气仿佛在这一刻凝固了", "diagnosis": "套话", "fix": "删"},
                ],
            },
        ]
        agg = evidence_aggregator.aggregate_reviews(src, models)
        man = review_ledger.build_review_manifest(src, agg)
        id_true = man["confirmed_issues"][0]["issue_id"]
        id_int = man["potential_issues"][0]["issue_id"]

        # Unarbitrated manifest must be skipped rather than scored as gold PASS
        self.assertEqual(model_reliability.build_records_from_manifests([man], {"decisions": {}}), [])

        # Intentional issue must NOT count as FP, and CLI --manifests works end-to-end
        with tempfile.TemporaryDirectory(prefix="writseal_mcli_") as td:
            man_p = str(Path(td) / "man1.json")
            led_p = str(Path(td) / "arb.json")
            review_ledger.save_review_manifest(man, man_p)
            review_ledger.record_arbitration(led_p, id_true, "accept")
            review_ledger.record_arbitration(led_p, id_int, "intentional")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["reliability", "--manifests", man_p, "--arbitration-ledger", led_p, "--json"])
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            # m1 reported id_int which is marked intentional -> excluded from FP -> issue precision = 1.0
            self.assertEqual(out["models"]["m1"]["issue_level"]["precision"], 1.0)

    def test_08_v261_independence_all_error_and_mixed_perfect_model(self):
        # 100% joint error on both models -> correlated_error_warning=True, N_eff=1.0
        all_err = [
            {"case_id": f"c{i}", "gold_verdict": "REVISE", "models": {"m1": {"verdict": "PASS"}, "m2": {"verdict": "PASS"}}}
            for i in range(4)
        ]
        rep1 = model_reliability.analyze_model_reliability(all_err)
        self.assertTrue(rep1["pairwise_error_correlation"][0]["correlated_error_warning"])
        self.assertEqual(rep1["independence"]["effective_independent_models"], 1.0)

        # 2 identical-error models + 1 perfect model -> N_eff > 1.5 (not collapsed to 1.0)
        mixed = [
            {
                "case_id": f"c{i}",
                "gold_verdict": "REVISE" if i < 2 else "PASS",
                "models": {
                    "m1": {"verdict": "PASS" if i == 0 else ("REVISE" if i < 2 else "PASS")},
                    "m2": {"verdict": "PASS" if i == 0 else ("REVISE" if i < 2 else "PASS")},
                    "m3": {"verdict": "REVISE" if i < 2 else "PASS"},
                },
            }
            for i in range(4)
        ]
        rep2 = model_reliability.analyze_model_reliability(mixed)
        self.assertGreater(rep2["independence"]["effective_independent_models"], 1.5)


if __name__ == "__main__":
    unittest.main()
