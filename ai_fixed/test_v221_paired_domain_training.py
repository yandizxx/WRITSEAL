"""Unit tests for WRITSEAL v2.21.0 same-domain paired literary/multi-domain training & Cramér's V reduction."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import flat_sketch_classifier as fsc
from benchmarks import audit_source_bias as asb
from benchmarks import train_public_l15 as tpl


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestV221PairedDomainTraining(unittest.TestCase):
    def test_01_paired_loader_enforces_pair_level_split_and_shared_source(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "paired.jsonl"
            lines = []
            tags = "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉"
            for i, tag in enumerate(tags):
                h_txt = f"第{tag}章，青石巷口雨落不止，旧茶馆门前灯笼摇晃，掌柜低头算账，门外脚步声渐远，夜色沉沉压在瓦檐之上。" * 3
                a_txt = f"第{tag}章，暮色温柔地笼罩着古老的街巷，宛如一幅静谧而深沉的画卷，微风轻拂，令人不禁陷入无尽的思绪之中。" * 3
                lines.append(json.dumps({
                    "human_written_text": h_txt,
                    "llm_generated_text": a_txt,
                    "domain": "Novel",
                    "model": "deepseek-v3",
                    "split": "train" if i < 16 else "test",
                }, ensure_ascii=False))
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")

            p_tr, p_val, p_te = tpl.load_paired_detectrlx_splits(p, set(), val_ratio=0.25, seed=42)
            # 16 train pairs -> 4 val pairs (8 rows) + 12 train pairs (24 rows); 4 test pairs (8 rows)
            self.assertEqual(len(p_val), 8)
            self.assertEqual(len(p_tr), 24)
            self.assertEqual(len(p_te), 8)
            # Every train/val row shares exact same domain source tag -> Cramér's V == 0.0
            self.assertEqual({s for _, _, s in p_tr}, {"paired_detectrlx_Novel"})
            corr = asb.cramers_v_and_nmi([(s, l) for _, l, s in p_tr])
            self.assertEqual(corr["cramers_v"], 0.0)
            self.assertEqual(corr["nmi"], 0.0)
            # Zero hash overlap between train and val
            tr_h = {tpl._norm_hash(t) for t, _, _ in p_tr}
            val_h = {tpl._norm_hash(t) for t, _, _ in p_val}
            self.assertEqual(len(tr_h & val_h), 0)

    def test_02_bundled_v32_model_metadata_and_paired_eval(self) -> None:
        mdl = fsc.load_model()
        self.assertEqual(mdl.get("model_version"), "2.21.0")
        self.assertEqual(mdl.get("status"), "public_multi_model_trained_v3_2")
        tc = mdl.get("training_corpus") or {}
        self.assertEqual(tc.get("blindtest_overlap_rows"), 0)
        self.assertEqual(tc.get("exact_train_test_overlap"), 0)
        self.assertGreaterEqual(tc.get("paired_same_domain_train_rows", 0), 10000)
        src_names = {s.get("name") for s in tc.get("sources") or []}
        self.assertIn("WUJUNCHAO/DetectRL-X", src_names)
        zte = mdl.get("zero_touch_evaluation") or {}
        paired_eval = zte.get("paired_detectrlx_test") or {}
        self.assertIn("Novel", paired_eval.get("per_domain") or {})
        self.assertLessEqual((paired_eval.get("overall") or {}).get("fpr", 1.0), 0.015)

    def test_03_v221_source_bias_audit_breaks_cramers_v_confounding(self) -> None:
        audit_path = REPO_ROOT / "benchmarks" / "source_bias_audit_v221.json"
        self.assertTrue(audit_path.is_file(), "source_bias_audit_v221.json must exist")
        rep = json.loads(audit_path.read_text(encoding="utf-8"))
        self.assertEqual(rep.get("audit_version"), "2.21.0")
        self.assertLess(rep["source_label_correlation_train"]["cramers_v"], 0.85)
        self.assertLessEqual(rep["source_label_correlation_paired_subset"]["cramers_v"], 0.05)
        self.assertEqual(rep["train_test_duplication_audit"]["exact_sha256_train_test_overlap"], 0)
        thuc_fpr = rep["domain_shift_evaluation"]["loso_unseen_human_genres"]["unseen_genre_thucnews"]["unseen_fpr"]
        self.assertLess(thuc_fpr, 0.03)


if __name__ == "__main__":
    unittest.main()
