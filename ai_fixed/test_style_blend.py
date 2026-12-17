import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from ai_fixed import outline_recommender, pipeline, style_blend


BAD_AI_CAUSAL_SAMPLE = (
    "因为天气骤冷，所以他站在雨夜的街头，心中涌起一阵难以言喻的孤独与悲伤。"
    "这意味着一切早已注定，本质上他无法逃避命运的安排，因此他感到极度痛苦与绝望。"
    "这不仅是一次告别，更是灵魂深处的震撼与觉醒，让他终于明白了人生的真谛。"
)

PASSING_BLEND_SAMPLE = (
    "石板路湿透。他收了油布伞，敲两下黑漆木门。\n"
    "“进，坐灶台边烤火，外头雨大，衣裳都湿透了。”掌柜推过青瓷碗。\n"
    "青瓷碗里浮着青葱，油花贴着碗沿。他端碗喝一口热汤。\n"
    "“账本我放在柜台角，三枚铜板和两锭碎银都点齐了。”他说。\n"
    "“点齐就好，明早渡口开船，你把藤箱提早搬到石阶下。”掌柜拨算盘。\n"
    "“好，天一亮我就出门，绝不耽误船期。”他起身披上蓑衣。\n"
    "檐下铁钩上的咸肉晃了两下，炭盆里木炭爆出一点火星。"
)


