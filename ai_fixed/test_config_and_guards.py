import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ai_fixed"))

import config_loader
import sepia_lint


class TestConfigAndHumanGuards(unittest.TestCase):
    def test_01_all_95_human_guards_zero_fp_and_hemingway_all_10_zero_flat(self):
        guard_dirs = [
            ROOT / "blindtest" / "human",
            ROOT / "blindtest" / "guard_webnovel",
            ROOT / "blindtest" / "guard_business",
            ROOT / "blindtest" / "guard_v800" / "hemingway_minimalist",
            ROOT / "blindtest" / "guard_v800" / "news_report",
            ROOT / "blindtest" / "guard_v800" / "objective_scene",
            ROOT / "blindtest" / "guard_v800" / "manual_bio",
            ROOT / "blindtest" / "guard_v800" / "wuxia",
        ]
        total_n = 0
        fps = []
        for d in guard_dirs:
            for f in sorted(d.glob("*.txt")):
                total_n += 1
                sc = sepia_lint.compute_score(f.read_text(encoding="utf-8"))
                if sc["total"] > 30.0:
                    fps.append((f.name, sc["total"]))
        self.assertEqual(total_n, 95)
        self.assertEqual(fps, [], f"Human guard false positives: {fps}")

        for f in sorted((ROOT / "blindtest" / "guard_v800" / "hemingway_minimalist").glob("*.txt")):
            sc = sepia_lint.compute_score(f.read_text(encoding="utf-8"))
            self.assertEqual(sc["components"]["flat_sketch_ai"], 0.0, f"{f.name} triggered flat_sketch_ai")
            self.assertLessEqual(sc["total"], 15.0, f"{f.name} total too high: {sc['total']}")

    def test_02_zero_sample_overfitting_and_flat_sketch_dual_cap(self):
        src = (ROOT / "ai_fixed" / "sepia_lint.py").read_text(encoding="utf-8")
        for forbidden in ("_CLOCK_OPEN_RE", "_TIME_STEP_RE", "_ROUTINE_CLOSE_RE", "_NON_FICTION_MARKER_RE"):
            self.assertNotIn(forbidden, src)

        single_defect = (
            "系统运行处于正常状态，各项参数维持在预定区间之内。"
            "团队成员按照既定安排推进日常任务，整体进度保持平稳。"
            "相关部门完成了常规巡检工作，数据指标符合基本要求。"
            "值班人员记录了核心运行状态，各类反馈信息保持一致。"
            "后续计划将按原有节奏有序展开，确保阶段目标顺利达成。"
        )
        sc_s = sepia_lint.compute_score(single_defect)
        self.assertGreater(sc_s["components"]["flat_sketch_ai"], 0.0)
        self.assertLessEqual(sc_s["components"]["flat_sketch_ai"], 15.0)
        self.assertLessEqual(sc_s["total"], 30.0)

        stacked = (
            "早上例行检查了系统运行状态，首先确认各项基础参数保持平稳。"
            "上午继续梳理了日常推进方案，其次核对各部门的常规工作安排。"
            "下午按计划完成了阶段性巡检，最后汇总了相关指标与后续步骤。"
            "傍晚整理完当日常规记录材料，确保整体流程维持在既定区间内。"
        )
        sc_k = sepia_lint.compute_score(stacked)
        self.assertGreater(sc_k["components"]["flat_sketch_ai"], 15.0)
        self.assertLessEqual(sc_k["components"]["flat_sketch_ai"], 30.0)
        self.assertGreater(sc_k["total"], 30.0)

    def test_03_config_loader_rejects_bad_configs_and_nan_inf(self):
        bad_payloads = [
            {"score_weights": {"cliche": float("nan")}},
            {"score_weights": {"cliche": float("inf")}},
            {"four_dim_weights": {"character": float("nan")}},
            {"thresholds": {"flat_sketch_max_score": float("inf")}},
            {"thresholds": {"flat_sketch_max_score": 150.0}},
            {"thresholds": {"flat_sketch_stacked_max_score": 150.0}},
            {"thresholds": {"flat_sketch_max_score": 25.0, "flat_sketch_stacked_max_score": 10.0}},
            {"rule_patterns": []},
        ]
        with tempfile.TemporaryDirectory() as td:
            for idx, payload in enumerate(bad_payloads):
                p = Path(td) / f"bad_{idx}.json"
                p.write_text(json.dumps(payload, allow_nan=True), encoding="utf-8")
                with self.assertRaises(config_loader.ConfigValidationError, msg=f"Should reject {payload}"):
                    config_loader.load_lint_config(str(p))

            # Valid custom override works and restores cleanly
            ok_p = Path(td) / "ok.json"
            ok_p.write_text(json.dumps({"thresholds": {"rework_threshold": 20.0}}), encoding="utf-8")
            try:
                sepia_lint.apply_config(str(ok_p))
                self.assertEqual(sepia_lint.DEFAULT_REWORK_THRESHOLD, 20.0)
            finally:
                sepia_lint.apply_config(None)
            self.assertEqual(sepia_lint.DEFAULT_REWORK_THRESHOLD, 30.0)


    def test_04_optional_thresholds_validated_not_polluting_weights_and_max_hits_guard(self):
        import subprocess
        # 1. Weight dicts must NOT be polluted by optional threshold keys
        self.assertEqual(set(sepia_lint.SCORE_WEIGHTS.keys()), set(config_loader.REQUIRED_SCORE_WEIGHT_KEYS))
        self.assertEqual(set(sepia_lint.FOUR_DIM_WEIGHTS.keys()), set(config_loader.REQUIRED_FOUR_DIM_KEYS))

        # 2. Optional threshold overrides MUST actually take effect via --config
        base_cfg = json.loads((ROOT / "config" / "lint_config.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            override_p = Path(td) / "override.json"
            c = json.loads(json.dumps(base_cfg))
            c["thresholds"]["rework_density_per_1k"] = 99.0
            c["thresholds"]["min_score_chars"] = 50
            c["thresholds"]["short_min_hits"] = 5
            override_p.write_text(json.dumps(c), encoding="utf-8")
            loaded = config_loader.load_lint_config(str(override_p))
            self.assertEqual(loaded["thresholds"]["rework_density_per_1k"], 99.0)
            self.assertEqual(loaded["thresholds"]["min_score_chars"], 50.0)
            self.assertEqual(loaded["thresholds"]["short_min_hits"], 5.0)

            # 3. Invalid optional thresholds MUST be rejected
            for bad_patch in (
                {"min_score_chars": 0},
                {"short_min_hits": 0},
                {"short_min_hits": 1.5},
                {"attention_density_per_1k": True},
                {"rework_density_per_1k": float("nan")},
                {"attention_density_per_1k": 5.0, "rework_density_per_1k": 2.0},
            ):
                bad_p = Path(td) / "bad.json"
                bc = json.loads(json.dumps(base_cfg))
                bc["thresholds"].update(bad_patch)
                bad_p.write_text(json.dumps(bc), encoding="utf-8")
                with self.assertRaises(config_loader.ConfigValidationError, msg=f"Should reject {bad_patch}"):
                    config_loader.load_lint_config(str(bad_p))

        # 4. Negative --max-hits must exit 2
        r_neg = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--text", "测试", "--max-hits", "-1"],
            cwd=str(ROOT), capture_output=True, text=True,
        )
        self.assertEqual(r_neg.returncode, 2)

if __name__ == "__main__":
    unittest.main()
