#!/usr/bin/env python3
"""Unit tests for Semantic Benchmark 2.0 validator, anti-contamination & evaluator (v2.6.0)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import benchmark_v2, pipeline

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "benchmarks" / "semantic_v2" / "starter_seed.jsonl"


class TestSemanticBenchmarkV2(unittest.TestCase):
    def test_01_starter_seed_validates_schema_and_evaluates_all_5_genres(self):
        cases = benchmark_v2.load_dataset(str(SEED_PATH))
        self.assertEqual(len(cases), 10)
        rep = benchmark_v2.evaluate_benchmark_v2(cases)
        self.assertTrue(rep["validation"]["schema_ok"])
        self.assertEqual(rep["validation"]["contamination_count"], 0)
        self.assertEqual(rep["validation"]["split_counts"], {"dev_set": 5, "sealed_holdout": 5})
        self.assertEqual(len(rep["by_genre"]), 5)
        self.assertEqual(rep["overall"]["hard_negative_fpr"], 0.0)
        # Starter seed is synthetic & < 200 cases, so v3_gate_passed MUST honestly be False!
        self.assertFalse(rep["v3_gate_passed"])
        self.assertGreaterEqual(len(rep["validation"]["v3_quota_blockers"]), 2)

    def test_02_dev_holdout_content_contamination_is_rejected(self):
        cases = benchmark_v2.load_dataset(str(SEED_PATH))
        # Copy a dev_set chapter verbatim into a sealed_holdout case -> must fail validation
        contaminated = [dict(c) for c in cases[:2]]
        contaminated[1] = dict(contaminated[0], case_id="leaked_holdout_01", split="sealed_holdout")
        val = benchmark_v2.validate_dataset(contaminated)
        self.assertFalse(val["schema_ok"])
        self.assertGreaterEqual(val["contamination_count"], 1)
        with self.assertRaises(ValueError):
            benchmark_v2.evaluate_benchmark_v2(contaminated)

    def test_03_cohens_kappa_inter_annotator_agreement(self):
        perfect = [(True, True), (True, True), (False, False), (False, False)]
        self.assertEqual(benchmark_v2.compute_cohens_kappa(perfect), 1.0)
        chance = [(True, True), (True, False), (False, True), (False, False)]
        self.assertEqual(benchmark_v2.compute_cohens_kappa(chance), 0.0)
        self.assertIsNone(benchmark_v2.compute_cohens_kappa([]))

    def test_04_cli_writseal_benchmark_v2_schema_pass_and_honest_v3_gate_block(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_schema = pipeline.main(["benchmark-v2", "--dataset", str(SEED_PATH), "--check-schema", "--json"])
        self.assertEqual(rc_schema, 0)
        parsed = json.loads(buf.getvalue())
        self.assertTrue(parsed["validation"]["schema_ok"])
        self.assertFalse(parsed["v3_gate_passed"])

        # Strict v3 gate MUST exit 1 on starter seed (<200 synthetic cases)
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc_v3 = pipeline.main(["benchmark-v2", "--dataset", str(SEED_PATH), "--check-v3-gate"])
        self.assertEqual(rc_v3, 1)
        self.assertIn("v3.0.0 Gate Ready: False", buf2.getvalue())

        # Missing dataset returns exit 2
        with tempfile.TemporaryDirectory() as td:
            rc_missing = pipeline.main(["benchmark-v2", "--dataset", str(Path(td) / "missing.jsonl")])
            self.assertEqual(rc_missing, 2)



    def test_05_v261_path_traversal_rejected_and_check_schema_exits_1_with_json(self):
        cases = benchmark_v2.load_dataset(str(SEED_PATH))
        evil = dict(cases[0], chapters=[{"file": "../../pwned.txt", "text": "a"}, {"file": "ch02.txt", "text": "b"}])
        val = benchmark_v2.validate_dataset([evil])
        self.assertFalse(val["schema_ok"])

        with tempfile.TemporaryDirectory(prefix="writseal_b2_evil_") as td:
            p = Path(td) / "evil.jsonl"
            p.write_text(json.dumps(evil, ensure_ascii=False) + "\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["benchmark-v2", "--dataset", str(p), "--check-schema", "--json"])
            self.assertEqual(rc, 1)
            out = json.loads(buf.getvalue())
            self.assertFalse(out["validation"]["schema_ok"])

    def test_06_v261_within_split_duplication_and_zero_variance_kappa(self):
        # Zero-variance all-True pairs -> kappa must be None (undefined), never 1.0
        self.assertIsNone(benchmark_v2.compute_cohens_kappa([(True, True), (True, True)]))
        cases = benchmark_v2.load_dataset(str(SEED_PATH))
        cloned = [cases[0], dict(cases[0], case_id="cloned_dev_dup")]
        val = benchmark_v2.validate_dataset(cloned)
        self.assertGreaterEqual(val["within_split_duplicate_chapters"], 2)
        self.assertTrue(any("within_split_duplicate_chapters" in b for b in val["v3_quota_blockers"]))

    def test_07_v261_ci_includes_benchmark_v2_and_full_v3_blockers(self):
        ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("benchmark_semantic_v2.py --check-schema", ci_text)
        cases = benchmark_v2.load_dataset(str(SEED_PATH))
        rep = benchmark_v2.evaluate_benchmark_v2(cases)
        # v2.7.0 cross-genre recall upgrade: starter_seed now clears quality metrics while volume/human-verification gates remain honestly blocked
        self.assertEqual(rep["entity_metrics"]["recall"], 1.0)
        self.assertEqual(rep["advisory_metrics"]["recall"], 1.0)
        self.assertEqual(rep["overall"]["hard_negative_fpr"], 0.0)
        blockers = " ".join(rep["v3_gate_blockers"])
        self.assertIn("dev_set=", blockers)
        self.assertIn("tags_below_20=", blockers)
        self.assertIn("human_verified_real_cases=", blockers)
        # Verify sealed_holdout quality blockers still trigger on a deliberately degraded holdout case
        degraded = [
            {
                "schema_version": "2.0",
                "case_id": "degraded_holdout_01",
                "split": "sealed_holdout",
                "genre": "xianxia",
                "difficulty_tags": ["relationship_reversal"],
                "provenance": {"origin": "starter_seed_synthetic", "license": "MIT", "human_verified": False, "annotators": ["a", "b"]},
                "unreliable_chapters": [],
                "chapters": [{"file": "ch01.txt", "text": "山风吹过空谷，无人说话。"}, {"file": "ch02.txt", "text": "夜色降临，竹林沙沙作响。"}],
                "annotations": {
                    "expected_entities": [{"id": "不存在人物", "type": "character"}],
                    "forbidden_entities": [],
                    "expected_advisory_types": ["relationship_jump"],
                    "forbidden_advisory_types": [],
                    "annotator_a_positive": True,
                    "annotator_b_positive": True,
                },
            }
        ]
        deg_rep = benchmark_v2.evaluate_benchmark_v2(degraded)
        deg_blockers = " ".join(deg_rep["v3_gate_blockers"])
        self.assertIn("sealed_holdout_entity_f1=", deg_blockers)
        self.assertIn("sealed_holdout_advisory_f1=", deg_blockers)


if __name__ == "__main__":
    unittest.main()
