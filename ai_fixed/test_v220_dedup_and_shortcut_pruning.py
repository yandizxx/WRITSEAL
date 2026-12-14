#!/usr/bin/env python3
"""Unit tests for WRITSEAL v2.20.0 Direction 1:
Cross-split SHA-256 deduplication, domain-invariant shortcut pruning,
and v3.1 model + source-bias audit verification.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from ai_fixed import flat_sketch_classifier as fsc
from benchmarks import train_public_l15 as tpl

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestV220DedupAndShortcutPruning(unittest.TestCase):
    def test_01_cross_and_intra_split_deduplication(self) -> None:
        a = "这是一段用于测试跨切分与切分内精确去重逻辑的中文文本样本，长度超过八十字以确保归一化哈希稳定有效。" * 2
        b = "另一段完全不同的中文叙事段落，用于验证正常样本不会被误删，且返回统计计数准确无误。" * 2
        excl = {tpl._norm_hash(a)}
        rows = [(a, 1, "s1"), (b, 0, "s2"), (b, 0, "s2")]
        clean, seen, stats = tpl.deduplicate_rows(rows, excl)
        self.assertEqual(len(clean), 1)
        self.assertEqual(len(seen), 1)
        self.assertEqual(stats["dropped_cross_split_overlap"], 1)
        self.assertEqual(stats["dropped_intra_split_duplicate"], 1)
        self.assertEqual(stats["kept_rows"], 1)

    def test_02_domain_invariant_vocab_prunes_single_source_shortcuts(self) -> None:
        rows = []
        # 20 samples from s_pos_a with shortcut "捷径" + shared AI cue "旨在"
        for i in range(30):
            rows.append((f"这是第{i}条模型样本，包含专属捷径词且旨在说明问题。" + "内容" * 20, 1, "src_ai_a"))
        # 20 samples from s_pos_b with shared AI cue "旨在" (no "捷径")
        for i in range(30):
            rows.append((f"这是第{i}条另一模型样本，同样旨在阐述核心观点。" + "阐述" * 20, 1, "src_ai_b"))
        # 40 negative samples from two human sources without either cue
        for i in range(30):
            rows.append((f"今天巷口卖豆浆的老周起得很早，炉子刚生起来。" + "日常" * 20, 0, "src_hum_a"))
            rows.append((f"雨点敲在铁皮屋檐上，院子里的青砖很快湿透了。" + "描写" * 20, 0, "src_hum_b"))

        vocab, stats = tpl.select_domain_invariant_vocab(
            rows,
            top_k=500,
            max_norm_conc=0.70,
            max_raw_conc=0.80,
            min_sources=2,
            enable_pruning=True,
        )
        self.assertTrue(stats["enabled"])
        self.assertGreater(stats["pruned_pos_shortcuts"], 0)
        self.assertNotIn("捷径", vocab)
        self.assertIn("旨在", vocab)

    def test_03_bundled_v31_model_metadata_and_zero_overlap(self) -> None:
        mdl = fsc.load_model()
        self.assertTrue(str(mdl.get("status", "")).startswith("public_multi_model_trained_v3_"))
        self.assertEqual((mdl.get("ngram_model") or {}).get("stylo_blend"), 0.0)
        tc = mdl.get("training_corpus") or {}
        self.assertEqual(tc.get("blindtest_overlap_rows"), 0)
        self.assertEqual(tc.get("exact_train_test_overlap"), 0)
        pruning = tc.get("domain_invariant_pruning") or {}
        self.assertTrue(pruning.get("enabled"))
        self.assertGreater(pruning.get("pruned_total_shortcuts", 0), 1000)

    def test_04_saved_v220_source_bias_audit_improvements(self) -> None:
        audit_path = REPO_ROOT / "benchmarks" / "source_bias_audit_v220.json"
        self.assertTrue(audit_path.is_file(), "source_bias_audit_v220.json must exist")
        data = json.loads(audit_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("audit_version"), "2.20.0")
        dup = data.get("train_test_duplication_audit") or {}
        self.assertEqual(dup.get("exact_sha256_train_test_overlap"), 0)
        self.assertEqual(dup.get("near_dup_matches"), 0)
        sc = data.get("shortcut_vocabulary_audit") or {}
        self.assertLessEqual(sc.get("single_source_shortcut_count", 999), 5)
        ds = data.get("domain_shift_evaluation") or {}
        self.assertIn("lomo_unseen_model_families", ds)
        self.assertIn("loso_unseen_human_genres", ds)


if __name__ == "__main__":
    unittest.main()
