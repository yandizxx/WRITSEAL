#!/usr/bin/env python3
"""Tests for WRITSEAL v3.3.0 style coverage enhancements (Slice 2):
- 4-domain material_anchors.json (republic_classic, modern_urban, ancient_wuxia, scifi_cyber)
- 14 Bone-Flesh-Flavor blend presets (8 literary + 6 commercial)
- Uplifted 36-author style_contracts.json (>= 6 quantitative targets per author)
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from ai_fixed import outline_recommender, style_blend, style_contract

DATA_DIR = Path(__file__).resolve().parent / "data"


class TestStyleCoverageV330(unittest.TestCase):
    def test_material_anchors_four_domains_loaded_and_scored(self) -> None:
        raw = json.loads((DATA_DIR / "material_anchors.json").read_text(encoding="utf-8"))
        domains = raw.get("domains") or {}
        for dom in ("republic_classic", "modern_urban", "ancient_wuxia", "scifi_cyber"):
            self.assertIn(dom, domains)
            self.assertGreaterEqual(len(domains[dom]), 35, f"domain {dom} too small")

        modern_txt = (
            "周明刷完工牌进了电梯，把手里的美式咖啡和发票放在工位上。"
            "外卖小哥在写字楼玻璃幕墙外停下电动车，手机屏幕跳出一条微信，地铁二号线刚进站。"
        )
        ancient_txt = (
            "客栈油灯微暗，他按住腰间剑鞘与青铜令牌，听见马蹄声踏过青石板。"
            "掌柜端来酒壶和粗瓷碗，案上摊着密信、玉佩、铜钱与半截香灰。"
        )
        scifi_txt = (
            "气闸门泄压后，她把神经接口连上终端与全息屏，冷却液管线在反应堆舱壁后低鸣。"
            "义体手指敲击机械键盘，传感器扫过钛合金甲板上的芯片与防辐射服。"
        )
        for label, txt in (("modern", modern_txt), ("ancient", ancient_txt), ("scifi", scifi_txt)):
            vec = style_contract.extract_mechanism_12d(txt)["vector_16d"]
            self.assertGreater(
                vec["material_color_anchor_per_1k"], 0.0,
                f"expected non-zero material_color_anchor_per_1k for {label} prose",
            )

    def test_fourteen_blend_presets_compile_cleanly(self) -> None:
        presets_json = json.loads((DATA_DIR / "blend_presets.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(presets_json["presets"]), 14)
        self.assertEqual(len(outline_recommender.PRESET_COMBOS), len(presets_json["presets"]))

        preset_ids = {p["id"] for p in outline_recommender.PRESET_COMBOS}
        for expected_commercial in (
            "preset_09_guyan_court",
            "preset_10_noir_business",
            "preset_11_gothic_mystery",
            "preset_12_cyber_scifi",
            "preset_13_wuxia_fast",
            "preset_14_urban_satire",
        ):
            self.assertIn(expected_commercial, preset_ids)

        for p in outline_recommender.PRESET_COMBOS:
            compiled = style_blend.compile_blend_contract(p["bone"], p["flesh"], p["flavor"])
            self.assertGreater(compiled["blend_harmony_score"], 0.0, f"preset {p['id']} invalid harmony")
            self.assertTrue(compiled["mechanism_targets"], f"preset {p['id']} missing merged_targets")
            prompt = style_blend.render_blend_prompt(
                p["bone"], p["flesh"], p["flavor"], compiled_blend=compiled
            )
            self.assertIn("骨（叙事结构与句法骨架） =", prompt)

    def test_all_36_authors_have_at_least_six_targets(self) -> None:
        authors = style_contract.load_style_contracts()
        self.assertEqual(len(authors), 36)
        low_authors = [
            (name, len(entry.get("mechanism_targets") or {}))
            for name, entry in authors.items()
            if len(entry.get("mechanism_targets") or {}) < 6
        ]
        self.assertEqual(low_authors, [], f"Authors with < 6 targets: {low_authors}")

        for uplifted in (
            "爱伦·坡", "狄更斯", "陀思妥耶夫斯基", "博尔赫斯",
            "托尔斯泰", "曹雪芹", "王小波", "艾米莉·勃朗特",
        ):
            self.assertIn(uplifted, authors)
            self.assertGreaterEqual(len(authors[uplifted]["mechanism_targets"]), 6)


if __name__ == "__main__":
    unittest.main()
