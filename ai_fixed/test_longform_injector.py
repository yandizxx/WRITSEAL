#!/usr/bin/env python3
"""TDD suite for 2,000+ char/chapter programmatic continuity fault-injection benchmark (#5)."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)


class TestLongformFaultInjectionBenchmark(unittest.TestCase):
    def test_01_clean_longform_chapters_exceed_2000_chars_with_zero_fp(self):
        from ai_fixed import chapter_discovery, longform_injector

        chapters = longform_injector.generate_clean_longform_book(seed=1)
        self.assertEqual(len(chapters), 3)
        for fname, text in chapters:
            vis = chapter_discovery.count_visible_chars(text)
            self.assertGreaterEqual(vis, 2000, f"{fname} too short: {vis} chars (< 2000)")

    def test_02_fault_injection_suite_exact_type_recall_and_zero_fp(self):
        from ai_fixed import longform_injector

        report = longform_injector.run_fault_injection_suite()
        self.assertTrue(report["gate_passed"], f"Fault injection suite failed: {report}")
        self.assertGreaterEqual(report["min_chapter_chars"], 2000)
        self.assertEqual(report["cases"], 7)  # 1 clean control + 6 programmatic fault injections
        self.assertEqual(report["chapters"], 21)
        self.assertEqual(report["exact_type_recall"], 1.0)
        self.assertEqual(report["fpr"], 0.0)

        by_id = {c["id"]: c for c in report["results"]}
        self.assertFalse(by_id["clean_2k_control"]["actual_strict_fail"])
        self.assertEqual(by_id["clean_2k_control"]["detected_issue_types"], [])

        for case_id, expected_type in (
            ("inject_timeline_regression", "timeline_conflict"),
            ("inject_underage_driving", "underage_action_conflict"),
            ("inject_valuation_scale_jump", "valuation_scale_conflict"),
            ("inject_store_status_conflict", "store_status_conflict"),
            ("inject_store_ledger_regression", "store_ledger_regression"),
            ("inject_prop_wardrobe_shift", "prop_or_wardrobe_shift"),
        ):
            self.assertIn(expected_type, by_id[case_id]["detected_issue_types"])
            self.assertTrue(by_id[case_id]["passed"], f"{case_id} failed: {by_id[case_id]}")

        # Advisory warning must NEVER trigger strict failure
        self.assertFalse(by_id["inject_prop_wardrobe_shift"]["actual_strict_fail"])

    def test_03_benchmark_longform_cli_enforces_exact_types_and_injection_suite(self):
        r = subprocess.run(
            [sys.executable, "-B", "benchmark_longform.py", "--json", "--check-gate"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r.returncode, 0, msg=r.stderr + r.stdout)
        data = json.loads(r.stdout)
        self.assertTrue(data["gate_passed"])
        self.assertIn("injection_suite", data)
        inj = data["injection_suite"]
        self.assertTrue(inj["gate_passed"])
        self.assertGreaterEqual(inj["min_chapter_chars"], 2000)
        self.assertEqual(inj["exact_type_recall"], 1.0)
        self.assertEqual(inj["fpr"], 0.0)


if __name__ == "__main__":
    unittest.main()
