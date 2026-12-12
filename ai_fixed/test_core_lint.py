import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ai_fixed"))

import sepia_lint
import outline_recommender


class TestCoreLintAndRemindOnly(unittest.TestCase):
    def test_01_default_remind_only_vs_strict_exit_codes(self):
        slop_short = "她眼底闪过一丝悲伤，空气仿佛凝固了，心中涌起一股莫名的情绪，终于明白这就是人生的意义。"
        slop_long = (slop_short + "他站在窗边看着远处的路灯，心里想了很多过去的事情。") * 4
        clean_long = ("窗外下雨。他把烟摁灭在瓷盘边，站起来关掉台灯，拎起门口的雨伞推门下楼。巷口早点铺刚支起蒸笼，白气顺着屋檐散开。") * 4

        # scan --strict blocks any hit regardless of length
        r_scan_def = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "scan", "--text", slop_short], capture_output=True, text=True)
        r_scan_strict = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "scan", "--text", slop_short, "--strict"], capture_output=True, text=True)
        self.assertEqual(r_scan_def.returncode, 0)
        self.assertEqual(r_scan_strict.returncode, 1)

        # D1=Option B: <200 chars with 1 hit -> 暂不判分 (exit 0); >=2 hits -> 建议人工复核 (exit 1), both without 0-100 score
        short_one_hit = "雨停了，他心里有些难过，便把窗户关上。"
        r_short_1 = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "score", "--text", short_one_hit, "--strict"], capture_output=True, text=True)
        self.assertEqual(r_short_1.returncode, 0, r_short_1.stdout)
        self.assertIn("暂不判分", r_short_1.stdout)
        self.assertIn("参考分: 不适用", r_short_1.stdout)

        r_short_multi = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "score", "--text", slop_short, "--strict"], capture_output=True, text=True)
        self.assertEqual(r_short_multi.returncode, 1, r_short_multi.stdout)
        self.assertIn("建议人工复核", r_short_multi.stdout)
        self.assertIn("参考分: 不适用", r_short_multi.stdout)
        self.assertIn("L1:C", r_short_multi.stdout)

        # score >=200 chars: remind-only exits 0; --strict exits 1 on review_recommended, 0 on clean
        r_def = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "score", "--text", slop_long], capture_output=True, text=True)
        r_strict_slop = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "score", "--text", slop_long, "--strict"], capture_output=True, text=True)
        r_strict_clean = subprocess.run([sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), "score", "--text", clean_long, "--strict"], capture_output=True, text=True)
        self.assertEqual(r_def.returncode, 0)
        self.assertEqual(r_strict_slop.returncode, 1)
        self.assertIn("建议人工复核", r_strict_slop.stdout)
        self.assertEqual(r_strict_clean.returncode, 0)
        self.assertIn("未见明显套话", r_strict_clean.stdout)

    def test_02_six_sentence_structure_features_and_clean_guard(self):
        tp_cases = [
            ("不是…而是嵌套", "他不是不想解释，而是觉得解释无用，更是怕彼此难堪。"),
            ("空洞总结", "这个故事告诉我们，诚实比一切利益都更重要。"),
            ("副词堆砌", "他极其缓慢地、深深地、默默地走向窗边。"),
            ("过渡词清单跨句", "首先，我们要明确目标方向。其次，需要制定可行方案。最后，还要做好复盘总结。"),
            ("清单罗列跨句", "第一，控制好日常节奏。第二，保持冷静判断。第三，定期核对清单进度。"),
            ("句式重复", "早上七点他走出家门。上午九点他打开电脑。下午三点他整理文件。傍晚六点他坐车回家。"),
        ]
        for label, text in tp_cases:
            sc = sepia_lint.compute_score(text)
            self.assertGreater(sc["components"]["sentence_structure"], 0.0, f"Missing hit for {label}")

        human_clean = "炉火快灭了，老赵夹起两块煤球压进去，铁钳磕在炉沿上当啷一声。外头风紧，窗纸鼓了又瘪。"
        sc_h = sepia_lint.compute_score(human_clean)
        self.assertEqual(sc_h["components"]["sentence_structure"], 0.0)
        self.assertLessEqual(sc_h["total"], 15.0)

    def test_03_edge_inputs_never_crash_and_near_kin_style_check(self):
        for txt in ("", "   \n\t", "。。。。！！", "Hello world.", "雨"):
            sc = sepia_lint.compute_score(txt)
            self.assertIsInstance(sc["total"], float)
            st = sepia_lint.compare_near_kin_style(txt, "camus_vs_chekhov")
            self.assertEqual(st["predicted_author"], "中性/信号不足")

        camus_txt = (ROOT / "examples" / "01_camus.txt").read_text(encoding="utf-8")
        st_c = sepia_lint.compare_near_kin_style(camus_txt, "camus_vs_chekhov")
        self.assertEqual(st_c["predicted_author"], "加缪")

    def test_04_polish_route_outline_and_compare_cli_smoke(self):
        orig = str(ROOT / "examples" / "00_orig_107.txt")
        camus = str(ROOT / "examples" / "01_camus.txt")
        for cmd in (
            ["polish", "--file", orig, "--json"],
            ["route", "--text", "北方小城下雪的夜里，两个失业的工人去讨债。"],
            ["outline", "--text", "小城裁员夜，老林去讨薪却发现厂长已经跑路。"],
            ["compare", "--before", orig, "--after", camus],
        ):
            r = subprocess.run(
                [sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"), *cmd],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, f"CLI failed for {cmd}: {r.stderr}")
            self.assertNotIn("Traceback", r.stderr)

        # Ensure outline_recommender returns valid combo
        out = outline_recommender.analyze_outline("小城裁员夜，老林去讨薪却发现厂长已经跑路。")
        self.assertIn("primary_combo", out)


if __name__ == "__main__":
    unittest.main()
