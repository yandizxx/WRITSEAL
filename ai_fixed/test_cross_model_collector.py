#!/usr/bin/env python3
"""Tests for WRITSEAL v3.0.0 Cross-Model AI Collection, Audit & Leak-Free LOMO Kit."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "benchmarks" / "semantic_v2"))

import cross_model_collector as cmc  # type: ignore


class TestCrossModelCollector(unittest.TestCase):
    def test_01_init_collection_kit_creates_5_models_and_20_prompts(self):
        with tempfile.TemporaryDirectory() as td:
            res = cmc.init_collection_kit(td)
            self.assertEqual(res["prompt_count"], 20)
            self.assertEqual(len(res["models"]), 5)
            for m in cmc.TARGET_MODELS:
                self.assertTrue((Path(td) / "samples" / m).is_dir())
            guide = (Path(td) / "COLLECTION_GUIDE.md").read_text(encoding="utf-8")
            self.assertIn("TEST-ONLY", guide)
            lines = (Path(td) / "prompts.jsonl").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 20)

    def test_02_audit_pool_dedup_contamination_and_per_model_recall(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            s_dir = root / "samples"
            (s_dir / "gpt-4o").mkdir(parents=True)
            (s_dir / "claude-3.7-sonnet").mkdir(parents=True)

            ai_a = (
                "暴雨倾盆而下，整座百年旧宅笼罩在诡异而沉重的阴影之中，空气仿佛在这一刻凝固了。"
                "侦探深吸一口气，眉头紧锁，眼底闪过一丝不易察觉的锋芒，心中涌起一股难以言说的不安与震动。"
            ) * 3
            ai_b = (
                "周二早晨七点四十分，陈宇走出小区南门去赶二号线地铁。站台上的乘客排成了两列，列车进站时发出一阵平稳的制动声。"
                "八点十五分，他在科技园站下车，顺着地下通道走到写字楼大厅刷卡进闸，打开电脑准备参加九点的周例会。"
            ) * 3
            (s_dir / "gpt-4o" / "p01_urban_suspense_standard_raw.txt").write_text(ai_a, encoding="utf-8")
            (s_dir / "gpt-4o" / "p02_urban_suspense_dup.txt").write_text(ai_a, encoding="utf-8")
            (s_dir / "gpt-4o" / "p03_urban_suspense_short.txt").write_text("太短了。", encoding="utf-8")
            (s_dir / "claude-3.7-sonnet" / "p04_urban_suspense_flat.txt").write_text(ai_b, encoding="utf-8")

            h_dir = root / "human"
            h_dir.mkdir()
            hu_txt = "铁剑出鞘半寸，寒光映在青砖地上。沈三爷左手扣住茶碗边缘，门外瓦片上的脚步声便停了。" * 6
            (h_dir / "h1.txt").write_text(hu_txt, encoding="utf-8")
            (s_dir / "claude-3.7-sonnet" / "p05_contam.txt").write_text(hu_txt, encoding="utf-8")

            rep = cmc.audit_cross_model_pool(str(s_dir), human_dir=str(h_dir))
            self.assertEqual(rep["valid_ai_samples"], 2)
            self.assertEqual(len(rep["duplicates"]), 1)
            self.assertEqual(len(rep["contaminated"]), 1)
            self.assertEqual(len(rep["too_short"]), 1)
            self.assertFalse(rep["quota_ready"])
            self.assertEqual(rep["by_source_model"]["gpt-4o"]["current_recall"], 1.0)

    def test_03_retrain_layer15_nested_group_cv_and_lomo_recall_plus_fpr(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            s_dir = root / "samples"
            for m in ("gpt-4o", "deepseek-r1"):
                (s_dir / m).mkdir(parents=True)
            ai_files = sorted((REPO_ROOT / "blindtest" / "ai").glob("*.txt"))
            for idx, af in enumerate(ai_files):
                target_m = "gpt-4o" if idx % 2 == 0 else "deepseek-r1"
                txt = af.read_text(encoding="utf-8")
                (s_dir / target_m / f"p{idx + 1:02d}_{af.name}").write_text(txt + "\n" + txt, encoding="utf-8")

            out_mdl = root / "retrained_l15.json"
            res = cmc.retrain_layer15_cross_model(
                str(s_dir), str(REPO_ROOT / "blindtest"), str(out_mdl), max_fpr=0.05, min_chars=120
            )
            self.assertTrue(out_mdl.is_file())
            self.assertIn("gpt-4o", res["lomo_unseen_model_audit"])
            self.assertIn("deepseek-r1", res["lomo_unseen_model_audit"])
            for m_audit in res["lomo_unseen_model_audit"].values():
                self.assertIn("recall", m_audit)
                self.assertIn("human_fpr", m_audit)
                self.assertIn("median_threshold", m_audit)

    def test_04_ingest_cross_model_blind_preserves_genre_splits_and_strips_model(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            g_dir = root / "samples" / "gpt-4o"
            m_dir = root / "samples" / "gemini-2.5-pro"
            g_dir.mkdir(parents=True)
            m_dir.mkdir(parents=True)
            (g_dir / "p05_xianxia_a.txt").write_text("青云峰外雾气沉沉，弟子拔剑入阵，石碑上的符纹微微亮起。" * 10, encoding="utf-8")
            (g_dir / "p06_xianxia_b.txt").write_text("长老袖袍一挥，寒铁阵盘裂开细缝，山谷深处传来低沉钟声。" * 10, encoding="utf-8")
            (m_dir / "p13_scifi_cyber_a.txt").write_text("霓虹雨落在旧港区铁架上，陈默接通神经插槽，终端跳出加密日志。" * 10, encoding="utf-8")
            (m_dir / "p14_scifi_cyber_b.txt").write_text("次日凌晨，林霜带着冷存储芯片穿过地下通道，巡逻无人机从头顶掠过。" * 10, encoding="utf-8")

            out_dir = root / "dispatch"
            res = cmc.ingest_cross_model_blind(str(root / "samples"), str(out_dir))
            self.assertEqual(res["split_counts"]["dev_set"], 1)
            self.assertEqual(res["split_counts"]["sealed_holdout"], 1)
            self.assertEqual(res["genre_counts"]["xianxia"], 1)
            self.assertEqual(res["genre_counts"]["scifi_cyber"], 1)
            pkt = (Path(res["blind_packets_dir"]) / "packet_annotator_a.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("gemini-2.5-pro", pkt)
            self.assertNotIn("gpt-4o", pkt)
            self.assertNotIn("source_model", pkt)


    def test_05_retrain_check_gate_does_not_overwrite_model_on_failure(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            s_dir = root / "samples" / "gpt-4o"
            s_dir.mkdir(parents=True)
            ai_files = sorted((REPO_ROOT / "blindtest" / "ai").glob("*.txt"))[:8]
            for idx, af in enumerate(ai_files):
                txt = af.read_text(encoding="utf-8")
                (s_dir / f"p{idx + 1:02d}_{af.name}").write_text(txt + "\n" + txt, encoding="utf-8")
            out_mdl = root / "prod_model.json"
            out_mdl.write_text('{"sentinel": true}\n', encoding="utf-8")
            res = cmc.retrain_layer15_cross_model(
                str(root / "samples"), str(REPO_ROOT / "blindtest"), str(out_mdl),
                max_fpr=0.03, min_chars=120, min_recall=0.99, check_gate=True
            )
            self.assertFalse(res["gate_passed"])
            self.assertFalse(res["wrote_model"])
            self.assertEqual(out_mdl.read_text(encoding="utf-8"), '{"sentinel": true}\n')

if __name__ == "__main__":
    unittest.main()
