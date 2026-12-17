import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from ai_fixed import brief_compiler, draft_loop, pipeline


BAD_AI_DRAFT = (
    "因为天气骤冷，所以他站在雨夜的街头，心中涌起一阵难以言喻的孤独与悲伤。"
    "这意味着一切早已注定，本质上他无法逃避命运的安排，因此他感到极度痛苦与绝望。"
    "林川决定交出301室的钥匙，他转身走进了黑暗里，空气仿佛凝固。"
)

PASSING_BLEND_DRAFT = (
    "石板路湿透。林川收了油布伞，敲两下黑漆木门。\n"
    "“进，坐灶台边烤火，外头雨大，衣裳都湿透了。”掌柜推过青瓷碗。\n"
    "青瓷碗里浮着青葱，油花贴着碗沿。林川端碗喝一口热汤。\n"
    "“301室的账本我放在柜台角，三枚铜板和两锭碎银都点齐了。”林川说。\n"
    "“点齐就好，明早渡口开船，你把藤箱提早搬到石阶下。”掌柜拨算盘。\n"
    "“好，天一亮就出门，绝不耽误船期。”林川决定立刻动身，披上蓑衣。\n"
    "檐下铁钩上的咸肉晃了两下，炭盆里木炭爆出一点火星，门外忽然响起敲门声。"
)


