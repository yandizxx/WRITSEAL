#!/usr/bin/env python3
"""Unit & empirical regression tests for Layer 1.5 Explainable Statistical Flat-Sketch Classifier."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from ai_fixed import flat_sketch_classifier as fsc
from ai_fixed import pipeline

ROOT = Path(__file__).resolve().parent.parent


class TestFlatSketchClassifier(unittest.TestCase):
    def test_01_short_text_guard_never_fires(self):
        for sample in ("", "雨停了。", "他推开门，院子里全是雪。"):
            res = fsc.score_flat_sketch(sample)
            self.assertTrue(res["advisory_only"])
            self.assertEqual(res["band"], "insufficient_length")
            self.assertIsNone(res["probability"])
            self.assertFalse(res["triggered"])

    def test_02_explainable_feature_contributions_and_schema(self):
        text = (
            "早上七点，他走出公寓门，走向地铁站。虽然天气有些阴沉，但是街道依然显得很安静。"
            "因此他加快了脚步，同时思考着今天的工作安排。此外，他还顺路买了一杯热咖啡，或许这样能让自己更清醒一些。"
            "走进写字楼后，他打开电脑，开始整理昨天的会议纪要。不仅如此，他还回复了几封重要的邮件，显然今天依然是忙碌的一天。"
            "总之，这种按部就班的节奏让他感到一种莫名的安心，似乎一切都在掌控之中。"
        )
        res = fsc.score_flat_sketch(text)
        self.assertEqual(res["schema_version"], "2.0")
        self.assertTrue(res["advisory_only"])
        self.assertIsNotNone(res["probability"])
        self.assertEqual(len(res["feature_contributions"]), len(fsc.FEATURE_NAMES))
        # Verify contributions are sorted by |contribution| descending and contain Chinese labels
        abs_vals = [abs(c["contribution"]) for c in res["feature_contributions"]]
        self.assertEqual(abs_vals, sorted(abs_vals, reverse=True))
        self.assertTrue(all(c["label_zh"] for c in res["feature_contributions"]))
        self.assertIn("Layer 1.5", res["top_drivers_zh"])

    def test_03_in_repo_literary_human_low_fp_and_ai_lift(self):
        ai_files = sorted((ROOT / "blindtest" / "ai").glob("*.txt"))
        hum_files = sorted((ROOT / "blindtest" / "human").glob("*.txt"))
        self.assertEqual(len(ai_files), 25)
        self.assertEqual(len(hum_files), 25)

        ai_hits = sum(1 for p in ai_files if fsc.score_flat_sketch(p.read_text(encoding="utf-8"))["triggered"])
        hum_fp = sum(1 for p in hum_files if fsc.score_flat_sketch(p.read_text(encoding="utf-8"))["triggered"])
        # v2.18.0 Layer 1.5 v3.0 is strictly zero-leakage (trained ONLY on public-web multi-model corpora,
        # NEVER on blindtest/). Enforce 0/25 literary human FP and honest out-of-domain AI recall floor.
        # v3.3 pure paired training prioritizes 0.00% human FPR (threshold=0.94); verify zero human FP and positive AI lift
        self.assertGreater(ai_hits, hum_fp, f"Expected positive AI lift over human FP, got ai={ai_hits}, hum={hum_fp}")
        self.assertEqual(hum_fp, 0, f"Expected 0/25 FP on blindtest/human literary samples, got {hum_fp}")

    def test_06_v3_public_multi_model_ngram_metadata_and_cues(self):
        mdl = fsc.load_model()
        self.assertTrue(str(mdl.get("status", "")).startswith("public_multi_model_trained_v3"))
        tc = mdl.get("training_corpus") or {}
        self.assertGreaterEqual(tc.get("total_train_cjk_chars", 0), 15_000_000)
        self.assertEqual(tc.get("blindtest_overlap_rows"), 0)
        self.assertIn("ngram_model", mdl)
        sample_ai = (
            "综上所述，本研究旨在从社会学与伦理视角出发，系统性地探讨人工智能与算法推荐在数字时代带来的结构性影响。"
            "如果您希望进一步润色这段文字，使其表达更流畅自然，可以参考以下几个关键维度的优化建议，以帮助您更好地提升整体内容质量。"
        )
        res = fsc.score_flat_sketch(sample_ai, model=mdl)
        self.assertGreaterEqual(res["probability"], mdl["elevated_threshold"])
        self.assertGreaterEqual(len(res.get("top_ai_ngrams") or []), 2)

    def test_04_fit_logistic_model_deterministic_reproducibility(self):
        samples = [
            ({f: 0.2 for f in fsc.FEATURE_NAMES}, 1),
            ({f: 0.3 for f in fsc.FEATURE_NAMES}, 1),
            ({f: 0.8 for f in fsc.FEATURE_NAMES}, 0),
            ({f: 0.9 for f in fsc.FEATURE_NAMES}, 0),
        ]
        m1 = fsc.fit_logistic_model(samples, epochs=100)
        m2 = fsc.fit_logistic_model(samples, epochs=100)
        self.assertEqual(m1["weights"], m2["weights"])
        self.assertEqual(m1["bias"], m2["bias"])

    def test_05_pipeline_integration_and_cli_text_render(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = Path(td) / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text(
                (ROOT / "blindtest" / "ai" / "a11_sketch_commute.txt").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            rep = pipeline.run_pipeline_check(str(ch_dir))
            self.assertEqual(rep["schema_version"], "3.5")
            self.assertIn("flat_sketch_v15", rep)
            self.assertTrue(rep["flat_sketch_v15"]["advisory_only"])
            self.assertIn("flat_sketch_v15_flagged_count", rep["summary"])

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["check", "--dir", str(ch_dir)])
            self.assertEqual(rc, 0)
            self.assertIn("Layer 1.5 统计白描", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
