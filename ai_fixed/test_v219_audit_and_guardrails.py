#!/usr/bin/env python3
"""Unit tests for WRITSEAL v2.19.0 P0–P4 upgrades:
- P0: Layer 1.5 v3.0 architecture transparency & doc-metadata alignment
- P1: 4-model ablation metrics & val-only FPR-constrained thresholding
- P2: Literary blindtest v2 (12 categories, >=200 cases, near-dup, seal, dual-blind & Cohen's Kappa)
- P3: Source-bias Cramér's V / NMI, shortcut vocabulary & near-duplicate audit
- P4: Mandatory 4-point interpretation guardrails & structured explainable evidence
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import ai_detector, flat_sketch_classifier as fsc
from benchmarks import audit_source_bias as asb
from benchmarks import literary_blindtest_v2 as lbv2
from benchmarks import run_ablation_v219 as abl

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestV219AuditAndGuardrails(unittest.TestCase):
    def test_01_p0_architecture_transparency_and_doc_alignment(self):
        mdl = fsc.load_model()
        sample = (
            "综上所述，本研究旨在从社会学与伦理视角出发，系统性地探讨人工智能与算法推荐在数字时代带来的结构性影响。"
            "如果您希望进一步润色这段文字，使其表达更流畅自然，可以参考以下几个关键维度的优化建议，以帮助您更好地提升整体内容质量。"
        )
        res = fsc.score_flat_sketch(sample, model=mdl)
        arch = res.get("scoring_architecture") or {}
        self.assertFalse(arch.get("stylo_19_included_in_probability"))
        self.assertEqual(arch.get("stylo_19_role"), "diagnostic_and_explanation_only")

        # Pure 19-feature model (no ngram_model) must report stylo_19_included_in_probability=True
        v2_mdl = {k: v for k, v in mdl.items() if k != "ngram_model"}
        res_v2 = fsc.score_flat_sketch(sample, model=v2_mdl)
        self.assertTrue(res_v2["scoring_architecture"]["stylo_19_included_in_probability"])

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("严禁将公开数据集表现包装为中文小说检测准确率", readme)
        self.assertIn("stylo_blend=0.0", readme)

    def test_02_p1_ablation_helpers_and_saved_report(self):
        scores = [(0.92, 1), (0.85, 1), (0.70, 1), (0.88, 0), (0.40, 0), (0.20, 0), (0.10, 0)]
        thr, m = abl.select_threshold_on_val(scores, max_val_fpr=0.05)
        self.assertLessEqual(m["fpr"], 0.05)
        self.assertGreaterEqual(thr, 0.90)

        rep_path = REPO_ROOT / "benchmarks" / "ablation_v219_report.json"
        self.assertTrue(rep_path.is_file())
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        self.assertFalse(rep["protocol"]["threshold_tuned_on_test"])
        for key in (
            "A_char_ngram_only",
            "B_stylo_19_only",
            "C_ngram_plus_stylo_19",
            "D_ngram_stylo_19_plus_literary_rules",
        ):
            self.assertIn(key, rep["models"])
            self.assertIn("public_test_by_length", rep["models"][key])
            self.assertIn("sealed_blindtest", rep["models"][key])

    def test_03_p2_literary_blindtest_protocol_near_dup_and_kappa(self):
        man_path = REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"
        self.assertTrue(man_path.is_file())
        man = json.loads(man_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(man["total_cases"], 200)
        self.assertEqual(len(man["category_coverage"]), 12)
        self.assertEqual(man["human_verified"], 0)
        self.assertEqual(man["seal_sha256"], lbv2.compute_seal_sha256(man["cases"]))

        # Near-duplicate detection catches both exact and shingle overlap
        base = "老街尽头的铁匠铺在雨夜里亮着一盏暗黄的煤油灯，铁砧上落满细碎的炭灰与铁屑。" * 3
        near = base[:90] + "门外石阶湿滑，风卷着冷雨拍打木门。"
        dups = lbv2.detect_near_duplicates(
            [{"case_id": "c1", "text": base}, {"case_id": "c2", "text": base}, {"case_id": "c3", "text": near}],
            jaccard_threshold=0.25,
        )
        types = {d["type"] for d in dups}
        self.assertIn("exact_sha256", types)
        self.assertIn("near_duplicate_shingle", types)

        # Dual-blind packet stripping & Cohen's Kappa + 3rd-party arbitration
        with tempfile.TemporaryDirectory() as td:
            pa, pb = lbv2.dispatch_dual_blind_packets(man, Path(td))
            first = json.loads(pa.read_text(encoding="utf-8").splitlines()[0])
            self.assertTrue(first["category_blinded"])
            self.assertNotIn("origin", first)
            ids_a = {json.loads(x)["case_id"] for x in pa.read_text(encoding="utf-8").splitlines() if x.strip()}
            ids_b = {json.loads(x)["case_id"] for x in pb.read_text(encoding="utf-8").splitlines() if x.strip()}
            self.assertEqual(ids_a, ids_b)

        ann_a = {"1": "ai", "2": "human", "3": "ai", "4": "human", "5": "ai"}
        ann_b = {"1": "ai", "2": "human", "3": "human", "4": "human", "5": "ai"}
        adj = lbv2.adjudicate_annotations(ann_a, ann_b, arb_c={"3": "ai"})
        self.assertEqual(adj["cohens_kappa"]["disagreements"], 1)
        self.assertAlmostEqual(adj["cohens_kappa"]["kappa"], 0.6154, places=3)
        self.assertEqual(adj["pending_arbitration_count"], 0)
        self.assertEqual(adj["resolved_labels"]["3"], "ai")

    def test_04_p3_source_bias_cramers_v_and_saved_audit(self):
        pure = [("src_ai", 1)] * 50 + [("src_hum", 0)] * 50
        self.assertEqual(asb.cramers_v_and_nmi(pure)["cramers_v"], 1.0)
        indep = [("s1", 1)] * 25 + [("s1", 0)] * 25 + [("s2", 1)] * 25 + [("s2", 0)] * 25
        self.assertEqual(asb.cramers_v_and_nmi(indep)["cramers_v"], 0.0)

        audit_path = REPO_ROOT / "benchmarks" / "source_bias_audit_v219.json"
        self.assertTrue(audit_path.is_file())
        aud = json.loads(audit_path.read_text(encoding="utf-8"))
        self.assertEqual(aud["source_label_correlation_train"]["cramers_v"], 1.0)
        self.assertIn("lomo_unseen_model_families", aud["domain_shift_evaluation"])
        self.assertIn("loso_unseen_human_genres", aud["domain_shift_evaluation"])

    def test_05_p4_interpretation_guardrails_and_explainable_evidence(self):
        text = (
            "综上所述，本研究旨在探讨算法推荐在数字时代的结构性影响。"
            "如果您希望进一步润色这段文字，可以参考以下几个维度的优化建议，以帮助您更好地提升表达流畅度。"
        )
        res = ai_detector.detect_ai_prose(text)
        gr = res.get("interpretation_guardrails") or {}
        for key in (
            "risk_score_not_ai_probability",
            "statistical_features_not_literary_quality",
            "high_risk_not_proof_of_ai_use",
            "low_risk_not_proof_of_human_authorship",
        ):
            self.assertIn(key, gr)
            self.assertTrue(gr[key])
        ev = res.get("explainable_evidence") or {}
        self.assertIn("layer1_5_top_ai_ngrams", ev)
        self.assertIn("layer1_5_top_stylo_drivers", ev)
        self.assertIn("layer1_5_scoring_architecture", ev)
        rendered = ai_detector._format_detect_text(res)
        self.assertIn("风险分数≠AI生成概率", rendered)
        self.assertIn("低风险≠人工创作证明", rendered)


if __name__ == "__main__":
    unittest.main()
