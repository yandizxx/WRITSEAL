#!/usr/bin/env python3
"""Tests for WRITSEAL v3.3.0 custom 16D style contract compiler and end-to-end wiring."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_fixed import (
    brief_compiler,
    draft_loop,
    pipeline,
    style_blend,
    style_compiler,
    style_contract,
)

SAMPLE_1 = (
    "凌晨两点，写字楼十六层的中央空调已经停了。周明把工牌反扣在铝合金桌面上，屏幕蓝光映在玻璃幕墙上，像一层洗不掉的雾。"
    "他端起凉透的美式咖啡喝了一口，苦味顺着喉咙往下坠。微信群里还在跳红点，总监发来三张截图，只附了一句：明早九点前给新方案。\n\n"
    "“别看了，电梯西侧那部刚修好，再晚赶不上末班地铁。”林薇拎着帆布包站在门口，手机电量只剩百分之四。\n\n"
    "周明没抬头，只把发票折成细条压在键盘底下。充电线垂到地毯上，打了个死结。窗外高架桥的车灯连成一条暗红色的带子，偶尔有洒水车慢吞吞碾过湿漉漉的柏油路。\n\n"
    "“下周裁员名单出来了，你在第三栏。”林薇把门合上一半，声音压得很低。\n\n"
    "周明手指在触控板上停了两秒，按下了保存键。保温杯里的枸杞浮在水面，已经发白。他合上笔记本电脑，拉链拉到尽头时卡了一下，发出刺耳的金属摩擦声。"
)

SAMPLE_2 = (
    "早高峰的二号线车厢挤得转不开身。周明抓着头顶冰凉的不锈钢扶手，耳机里降噪模式开到最大，还是能听见旁边人刷短视频的漏音。"
    "手机在裤兜里震了两次，是房东发来的水电表照片，数字用红圈标了出来。\n\n"
    "出站口飘着细雨，便利店门口的塑料伞架空了大半。他买了两个关东煮和一个饭团，扫码时屏幕卡了三秒，后面排队的女孩轻啧了一声。"
    "雨点打在羽绒服肩头，很快洇出深色的斑。斑马线前的红绿灯倒数到零，一群撑着黑伞的人同时往前涌。\n\n"
    "“会议室换到四楼了，投影仪线坏了，自己带转接头。”林薇在电梯口递过来一杯热豆浆，杯壁烫手。\n\n"
    "周明接过来道了声谢，把工牌挂回脖子上。走廊尽头的打印机正吐着厚厚一叠合同，油墨味混着潮湿的雨气往鼻子里钻。"
    "他推开玻璃门，长桌对面坐着三个穿深灰西装的陌生人，每个人面前都摊着一台银色电脑和一本黑色活页本。"
)


class TestStyleCompiler(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.samples_dir = self.root / "samples"
        self.samples_dir.mkdir()
        self.s1 = self.samples_dir / "sample_01.txt"
        self.s2 = self.samples_dir / "sample_02.txt"
        self.s1.write_text(SAMPLE_1, encoding="utf-8")
        self.s2.write_text(SAMPLE_2, encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_compile_custom_contract_happy_path(self) -> None:
        contract = style_compiler.compile_custom_contract(
            str(self.samples_dir),
            name="都市冷峻自风",
            tag="现代职场写实冷峻口吻",
        )
        self.assertEqual(contract["schema_version"], style_compiler.SCHEMA_VERSION)
        self.assertEqual(contract["author"], "都市冷峻自风")
        self.assertEqual(contract["evidence_subtier"], "A_user_calibrated")
        self.assertEqual(contract["sample_count"], 2)
        self.assertGreaterEqual(contract["total_cjk_chars"], 600)
        targets = contract["mechanism_targets"]
        self.assertGreaterEqual(len(targets), 11)
        for key in ("sentence_length_cv", "material_color_anchor_per_1k", "emotion_label_per_1k"):
            self.assertIn(key, targets)
            self.assertIn("max", targets[key])
        self.assertTrue(contract["prompt_rules"]["must_do"])

    def test_compile_guards_sample_count_and_length(self) -> None:
        one_dir = self.root / "one_sample"
        one_dir.mkdir()
        (one_dir / "s1.txt").write_text(SAMPLE_1, encoding="utf-8")
        with self.assertRaises(ValueError):
            style_compiler.compile_custom_contract(str(one_dir), name="单篇测试")

        short_dir = self.root / "short_samples"
        short_dir.mkdir()
        (short_dir / "short1.txt").write_text("太短了，只有十几个汉字。", encoding="utf-8")
        (short_dir / "short2.txt").write_text("这也太短了，凑不够六百字。", encoding="utf-8")
        with self.assertRaises(ValueError):
            style_compiler.compile_custom_contract(str(short_dir), name="过短测试")

    def test_compile_rejects_symlink_and_bad_json(self) -> None:
        link_dir = self.root / "link_dir"
        try:
            os.symlink(self.samples_dir, link_dir)
        except OSError:
            pass
        else:
            with self.assertRaises(ValueError):
                style_compiler.compile_custom_contract(str(link_dir), name="软链测试")

        bad_json = self.root / "bad.json"
        bad_json.write_text('{"schema_version": "wrong", "name": "x"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            style_compiler.load_custom_contracts([str(bad_json)])

    def test_builtin_name_collision_guard_and_override(self) -> None:
        contract = style_compiler.compile_custom_contract(
            str(self.samples_dir), name="鲁迅"
        )
        cpath = self.root / "luxun_override.json"
        cpath.write_text(json.dumps(contract, ensure_ascii=False), encoding="utf-8")

        with self.assertRaises(ValueError):
            style_contract.load_style_contracts(custom_contracts=[str(cpath)], allow_override=False)

        merged = style_contract.load_style_contracts(custom_contracts=[str(cpath)], allow_override=True)
        self.assertEqual(merged["鲁迅"]["evidence_subtier"], "A_user_calibrated")

    def test_end_to_end_custom_contract_across_modules(self) -> None:
        cpath = self.root / "my_voice.json"
        rc = pipeline.main([
            "style-compile",
            "--dir", str(self.samples_dir),
            "--name", "都市冷峻自风",
            "--out", str(cpath),
        ])
        self.assertEqual(rc, 0)
        self.assertTrue(cpath.exists())

        # 1. style_contract
        prompt = style_contract.compile_author_contract_prompt(
            "都市冷峻自风", pressure="high", custom_contracts=[str(cpath)]
        )
        self.assertIn("都市冷峻自风", prompt)
        audit = style_contract.audit_style_contract(
            SAMPLE_1, "都市冷峻自风", pressure="normal", custom_contracts=[str(cpath)]
        )
        self.assertTrue(audit["contract_found"])

        # 2. style_blend (custom voice as Flesh)
        blend = style_blend.compile_blend_contract(
            "鲁迅", "都市冷峻自风", "汪曾祺", custom_contracts=[str(cpath)]
        )
        self.assertIn("都市冷峻自风", blend["blend_name"])
        blend_audit = style_blend.audit_blend_contract(
            SAMPLE_1 + "\n\n" + SAMPLE_2,
            "鲁迅", "都市冷峻自风", "汪曾祺",
            custom_contracts=[str(cpath)],
        )
        self.assertIn("passed", blend_audit)

        # 3. brief_compiler
        ch_dir = self.root / "chapters"
        ch_dir.mkdir()
        (ch_dir / "ch01.txt").write_text(SAMPLE_1, encoding="utf-8")
        brief_single = brief_compiler.compile_prewrite_brief(
            str(ch_dir), style="都市冷峻自风", custom_contracts=[str(cpath)]
        )
        self.assertEqual(brief_single["style_lock"]["style_guidance"]["label"], "自定义 16D 文风合约")

        brief_blend = brief_compiler.compile_prewrite_brief(
            str(ch_dir), bone="鲁迅", flesh="都市冷峻自风", flavor="汪曾祺",
            custom_contracts=[str(cpath)],
        )
        self.assertIn("都市冷峻自风", brief_blend["style_lock"]["style_blend"]["blend_name"])

        # 4. draft_loop (dry_run & audit_draft_against_spec)
        spec = {
            "chapter_id": "ch02",
            "title": "裁员名单",
            "target_cjk_min": 200,
            "target_cjk_max": 1200,
            "outline": "周明发现裁员名单并决定反击。",
        }
        dry = draft_loop.run_draft_loop(
            spec, author="都市冷峻自风", style_pressure="high",
            dry_run=True, custom_contracts=[str(cpath)],
        )
        self.assertEqual(dry["mode"], "dry_run")
        self.assertIn("都市冷峻自风", dry["initial_prompt"])

        diff = draft_loop.audit_draft_against_spec(
            SAMPLE_1, spec, author="都市冷峻自风", custom_contracts=[str(cpath)]
        )
        self.assertTrue(diff["style_contract_report"]["contract_found"])




class TestGoldfishHardeningV332(unittest.TestCase):
    """Regression tests for v3.3.2 Goldfish blind-review security, schema, and compliance fixes."""

    def test_06_schema_must_avoid_tier_and_unit(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            sample = "铁门吱呀一声推开，桌上一只搪瓷茶缸冒着热气。老陈低头点烟，火柴擦了两次才亮。" * 12
            (d / "ch01.txt").write_text(sample, encoding="utf-8")
            (d / "ch02.txt").write_text(sample, encoding="utf-8")
            c = style_compiler.compile_custom_contract(
                str(d), "测试自定义", anti_style_traps=["空气仿佛凝固"]
            )
            self.assertEqual(c.get("evidence_tier"), "A")
            self.assertIn("空气仿佛凝固", c["prompt_rules"].get("must_avoid", []))
            self.assertIn("/百字", "".join(c["prompt_rules"].get("must_do", [])))
            self.assertNotIn("/千字", "".join(c["prompt_rules"].get("must_do", [])))

    def test_07_dangling_symlink_blocked_on_write_safe(self):
        from ai_fixed import chapter_discovery
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            dangling = d / "dangling_out.json"
            try:
                os.symlink(str(d / "nonexistent_target.json"), str(dangling))
            except OSError:
                self.skipTest("symlink privilege unavailable on this OS")
            with self.assertRaises(ValueError):
                chapter_discovery.write_safe_utf8(dangling, "{}")

    def test_08_unknown_author_rejected_and_revision_keeps_facts(self):
        from ai_fixed import draft_loop
        spec = {
            "chapter_id": "ch01",
            "target_cjk_min": 500,
            "target_cjk_max": 2000,
            "canonical_facts": {"钥匙位置": "蓝布包袱里"},
        }
        res_unknown = draft_loop.audit_draft_against_spec(
            "短草稿。", spec, ledger=None, author="不存在的作家XYZ", enforce_style=True
        )
        self.assertFalse(res_unknown["passed"])
        codes = [g["code"] for g in res_unknown["blocking_gaps"]]
        self.assertIn("UNKNOWN_AUTHOR_CONTRACT", codes)

        res_known = draft_loop.audit_draft_against_spec(
            "短草稿。", spec, ledger=None, author="鲁迅", enforce_style=True
        )
        self.assertFalse(res_known["passed"])
        self.assertIn("蓝布包袱里", res_known["revision_prompt"])
        self.assertIn("鲁迅", res_known["revision_prompt"])

    def test_09_material_anchors_domain_isolation(self):
        from ai_fixed import style_contract
        scifi_txt = "他把神经芯片插进激光控制台，全息屏幕闪过数据流。" * 5
        vec_classical = style_contract.extract_mechanism_12d(scifi_txt, author="曹雪芹")["vector_16d"]
        vec_scifi = style_contract.extract_mechanism_12d(scifi_txt, author="阿西莫夫")["vector_16d"]
        self.assertGreater(vec_scifi["material_color_anchor_per_1k"], vec_classical["material_color_anchor_per_1k"])

    def test_10_style_route_custom_contract_cli(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            sample = "铁门吱呀一声推开，桌上一只搪瓷茶缸冒着热气。老陈低头点烟，火柴擦了两次才亮。" * 12
            (d / "ch01.txt").write_text(sample, encoding="utf-8")
            (d / "ch02.txt").write_text(sample, encoding="utf-8")
            out_c = d / "custom.json"
            r1 = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-compile",
                 "--dir", str(d), "--name", "冷铁风格", "--out", str(out_c)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            r2 = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-route",
                 "--file", str(d / "ch01.txt"), "--custom-contract", str(out_c), "--top-n", "5", "--json"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            payload = json.loads(r2.stdout)
            self.assertEqual(payload["candidate_pool_size"], 37)

    def test_11_strict_mit_copyright_compliance(self):
        from ai_fixed import style_contract
        root = Path(__file__).resolve().parent.parent
        self.assertFalse((root / "corpus" / "08_kafka").exists())
        self.assertFalse((root / "corpus" / "26_osamu_dazai").exists())
        contracts = style_contract.load_style_contracts()
        for name in ("卡夫卡", "太宰治"):
            self.assertEqual(contracts[name]["evidence_subtier"], "B2_copyright_technique_only")
            self.assertFalse(contracts[name].get("source_text_stored", True))


if __name__ == "__main__":
    unittest.main()
