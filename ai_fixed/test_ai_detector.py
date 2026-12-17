#!/usr/bin/env python3
"""Tests for WRITSEAL v2.16.0 Supercharged AI Detection Stack (`writseal detect`, 19-feat L1.5 v2.0, L2 calibration, MCP 7th tool)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import ai_detector, flat_sketch_classifier, local_ml_perplexity, mcp_server, pipeline

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSuperchargedAiDetector(unittest.TestCase):
    def test_01_layer15_v2_19_features_and_modern_human_guard(self):
        mdl = flat_sketch_classifier.load_model()
        self.assertEqual(len(mdl["feature_names"]), 19)
        self.assertIn("zlib_compress_ratio", mdl["feature_names"])
        self.assertIn("concrete_texture_density", mdl["feature_names"])

        # Modern minimalist / objective / wuxia human samples must NOT trigger false-positive explosion
        guard_dirs = [
            REPO_ROOT / "blindtest" / "guard_v800" / "objective_scene",
            REPO_ROOT / "blindtest" / "guard_v800" / "wuxia",
            REPO_ROOT / "blindtest" / "guard_webnovel",
        ]
        total, fp = 0, 0
        for gd in guard_dirs:
            if not gd.is_dir():
                continue
            for p in sorted(gd.glob("*.txt")):
                total += 1
                res = flat_sketch_classifier.score_flat_sketch(p.read_text(encoding="utf-8"))
                if res["triggered"]:
                    fp += 1
        self.assertGreaterEqual(total, 20)
        self.assertLessEqual(fp / float(total), 0.05, f"Modern human guard FPR too high: {fp}/{total}")

    def test_02_paragraph_hotspot_localization(self):
        human_para = (
            "铁剑出鞘半寸，寒光映在青砖地上。沈三爷左手扣住茶碗边缘，右手食指在桌面轻轻一敲，门外瓦片上的脚步声便停了。"
            "三息之后，屋檐落下一枚铜钱，不偏不倚嵌进门槛木缝里，尾部仍在微微震颤。沈三爷没抬头，只将碗盖在茶沫上轻轻一撇，热气顺着指缝散开，院墙外的风穿过槐树梢带起几片打卷的叶子。"
        )
        ai_para = (
            "暴雨倾盆而下，整座百年旧宅笼罩在诡异而沉重的阴影之中，空气仿佛在这一刻凝固了。"
            "侦探深吸一口气，眉头紧锁，眼底闪过一丝不易察觉的锋芒，心中涌起一股难以言说的不安与震动。"
            "这一刻，他仿佛听见了命运无声的叹息，嘴角微微勾起一抹复杂的弧度。"
        )
        mixed = human_para + "\n\n" + ai_para
        hotspots = flat_sketch_classifier.scan_paragraph_hotspots(mixed)
        self.assertGreaterEqual(len(hotspots), 1)
        self.assertEqual(hotspots[0]["paragraph_index"], 2)
        self.assertTrue(hotspots[0]["triggered"])

    def test_03_local_ml_threshold_auto_calibrator(self):
        human_obs = [(28.5, 0.55), (24.0, 0.48), (19.5, 0.52), (31.0, 0.61), (22.0, 0.44)] * 10
        ai_obs = [(7.2, 0.18), (9.5, 0.24), (11.0, 0.29), (8.4, 0.21), (13.5, 0.31)] * 6
        cal = local_ml_perplexity.calibrate_local_ml_thresholds(human_obs, ai_obs, max_fpr=0.02, model_name="qwen2.5:7b")
        self.assertLessEqual(cal["fpr"], 0.02)
        self.assertGreaterEqual(cal["recall"], 0.90)
        self.assertGreaterEqual(cal["f1"], 0.90)

        # Verify calibration overrides default thresholds in compute_perplexity_metrics
        toks = ["她", "缓", "缓", "走", "来", "。"] * 4
        # mean_nll = 2.65 -> ppl ~ 14.15 (above default 12.0, below calibrated threshold if >= 14.0)
        lps = [-2.65] * 24
        res_default = local_ml_perplexity.compute_perplexity_metrics(toks, lps)
        self.assertFalse(res_default["triggered"])
        res_cal = local_ml_perplexity.compute_perplexity_metrics(
            toks, lps, calibration={"ppl_threshold": 15.0, "burstiness_cv_threshold": 0.40}
        )
        self.assertTrue(res_cal["triggered"])

    def test_04_unified_detect_cli_replay_and_symlink_guard(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sample = root / "draft.txt"
            sample.write_text(
                "周二早晨七点四十分，陈宇走出小区南门去赶二号线地铁。站台上的乘客排成了两列，列车进站时发出一阵平稳的制动声。"
                "他在车厢中部找到一个扶手站稳，拿出手机浏览了当天的新闻摘要。八点十五分，他在科技园站下车，顺着地下通道走到写字楼大厅刷卡进闸。"
                "电梯在十二层停下，他回到工位放下背包，去茶水间接了一杯温水，打开电脑准备参加九点的周例会。",
                encoding="utf-8",
            )
            lp_file = root / "lp.json"
            lp_file.write_text(
                json.dumps({"model": "qwen2.5:7b", "tokens": ["她", "说", "。", "他", "看", "。"] * 4, "token_logprobs": [-0.3] * 24}, ensure_ascii=False),
                encoding="utf-8",
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["detect", "--file", str(sample), "--logprobs-json", str(lp_file), "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["verdict"], "high_ai_risk")
            self.assertIn("layer2_local_ml", data["active_layers"])
            self.assertGreaterEqual(data["ai_risk_score"], 0.60)

            # Symlink `--file` must be rejected with exit code 2
            sym = root / "sym.txt"
            try:
                sym.symlink_to(sample)
            except OSError:
                pass
            else:
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc_sym = pipeline.main(["detect", "--file", str(sym)])
                self.assertEqual(rc_sym, 2)

    def test_05_mcp_7th_tool_writseal_detect(self):
        list_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertEqual(len(names), 7)
        self.assertIn("writseal_detect", names)

        call_resp = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "writseal_detect",
                "arguments": {
                    "text": "暴雨倾盆而下，空气仿佛在这一刻凝固了。他深吸一口气，眼底闪过一丝不易察觉的锋芒，心中涌起一股难以言说的不安。" * 2
                },
            },
        })
        self.assertFalse(call_resp["result"]["isError"])
        sc = call_resp["result"]["structuredContent"]
        self.assertEqual(sc["verdict"], "high_ai_risk")
        self.assertGreaterEqual(sc["ai_risk_score"], 0.70)


    def test_06_fuse_layers_respects_retrained_high_l15_threshold(self):
        res = ai_detector._fuse_layers(
            l1_score=0.05, l1_review=False,
            l15_prob=0.70, l15_triggered=False,
            l2_score=None, l2_triggered=False,
            l15_threshold=0.75, l15_elevated=0.57,
        )
        self.assertNotEqual(res["verdict"], "high_ai_risk")
        self.assertEqual(res["verdict"], "advisory_watch")

if __name__ == "__main__":
    unittest.main()