class TestStyleBlendEngine(unittest.TestCase):
    def test_01_all_8_presets_compile_cleanly_with_16d_ownership(self):
        self.assertEqual(len(outline_recommender.PRESET_COMBOS), 14)
        for p in outline_recommender.PRESET_COMBOS:
            blend = style_blend.compile_blend_contract(p["bone"], p["flesh"], p["flavor"])
            self.assertEqual(blend["schema_version"], "writseal.style_blend_contract.v1")
            self.assertEqual(blend["roles"]["bone"]["author"], p["bone"])
            self.assertEqual(blend["roles"]["flesh"]["author"], p["flesh"])
            self.assertEqual(blend["roles"]["flavor"]["author"], p["flavor"])
            self.assertGreater(len(blend["mechanism_targets"]), 0)
            self.assertGreaterEqual(blend["blend_harmony_score"], 0.0)
            self.assertLessEqual(blend["blend_harmony_score"], 100.0)
            for metric, owner in blend["metric_owners"].items():
                self.assertIn(owner, ("bone", "flesh", "flavor"))
                self.assertIn(metric, blend["mechanism_targets"])

    def test_02_whitespace_normalization_and_validation_guards(self):
        # Whitespace around author names must not raise KeyError
        blend = style_blend.compile_blend_contract(" 鲁迅 ", " 汪曾祺 ", " 契诃夫 ")
        self.assertEqual(blend["blend_name"], "鲁迅骨 + 汪曾祺肉 + 契诃夫味")

        with self.assertRaises(ValueError):
            style_blend.compile_blend_contract("鲁迅", "鲁迅", "汪曾祺")
        with self.assertRaises(ValueError):
            style_blend.compile_blend_contract("不存在的作家", "汪曾祺", "契诃夫")
        with self.assertRaises(ValueError):
            style_blend.compile_blend_contract("鲁迅", "汪曾祺", "契诃夫", scene_mode="invalid_mode")
        with self.assertRaises(ValueError):
            style_blend.render_blend_prompt("鲁迅", "汪曾祺", "契诃夫", pressure="extreme")
        with self.assertRaises(ValueError):
            style_blend.audit_blend_contract("他走了。", "鲁迅", "汪曾祺", "契诃夫", pressure="extreme")

    def test_03_preset_resolution_rejects_empty_and_ambiguous_substrings(self):
        with self.assertRaises(ValueError):
            style_blend._resolve_preset("")
        with self.assertRaises(ValueError):
            style_blend._resolve_preset("   ")
        with self.assertRaises(ValueError):
            style_blend._resolve_preset("dickens")  # matches preset_03 and preset_08
        with self.assertRaises(ValueError):
            style_blend._resolve_preset("preset")
        self.assertEqual(
            style_blend._resolve_preset("preset_05_marquez_x_shen_congwen"),
            ("马尔克斯", "沈从文", "海明威"),
        )

    def test_04_conflict_arbitration_none_bounds_and_scene_mode_real_delta(self):
        self.assertFalse(style_blend._bounds_conflict({"min": None, "max": 5}, {"min": 5, "max": None}))
        self.assertTrue(style_blend._bounds_conflict({"min": 6, "max": None}, {"min": None, "max": 5}))

        bal = style_blend.compile_blend_contract("马尔克斯", "沈从文", "海明威", scene_mode="balanced")
        conflicts = bal["conflicts_resolved"]
        self.assertTrue(any(c["metric"] == "long_sentence_ratio" for c in conflicts))
        ls_c = next(c for c in conflicts if c["metric"] == "long_sentence_ratio")
        self.assertEqual(ls_c["winner_role"], "bone")
        self.assertEqual(ls_c["winner_author"], "马尔克斯")
        self.assertEqual(ls_c["overridden_author"], "海明威")

        trans = style_blend.compile_blend_contract("马尔克斯", "沈从文", "海明威", scene_mode="transition")
        self.assertGreater(len(trans["scene_mode_adjustments"]), 0)
        self.assertLess(
            trans["mechanism_targets"]["material_color_anchor_per_1k"]["min"],
            bal["mechanism_targets"]["material_color_anchor_per_1k"]["min"],
        )

    def test_05_near_kin_dedup_and_role_coverage_warning(self):
        # Brontë sisters must emit exactly 1 near-kin warning (no double penalty)
        bronte = style_blend.compile_blend_contract("艾米莉·勃朗特", "夏洛蒂·勃朗特", "鲁迅")
        bronte_hits = [w for w in bronte["near_kin_warnings"] if "艾米莉" in w and "夏洛蒂" in w]
        self.assertEqual(len(bronte_hits), 1)

        # Cross-school 36-author near-kin beyond old 5 pairs
        hardboiled = style_blend.compile_blend_contract("海明威", "狄更斯", "雷蒙德·钱德勒")
        self.assertTrue(any("海明威" in w and "雷蒙德·钱德勒" in w for w in hardboiled["near_kin_warnings"]))

        # Role coverage warning when bone has 0 native bone metrics (王尔德)
        misplaced = style_blend.compile_blend_contract("王尔德", "托尔斯泰", "加缪")
        self.assertEqual(misplaced["roles"]["bone"]["native_metrics"], [])
        self.assertGreater(len(misplaced["role_coverage_warnings"]), 0)

    def test_06_empty_text_rejected_trap_real_owner_and_no_template_hijack(self):
        with self.assertRaises(ValueError):
            style_blend.audit_blend_contract("", "鲁迅", "汪曾祺", "契诃夫", pressure="high")
        with self.assertRaises(ValueError):
            style_blend.audit_blend_contract("   12345 !!! ", "鲁迅", "汪曾祺", "契诃夫", pressure="normal")

        # Bone trap ("觉醒吧" belongs to 鲁迅) must be attributed to bone=鲁迅, NOT flavor=契诃夫
        trap_text = PASSING_BLEND_SAMPLE + "\n他忽然大喊一声觉醒吧。"
        rep_trap = style_blend.audit_blend_contract(trap_text, "鲁迅", "汪曾祺", "契诃夫", pressure="normal")
        trap_vs = [v for v in rep_trap["violations"] if v["code"] == "STYLE_BLEND_ANTI_PATTERN"]
        self.assertTrue(any(v["owner_role"] == "bone" and v["owner_author"] == "鲁迅" for v in trap_vs))
        self.assertFalse(any(v["owner_role"] == "flavor" for v in trap_vs))

        # Flavor metric emotion_label_per_1k must use flavor=契诃夫 template, NOT hijacked by bone=鲁迅
        rep_bad = style_blend.audit_blend_contract(BAD_AI_CAUSAL_SAMPLE, "鲁迅", "汪曾祺", "契诃夫", pressure="high")
        self.assertFalse(rep_bad["passed"])
        self.assertTrue(any(v["code"] == "STYLE_GENERIC_COLLAPSE" for v in rep_bad["violations"]))
        self.assertIn("distance_to_target_16d", rep_bad)
        self.assertIn("distance_to_generic_ai_16d", rep_bad)
        self.assertIn("calibrator_domain_fallback", rep_bad)
        self.assertIn("calibrator_advisory_flagged", rep_bad)
        self.assertIn("vector_16d", rep_bad)
        emo_v = next(v for v in rep_bad["violations"] if v["metric"] == "emotion_label_per_1k")
        self.assertEqual(emo_v["owner_role"], "flavor")
        self.assertEqual(emo_v["owner_author"], "契诃夫")
        self.assertNotIn("看客神情", emo_v["rewrite_directive"])

        # Reconciled role_compliance totals (3 roles sum == total_checks - 1 collapse check)
        rc_sum = sum(v["total"] for v in rep_bad["role_compliance"].values())
        self.assertEqual(rc_sum + 1, rep_bad["total_checks"])

    def test_07_passing_blend_strict_zero_and_cli_flag_safety(self):
        with tempfile.TemporaryDirectory() as td:
            p_pass = Path(td) / "pass.txt"
            p_pass.write_text(PASSING_BLEND_SAMPLE, encoding="utf-8")
            p_empty = Path(td) / "empty.txt"
            p_empty.write_text("   \n", encoding="utf-8")
            p_link = Path(td) / "link.txt"
            try:
                os.symlink(p_pass, p_link)
                has_symlink = True
            except OSError:
                has_symlink = False

            # Passing sample under --strict returns 0
            buf_ok = io.StringIO()
            with redirect_stdout(buf_ok):
                rc_ok = pipeline.main([
                    "style-blend", "--bone", "海明威", "--flesh", "汪曾祺", "--flavor", "加缪",
                    "--file", str(p_pass), "--strict", "--json",
                ])
            rep_ok = json.loads(buf_ok.getvalue())
            self.assertTrue(rep_ok["passed"], f"Expected passing blend, got violations={rep_ok['violations']}")
            self.assertEqual(rc_ok, 0)

            # Empty file rejected with exit 2
            err_empty = io.StringIO()
            with redirect_stderr(err_empty):
                self.assertEqual(
                    pipeline.main(["style-blend", "--preset", "preset_01_lu_xun_x_wang_zengqi", "--file", str(p_empty)]),
                    2,
                )

            # Symlink rejected with exit 2
            if has_symlink:
                err_link = io.StringIO()
                with redirect_stderr(err_link):
                    self.assertEqual(
                        pipeline.main(["style-blend", "--preset", "preset_01_lu_xun_x_wang_zengqi", "--file", str(p_link)]),
                        2,
                    )

            # Conflicting CLI flags rejected with exit 2
            for bad_argv in [
                ["style-blend", "--preset", "preset_01_lu_xun_x_wang_zengqi", "--bone", "鲁迅"],
                ["style-blend", "--preset", "preset_01_lu_xun_x_wang_zengqi", "--print-prompt", "--file", str(p_pass)],
                ["style-blend", "--preset", "preset_01_lu_xun_x_wang_zengqi", "--strict"],
                ["style-blend", "--preset", "dickens"],
            ]:
                err_b = io.StringIO()
                with redirect_stderr(err_b):
                    self.assertEqual(pipeline.main(bad_argv), 2, f"Expected exit 2 for {bad_argv}")

            # --print-prompt --json emits valid JSON
            buf_pj = io.StringIO()
            with redirect_stdout(buf_pj):
                rc_pj = pipeline.main([
                    "style-blend", "--preset", "preset_05_marquez_x_shen_congwen",
                    "--pressure", "high", "--scene-mode", "transition", "--print-prompt", "--json",
                ])
            self.assertEqual(rc_pj, 0)
            pj_data = json.loads(buf_pj.getvalue())
            self.assertIn("场景阈值微调", pj_data["prompt"])


if __name__ == "__main__":
    unittest.main()