class TestStyleBlendPipelineIntegration(unittest.TestCase):
    def test_01_brief_compiler_blend_preset_and_manual_and_mutual_exclusion(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = Path(td) / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text("石板路湿透，林川推开木门走了进去。", encoding="utf-8")

            brief = brief_compiler.compile_prewrite_brief(
                str(ch_dir),
                blend_preset="preset_05_marquez_x_shen_congwen",
                scene_mode="transition",
            )
            sb = brief["style_lock"]["style_blend"]
            self.assertEqual(sb["blend_name"], "马尔克斯骨 + 沈从文肉 + 海明威味")
            self.assertEqual(sb["scene_mode"], "transition")
            self.assertIn("骨肉味融合契约", brief["prompt_markdown"])
            self.assertIn("场景阈值微调", brief["prompt_markdown"])

            # Mutual exclusion: --style + --blend-preset must fail with ValueError / CLI exit 2
            with self.assertRaises(ValueError):
                brief_compiler.compile_prewrite_brief(
                    str(ch_dir), style="鲁迅", blend_preset="preset_01_lu_xun_x_wang_zengqi"
                )
            err = io.StringIO()
            with redirect_stderr(err):
                rc = pipeline.main([
                    "brief", "--dir", str(ch_dir), "--style", "鲁迅",
                    "--bone", "鲁迅", "--flesh", "汪曾祺", "--flavor", "契诃夫",
                ])
            self.assertEqual(rc, 2)

    def test_02_draft_diff_and_draft_loop_closed_loop_with_role_feedback(self):
        spec = {
            "chapter_id": "ch02",
            "title": "渡口交账",
            "target_cjk_min": 80,
            "target_cjk_max": 400,
            "outline": "林川在雨夜交清301室账本并敲定明早开船。",
            "required_beats": [{"id": "b1", "label": "301室账本", "keywords": ["301"]}],
            "decision_characters": ["林川"],
            "min_decisions": 1,
            "require_hook": True,
        }

        # Round 1 returns bad AI draft -> triggers blend role-tagged blocking gaps;
        # Round 2 receives role-tagged revision prompt and returns passing blend draft -> passes!
        seen_prompts = []

        def _fake_gen(prompt: str, round_idx: int) -> str:
            seen_prompts.append(prompt)
            return BAD_AI_DRAFT if round_idx == 1 else PASSING_BLEND_DRAFT

        res = draft_loop.run_draft_loop(
            spec,
            max_rounds=3,
            style_pressure="high",
            blend=("海明威", "汪曾祺", "加缪"),
            scene_mode="balanced",
            generator_fn=_fake_gen,
        )
        self.assertTrue(res["passed"], f"Expected closed loop to pass on round 2, got {res['final_audit']['blocking_gaps']}")
        self.assertEqual(res["rounds_executed"], 2)
        self.assertIn("海明威骨 + 汪曾祺肉 + 加缪味", seen_prompts[0])
        # Revision prompt for round 2 must carry role-tagged blend directives
        self.assertIn("[flavor:加缪]", seen_prompts[1])
        self.assertIn("style_blend_report", res["final_audit"])
        self.assertTrue(res["final_audit"]["style_blend_report"]["passed"])

    def test_03_cli_draft_loop_dry_run_and_draft_diff_blend_flags(self):
        spec = {
            "chapter_id": "ch03",
            "title": "夜雨",
            "target_cjk_min": 80,
            "target_cjk_max": 400,
            "required_beats": [{"id": "b1", "label": "301室", "keywords": ["301"]}],
            "decision_characters": ["林川"],
            "min_decisions": 1,
            "require_hook": True,
        }
        with tempfile.TemporaryDirectory() as td:
            p_spec = Path(td) / "spec.json"
            p_spec.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            p_draft = Path(td) / "draft.txt"
            p_draft.write_text(BAD_AI_DRAFT, encoding="utf-8")

            # draft-loop --dry-run --blend-preset
            buf_dry = io.StringIO()
            with redirect_stdout(buf_dry):
                rc_dry = pipeline.main([
                    "draft-loop", "--spec", str(p_spec),
                    "--blend-preset", "preset_01_lu_xun_x_wang_zengqi",
                    "--style-pressure", "high", "--scene-mode", "transition", "--dry-run",
                ])
            self.assertEqual(rc_dry, 0)
            self.assertIn("强压骨肉味融合契约：鲁迅骨 + 汪曾祺肉 + 契诃夫味", buf_dry.getvalue())

            # draft-diff --bone/--flesh/--flavor --style-pressure high --strict --json
            buf_diff = io.StringIO()
            with redirect_stdout(buf_diff):
                rc_diff = pipeline.main([
                    "draft-diff", "--draft", str(p_draft), "--spec", str(p_spec),
                    "--bone", "鲁迅", "--flesh", "汪曾祺", "--flavor", "契诃夫",
                    "--style-pressure", "high", "--strict", "--json",
                ])
            self.assertEqual(rc_diff, 1)
            diff_data = json.loads(buf_diff.getvalue())
            self.assertIn("style_blend_report", diff_data)
            self.assertTrue(any(g.get("owner_role") in ("bone", "flesh", "flavor", "global") for g in diff_data["blocking_gaps"]))

            # Mutual exclusion: --author + --blend-preset exits 2
            err_ex = io.StringIO()
            with redirect_stderr(err_ex):
                rc_ex = pipeline.main([
                    "draft-diff", "--draft", str(p_draft), "--spec", str(p_spec),
                    "--author", "鲁迅", "--blend-preset", "preset_01_lu_xun_x_wang_zengqi",
                ])
            self.assertEqual(rc_ex, 2)



    def test_04_goldfish_v327_regression_fixes(self):
        from ai_fixed import style_blend, style_contract

        # 1) Multi-domain tie-breaking & priority (history_nonfiction vs business/webnovel) + Traditional Chinese
        hist_strong_biz_weak = "朝代年号诏书奏折史载编年战役条约，提及一家子公司与营收。"
        cls_hist = style_contract.classify_text_domain(hist_strong_biz_weak)
        self.assertEqual(cls_hist["domain"], "history_nonfiction")
        self.assertFalse(cls_hist["domain_fallback"])

        hist_biz_tie = "朝代年号提及营收利润。"
        cls_tie = style_contract.classify_text_domain(hist_biz_tie)
        self.assertEqual(cls_tie["domain"], "other")
        self.assertTrue(cls_tie["domain_fallback"])

        trad_hist = "據史載該朝代年號詔書與奏摺皆有編年實錄考證。"
        cls_trad = style_contract.classify_text_domain(trad_hist)
        self.assertEqual(cls_trad["domain"], "history_nonfiction")

        # 2) Whitespace --blend-preset must not silently bypass mutex or empty validation
        with self.assertRaises(ValueError):
            style_blend.resolve_blend_spec(blend_preset="   ")
        with self.assertRaises(ValueError):
            style_blend.resolve_blend_spec(blend_preset="   ", bone="鲁迅", flesh="汪曾祺", flavor="契诃夫")

        # 3) --print-prompt must not emit raw contradicting must_do for overridden roles
        prompt = style_blend.render_blend_prompt("马尔克斯", "沈从文", "海明威", pressure="high", scene_mode="transition")
        self.assertIn("已让位于下方融合硬红线", prompt)
        self.assertNotIn("14 字以内短句簇", prompt)

        # 4) audit_blend_contract compliance_rate must match STYLE_GENERIC_COLLAPSE directive verbatim
        raw_ai = (Path(__file__).resolve().parent.parent / "examples/ab_eval/00_raw_ai.txt").read_text(encoding="utf-8")
        rep = style_blend.audit_blend_contract(raw_ai, "鲁迅", "汪曾祺", "契诃夫", pressure="high")
        collapse = [v for v in rep["violations"] if v["code"] == "STYLE_GENERIC_COLLAPSE"]
        self.assertTrue(collapse)
        expected_pct = f"{rep['compliance_rate']:.0%}"
        self.assertIn(expected_pct, collapse[0]["rewrite_directive"])

        # 5) --list-presets combined with --preset must exit 2
        err_lp = io.StringIO()
        with redirect_stderr(err_lp):
            rc_lp = pipeline.main(["style-blend", "--list-presets", "--preset", "preset_01_lu_xun_x_wang_zengqi"])
        self.assertEqual(rc_lp, 2)

        # 6) draft_loop empty draft must still validate invalid blend / scene_mode
        spec = {"chapter_id": "ch04", "target_cjk_min": 50, "target_cjk_max": 200}
        with self.assertRaises(ValueError):
            draft_loop.audit_draft_against_spec("", spec, blend=("不存在作家", "汪曾祺", "契诃夫"))
        with self.assertRaises(ValueError):
            draft_loop.audit_draft_against_spec("", spec, blend=("鲁迅", "汪曾祺", "契诃夫"), scene_mode="invalid_mode")

        # 7) draft_loop _SYSTEM_LEAKAGE_RE catches style_blend headers & error codes
        leaks = draft_loop.detect_system_leakage("正文前混入【强压骨肉味融合契约：测试】以及 STYLE_GENERIC_COLLAPSE 标记。")
        self.assertTrue(any("强压骨肉味融合契约" in m for m in leaks))
        self.assertIn("STYLE_GENERIC_COLLAPSE", leaks)

        # 8) brief_compiler preserves joint anti-style blacklist line even for verbose blends
        with tempfile.TemporaryDirectory() as td:
            ch_dir = Path(td) / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text("石板路湿透，林川推开木门。", encoding="utf-8")
            brief = brief_compiler.compile_prewrite_brief(
                str(ch_dir),
                bone="马尔克斯",
                flesh="沈从文",
                flavor="海明威",
                scene_mode="transition",
            )
            self.assertIn("三家联合假仿写黑名单", brief["prompt_markdown"])
        # 9) Single-author contract header leakage detected by _SYSTEM_LEAKAGE_RE
        leaks_single = draft_loop.detect_system_leakage("【强压文风硬契约：鲁迅】正文【目标文风契约：老舍】")
        self.assertTrue(any("强压文风硬契约" in m for m in leaks_single))
        self.assertTrue(any("目标文风契约" in m for m in leaks_single))

        # 10) Empty draft validates style_pressure & emits STYLE_BLEND_EMPTY_DRAFT when enforced
        with self.assertRaises(ValueError):
            draft_loop.audit_draft_against_spec("", spec, blend=("鲁迅", "汪曾祺", "契诃夫"), style_pressure="INVALID")
        empty_enforced = draft_loop.audit_draft_against_spec("", spec, blend=("鲁迅", "汪曾祺", "契诃夫"), style_pressure="high")
        self.assertTrue(any(g["code"] == "STYLE_BLEND_EMPTY_DRAFT" for g in empty_enforced["blocking_gaps"]))

        # 11) normal-mode render_blend_prompt has no dangling "下方融合硬红线" reference
        p_norm = style_blend.render_blend_prompt("马尔克斯", "沈从文", "海明威", pressure="normal", scene_mode="transition")
        self.assertNotIn("下方融合硬红线", p_norm)
        self.assertIn("主控角色裁决区间", p_norm)

        # 12) --list-presets --file "" returns exit 2
        err_ef = io.StringIO()
        with redirect_stderr(err_ef):
            rc_ef = pipeline.main(["style-blend", "--list-presets", "--file", ""])
        self.assertEqual(rc_ef, 2)

        # 13) history_nonfiction threshold resolution via select_calibrator_threshold
        sel_hist = style_contract.select_calibrator_threshold(hist_strong_biz_weak)
        self.assertEqual(sel_hist["domain"], "history_nonfiction")
        self.assertEqual(sel_hist["threshold_source"], "domain_history_nonfiction")
        self.assertAlmostEqual(sel_hist["threshold"], 0.57, places=4)


if __name__ == "__main__":
    unittest.main()
