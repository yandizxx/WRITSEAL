#!/usr/bin/env python3
"""TDD & Goldfish regression suite for WRITSEAL P0 SSOT sync & semantic_memory hardening."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)


class TestSSOTSyncAndDriftGuard(unittest.TestCase):
    def test_01_wilson_ci_95_known_values_and_edges(self):
        from ai_fixed import ssot_sync

        lo, hi = ssot_sync.wilson_ci_95(15, 25)
        self.assertAlmostEqual(lo, 0.407, delta=0.002)
        self.assertAlmostEqual(hi, 0.766, delta=0.002)

        lo_fnr, hi_fnr = ssot_sync.wilson_ci_95(10, 25)
        self.assertAlmostEqual(lo_fnr, 0.234, delta=0.002)
        self.assertAlmostEqual(hi_fnr, 0.593, delta=0.002)

        lo_zero, hi_zero = ssot_sync.wilson_ci_95(0, 95)
        self.assertEqual(lo_zero, 0.0)
        self.assertLess(hi_zero, 0.04)

        with self.assertRaises(ValueError):
            ssot_sync.wilson_ci_95(0, 0)
        with self.assertRaises(ValueError):
            ssot_sync.wilson_ci_95(26, 25)

    def test_02_live_repo_ssot_metrics_and_zero_drift(self):
        from ai_fixed import config_loader, ssot_sync

        # Blocker 1 guard: runtime SSOT must load ai_fixed/data first (not config/)
        self.assertEqual(config_loader.CONFIG_DIR.name, "data")
        self.assertEqual(config_loader.CONFIG_DIR.parent.name, "ai_fixed")

        metrics = ssot_sync.collect_ssot_metrics(ROOT)
        cfg = json.loads((Path(ROOT) / "ai_fixed/data/lint_config.json").read_text(encoding="utf-8"))
        self.assertEqual(metrics["rules_count"], len(cfg["rule_patterns"]))
        self.assertEqual(metrics["advisory_rules_count"], len(cfg["advisory_rules"]))

        result = ssot_sync.check_repo(ROOT)
        self.assertTrue(result["ok"], f"SSOT drift detected: {result['drifts']}")
        self.assertEqual(result["drifts"], [])

        readme = (Path(ROOT) / "README.md").read_text(encoding="utf-8")
        self.assertIn("简体中文", readme)
        self.assertIn("zh-Hans", readme)
        self.assertIn(metrics["blindtest_recall_ci95"][0], readme)
        self.assertIn(metrics["blindtest_recall_ci95"][1], readme)

        baseline = (Path(ROOT) / "BASELINE.txt").read_text(encoding="utf-8")
        self.assertIn(f"rules_count: {metrics['rules_count']}", baseline)
        self.assertIn(f"advisory_rules_count: {metrics['advisory_rules_count']}", baseline)

    def test_03_drift_detection_and_one_way_sync_recovery(self):
        from ai_fixed import ssot_sync

        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td) / "repo"
            (fake_root / "ai_fixed" / "data").mkdir(parents=True)
            (fake_root / "config").mkdir(parents=True)
            (fake_root / "03-进阶Skills完整版" / "demo_skill").mkdir(parents=True)
            (fake_root / "01-小白复制即用指令卡").mkdir(parents=True)

            shutil.copy2(Path(ROOT) / "ai_fixed/data/lint_config.json", fake_root / "ai_fixed/data/lint_config.json")
            shutil.copy2(Path(ROOT) / "ai_fixed/data/authors_config.json", fake_root / "ai_fixed/data/authors_config.json")
            shutil.copy2(Path(ROOT) / "README.md", fake_root / "README.md")
            shutil.copy2(Path(ROOT) / "BASELINE.txt", fake_root / "BASELINE.txt")
            (fake_root / "03-进阶Skills完整版/demo_skill/SKILL.md").write_text("# demo\n", encoding="utf-8")
            (fake_root / "01-小白复制即用指令卡/01-demo.md").write_text("# card\n", encoding="utf-8")

            # Introduce drift in config/, BASELINE.txt, AND README.md
            (fake_root / "config/lint_config.json").write_text('{"drifted": true}\n', encoding="utf-8")
            (fake_root / "config/authors_config.json").write_text('{"drifted": true}\n', encoding="utf-8")
            (fake_root / "BASELINE.txt").write_text("rules_count: 20\n", encoding="utf-8")
            rm_drifted = (fake_root / "README.md").read_text(encoding="utf-8").replace(f"v{ssot_sync.collect_ssot_metrics(fake_root)['version']}", "v8.0.0", 1)
            (fake_root / "README.md").write_text(rm_drifted, encoding="utf-8")

            before = ssot_sync.check_repo(str(fake_root))
            self.assertFalse(before["ok"])
            drifted_targets = {d["target"] for d in before["drifts"]}
            self.assertIn("config/lint_config.json", drifted_targets)
            self.assertIn("config/authors_config.json", drifted_targets)
            self.assertIn("BASELINE.txt", drifted_targets)
            self.assertIn("README.md", drifted_targets)

            # One-way sync fixes all drifts
            ssot_sync.sync_repo(str(fake_root))
            after = ssot_sync.check_repo(str(fake_root))
            self.assertTrue(after["ok"], f"Still drifted after sync: {after['drifts']}")
            self.assertEqual(
                (fake_root / "config/lint_config.json").read_bytes(),
                (fake_root / "ai_fixed/data/lint_config.json").read_bytes(),
            )
            self.assertIn("1 套 `SKILL.md`", (fake_root / "README.md").read_text(encoding="utf-8"))

    def test_04_cli_check_exit_codes_and_invalid_root(self):
        r_ok = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.ssot_sync", "--check", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_ok.returncode, 0, msg=r_ok.stderr + r_ok.stdout)
        payload = json.loads(r_ok.stdout)
        self.assertTrue(payload["ok"])

        r_bad = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.ssot_sync", "--root", "/nonexistent_writseal_path_xyz", "--check"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_bad.returncode, 2)
        self.assertNotIn("Traceback", r_bad.stderr)

    def test_05_goldfish_blocker_and_semantic_memory_regressions(self):
        """Goldfish regressions: no silent README no-op, consistent dynamic CI point-estimates, zero future mention leakage, max_events cache key, gb18030 & dangling symlink."""
        from ai_fixed import semantic_memory, ssot_sync

        # 1. Reworded/broken README anchor MUST fail loudly (never silent no-op)
        m = ssot_sync.collect_ssot_metrics(ROOT)
        with self.assertRaises(ValueError):
            ssot_sync.render_readme("# WRITSEAL (v8.9.0)\n- 内置 20 条规则\n", m)

        # 2. Mutating BLINDTEST_AI_HITS updates BOTH point-estimate AND Wilson CI consistently
        orig_hits = ssot_sync.BLINDTEST_AI_HITS
        try:
            ssot_sync.BLINDTEST_AI_HITS = 18
            m18 = ssot_sync.collect_ssot_metrics(ROOT)
            bl18 = ssot_sync.render_baseline(m18)
            self.assertIn("18/25 (72.0% recall, 95% Wilson CI 52.4%-85.7%", bl18)
            self.assertNotIn("15/25", bl18)
        finally:
            ssot_sync.BLINDTEST_AI_HITS = orig_hits

        # 3. semantic_memory: zero future mention-count leakage, max_events cache isolation, gb18030 & dangling symlink
        with tempfile.TemporaryDirectory() as td:
            ch_dir = os.path.join(td, "chapters")
            os.makedirs(ch_dir)
            # Ch1: 周建 appears once, 老郑 appears twice (GB18030 encoded!)
            Path(ch_dir, "ch01.txt").write_bytes(
                "第1章：老郑说今天先盘点。老郑把账本递过去。周建点头答应。".encode("gb18030")
            )
            # Ch2: 周建 appears 10 times in the future
            Path(ch_dir, "ch02.txt").write_text(
                "第2章：" + "周建说继续核对。周建拿起钢笔。" * 5, encoding="utf-8"
            )
            cache_p = os.path.join(td, "cache.json")
            r_e1 = semantic_memory.build_semantic_memory(ch_dir, cache_path=cache_p, max_events=1)
            self.assertEqual(len(r_e1["chapters"][0]["key_events"]), 1)

            # target_chapter=1 must NOT leak Ch2's 10 mentions of 周建
            top1 = {e["name"]: e for e in semantic_memory.select_top_k_entities(r_e1, target_chapter=1, top_k=5)}
            self.assertEqual(top1["周建"]["total_mentions"], 1)
            self.assertGreater(top1["老郑"]["total_mentions"], top1["周建"]["total_mentions"])

            # Switching max_events=3 must miss cache (no stale 1-event collision)
            r_e3 = semantic_memory.build_semantic_memory(ch_dir, cache_path=cache_p, max_events=3)
            self.assertEqual(r_e3["cache_stats"]["hits"], 0)
            self.assertEqual(r_e3["cache_stats"]["misses"], 2)

            # Dangling symlink cache path must raise ValueError
            dangling = os.path.join(td, "dangling_cache.json")
            try:
                os.symlink(os.path.join(td, "does_not_exist.json"), dangling)
            except OSError:
                pass
            else:
                with self.assertRaises(ValueError):
                    semantic_memory.build_semantic_memory(ch_dir, cache_path=dangling)


    def test_06_v282_compatibility_ssot_4tier_and_manifest(self):
        """v2.8.2 regressions: COMPATIBILITY.md SSOT sync, 4-tier test runner, and corpus calibration manifest."""
        from ai_fixed import ssot_sync, test_runner

        # 1. COMPATIBILITY.md must stay aligned with SSOT version and declare zh-Hans scope
        compat_txt = (Path(ROOT) / "COMPATIBILITY.md").read_text(encoding="utf-8")
        ver = ssot_sync.collect_ssot_metrics(ROOT)["version"]
        self.assertIn(f"v{ver}", compat_txt)
        self.assertIn("zh-Hans", compat_txt)
        self.assertNotIn("v8.2.6", compat_txt)

        # 2. 4-tier discovery partitions modules cleanly without overlap
        fast_mods = set(test_runner.discover_test_modules("fast"))
        skills_mods = set(test_runner.discover_test_modules("skills"))
        pkg_mods = set(test_runner.discover_test_modules("packaging"))
        all_mods = set(test_runner.discover_test_modules("all"))
        self.assertEqual(fast_mods & skills_mods, set())
        self.assertEqual(fast_mods & pkg_mods, set())
        self.assertEqual(skills_mods & pkg_mods, set())
        self.assertEqual(fast_mods | skills_mods | pkg_mods, all_mods)
        self.assertEqual(set(test_runner.discover_test_modules("slow")), skills_mods | pkg_mods)

        # 3. Corpus calibration manifest verifier passes live
        r_man = subprocess.run(
            [sys.executable, "-B", "benchmarks/reproduce_corpus_calibration.py", "--verify-manifest", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_man.returncode, 0, msg=r_man.stderr + r_man.stdout)
        payload = json.loads(r_man.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["works_count"], 15)
        self.assertEqual(payload["chapters"], 470)
        self.assertEqual(payload["cjk_chars"], 1838216)

if __name__ == "__main__":
    unittest.main()
